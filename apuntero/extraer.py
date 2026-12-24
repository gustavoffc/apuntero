"""Convierte un archivo en fragmentos de texto: páginas, diapositivas o secciones."""

from __future__ import annotations

import posixpath
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree as ET

EXTENSIONES = {".pdf", ".docx", ".pptx", ".txt", ".md"}
LARGO_SECCION = 1800
MINIMO_UTIL = 20

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"


@dataclass(frozen=True)
class Fragmento:
    numero: int
    etiqueta: str
    texto: str


@dataclass(frozen=True)
class Extraccion:
    fragmentos: list[Fragmento]
    total: int
    sin_texto: int


def limpiar(texto: str) -> str:
    """Unifica tildes y ligaduras, une palabras cortadas con guion y ordena los espacios."""
    texto = unicodedata.normalize("NFKC", texto)
    # PDFium marca con U+FFFE el guion de corte de línea.
    texto = re.sub(r"\ufffe\s*", "", texto)
    texto = re.sub(r"(?<=[^\W\d_])-\s*\r?\n\s*(?=[a-záéíóúüñ])", "", texto)
    texto = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\ufffd\ue000-\uf8ff]", " ", texto)
    texto = re.sub(r"[ \t\xa0]+", " ", texto)
    return re.sub(r"\s*\n\s*", "\n", texto).strip()


def extraer(ruta: Path) -> Extraccion:
    lector = {
        ".pdf": _pdf,
        ".docx": _docx,
        ".pptx": _pptx,
        ".txt": _texto,
        ".md": _texto,
    }[ruta.suffix.lower()]
    todos = [Fragmento(f.numero, f.etiqueta, limpiar(f.texto)) for f in lector(ruta)]
    utiles = [f for f in todos if len(f.texto) >= MINIMO_UTIL]
    return Extraccion(utiles, len(todos), len(todos) - len(utiles))


def _pdf(ruta: Path) -> list[Fragmento]:
    import pypdfium2 as pdfium

    paginas = []
    with pdfium.PdfDocument(ruta) as pdf:
        for i in range(len(pdf)):
            try:
                pagina = pdf[i]
                texto = pagina.get_textpage().get_text_bounded()
                pagina.close()
            except pdfium.PdfiumError:
                texto = ""  # Una página dañada no invalida el resto del archivo.
            paginas.append(Fragmento(i + 1, f"Página {i + 1}", texto))
    return paginas


def _recorrer(nodo: ET.Element, omitir: set[str]):
    if nodo.tag in omitir:
        return
    yield nodo
    for hijo in nodo:
        yield from _recorrer(hijo, omitir)


def _docx(ruta: Path) -> list[Fragmento]:
    with zipfile.ZipFile(ruta) as z:
        raiz = ET.fromstring(z.read("word/document.xml"))
    parrafos: list[tuple[str, bool]] = []
    # Word guarda los cuadros de texto dos veces: Fallback es la copia para versiones viejas.
    for p in _recorrer(raiz, {MC + "Fallback"}):
        if p.tag != W + "p":
            continue
        partes = []
        for n in _propios(p):
            if n.tag == W + "t":
                partes.append(n.text or "")
            elif n.tag in (W + "tab", W + "br"):
                partes.append(" ")
        texto = "".join(partes).strip()
        if texto:
            estilo = p.find(f"{W}pPr/{W}pStyle")
            nombre = (estilo.get(W + "val") or "") if estilo is not None else ""
            # Word en español identifica el estilo «Título 1» como «Ttulo1».
            titulo = bool(re.match(r"(heading|t[ií]?tulo|title)", nombre, re.I))
            parrafos.append((texto, titulo and len(texto) < 150))
    return _seccionar(parrafos)


def _propios(parrafo: ET.Element):
    """Nodos de un párrafo sin entrar en otros párrafos anidados (cuadros de texto)."""
    for hijo in parrafo:
        if hijo.tag in (W + "p", MC + "Fallback"):
            continue
        yield hijo
        yield from _propios(hijo)


def _pptx(ruta: Path) -> list[Fragmento]:
    with zipfile.ZipFile(ruta) as z:
        relaciones = {
            r.get("Id"): r.get("Target", "")
            for r in ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
        }
        orden = ET.fromstring(z.read("ppt/presentation.xml")).iter(P + "sldId")
        fragmentos = []
        for i, diapositiva in enumerate(orden, 1):
            destino = relaciones[diapositiva.get(R + "id")]
            parte = posixpath.normpath(posixpath.join("ppt", destino)).lstrip("/")
            raiz = ET.fromstring(z.read(parte))
            parrafos = (
                "".join(t.text or "" for t in p.iter(A + "t")) for p in raiz.iter(A + "p")
            )
            texto = "\n".join(p for p in parrafos if p.strip())
            fragmentos.append(Fragmento(i, f"Diapositiva {i}", texto))
    return fragmentos


def _texto(ruta: Path) -> list[Fragmento]:
    datos = ruta.read_bytes()
    try:
        texto = datos.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = datos.decode("cp1252", errors="replace")
    markdown = ruta.suffix.lower() == ".md"
    parrafos = []
    for linea in texto.splitlines():
        titulo = re.match(r"#{1,6}\s+(.+)", linea) if markdown else None
        if linea.strip():
            parrafos.append((titulo[1] if titulo else linea.strip(), bool(titulo)))
    return _seccionar(parrafos)


def _seccionar(parrafos: list[tuple[str, bool]]) -> list[Fragmento]:
    """Agrupa párrafos por título y corta las secciones demasiado largas."""
    secciones: list[Fragmento] = []
    actual: list[str] = []
    titulo = ""

    def cerrar() -> None:
        if actual:
            n = len(secciones) + 1
            secciones.append(Fragmento(n, titulo or f"Parte {n}", "\n".join(actual)))
            actual.clear()

    for texto, es_titulo in parrafos:
        if es_titulo:
            cerrar()
            titulo = texto
        elif sum(map(len, actual)) + len(texto) > LARGO_SECCION:
            cerrar()
        actual.append(texto)
    cerrar()
    return secciones
