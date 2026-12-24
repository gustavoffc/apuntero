"""Recorre las carpetas de apuntes y deduce materia y tipo de cada archivo."""

from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Iterator
from pathlib import Path

from .extraer import EXTENSIONES

IGNORADAS = {
    "node_modules", "site-packages", "__pycache__", "__macosx", "venv", "env",
    "$recycle.bin", "system volume information", "target", "build", "dist",
}
MAXIMO_BYTES = 300 * 1024 * 1024

_ORDINAL = r"(1er|1ro|2do|3er|3ro|4to|5to|primer|segundo|tercer|cuarto|quinto)"
_GENERICA = re.compile(
    rf"^({_ORDINAL}\s+(ano|cuatrimestre)|(ano|nivel)\s*\d|[1-5]-?\s*(ano|anio)|nueva carpeta.*|files|otros|varios|utn)$"
)
_EXAMEN = re.compile(r"\b(parcial(es|ito|itos)?|final(es)?|recu(peratorios?)?|examen(es)?|coloquios?)\b")
_CARPETA_EXAMEN = re.compile(r"\b(parciales|finales|examenes|recuperatorios)\b")
_NO_EXAMEN = re.compile(
    r"\b(resumen\w*|apuntes?|teoria|teorico para|tp\d*|tpi|trabajo|informe|proyecto|integrador|"
    r"entrega|guia|programa|temario|preparacion|defensa|clase|unidad|presentacion|version final|libro)\b"
)


def sin_tildes(texto: str) -> str:
    plano = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in plano if unicodedata.category(c) != "Mn")


def _palabras(texto: str) -> str:
    """«1erParcial_2023» → «1er parcial 2023», para reconocer palabras pegadas."""
    texto = re.sub(r"(?<=[a-záéíóúñ])(?=[A-Z])", " ", texto)
    texto = re.sub(r"(?<=\d)(?=[A-Z][a-z])|(?<=\der)(?=[A-Zp])", " ", texto)
    texto = re.sub(r"(?<=[A-Za-z])(?=\d{4})", " ", texto)
    return " ".join(re.split(r"[\s_\-.()]+", sin_tildes(texto))).strip()


def buscar_archivos(raiz: Path) -> Iterator[Path]:
    for carpeta, subcarpetas, archivos in os.walk(raiz):
        # Un entorno de Python o una instalación no son apuntes.
        if "pyvenv.cfg" in archivos or "python.exe" in archivos:
            subcarpetas.clear()
            continue
        subcarpetas[:] = sorted(
            s for s in subcarpetas if s.lower() not in IGNORADAS and not s.startswith(".")
        )
        for nombre in sorted(archivos):
            if nombre.startswith((".", "~$")):
                continue
            if os.path.splitext(nombre)[1].lower() in EXTENSIONES:
                yield Path(carpeta, nombre)


def materia(ruta: Path, raiz: Path) -> str:
    """Primera carpeta debajo de la raíz que no sea un año ni un nombre genérico."""
    for parte in ruta.relative_to(raiz).parts[:-1]:
        if not _GENERICA.match(_palabras(parte)):
            return parte.strip()
    return "Sin materia"


def es_examen(ruta: Path, raiz: Path) -> bool:
    nombre = _palabras(ruta.stem)
    if _NO_EXAMEN.search(nombre):
        return False
    if _EXAMEN.search(nombre):
        return True
    return any(_CARPETA_EXAMEN.search(_palabras(p)) for p in ruta.relative_to(raiz).parts[-3:-1])
