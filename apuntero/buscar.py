"""Combina la búsqueda por palabras con la búsqueda por significado."""

from __future__ import annotations

import re
import sqlite3
from typing import TYPE_CHECKING

from .carpetas import sin_tildes

if TYPE_CHECKING:
    from .significado import Significado

VACIAS = set(
    "a al algo ante como con cual cuales cuando de del desde donde e el ella en entre era es esta "
    "este esto fue ha hace hacer hay la las le lo los mas me mi muy no nos o para pero por porque "
    "que quien se segun ser si sin sobre son su sus te tiene un una uno unos unas y ya "
    "the of and to in is for".split()
)
CANDIDATOS = 200
_K = 60


def _raiz(palabra: str) -> str:
    """Saca el plural en español: «funciones» → «funcion», «raices» → «raiz»."""
    if len(palabra) > 4 and palabra.endswith("ces"):
        return palabra[:-3] + "z"
    if len(palabra) > 4 and palabra.endswith("es") and palabra[-3] in "lnrd":
        return palabra[:-2]
    if len(palabra) > 3 and palabra.endswith("s") and not palabra.endswith("is"):
        return palabra[:-1]
    return palabra


def _termino(palabra: str) -> str:
    raiz = _raiz(palabra)
    formas = {palabra, raiz, raiz + "s", raiz + "es"}
    if raiz.endswith("z"):
        formas.add(raiz[:-1] + "ces")
    opciones = [f'"{f}"' for f in sorted(formas)]
    # Con raíces cortas el comodín trae ruido: «red*» encontraría «reduce».
    if len(raiz) >= 6:
        opciones = [f'"{raiz}"*'] + [o for o in opciones if not o.startswith(f'"{raiz}')]
    return "(" + " OR ".join(opciones) + ")"


def interpretar(consulta: str) -> tuple[list[str], list[str]]:
    """Separa las frases entre comillas del resto de las palabras importantes."""
    plana = sin_tildes(consulta)
    frases = [" ".join(re.findall(r"\w+", f)) for f in re.findall(r'"([^"]+)"', plana)]
    resto = re.findall(r"\w+", re.sub(r'"[^"]*"', " ", plana))
    utiles = [p for p in resto if p not in VACIAS]
    return [f for f in frases if f], utiles or ([] if frases else resto)


def es_indice(texto: str) -> bool:
    """Reconoce el índice de un libro: casi todos sus renglones terminan en un número de página."""
    renglones = [r for r in texto.split("\n") if len(r) > 3]
    numerados = sum(bool(re.search(r"[^\W\d].*\s\d{1,4}(, \d{1,4})*$", r)) for r in renglones)
    return len(renglones) >= 12 and numerados / len(renglones) > 0.45


def buscar(
    con: sqlite3.Connection,
    consulta: str,
    materia: str | None = None,
    solo_examenes: bool = False,
    significado: Significado | None = None,
    limite: int = 40,
) -> list[dict]:
    frases, palabras = interpretar(consulta)
    if not frases and not palabras:
        return []

    condiciones, valores = ["1 = 1"], []
    if materia:
        condiciones.append("a.materia = ?")
        valores.append(materia)
    if solo_examenes:
        condiciones.append("a.examen = 1")
    filtro = f"SELECT a.documento FROM archivos a WHERE {' AND '.join(condiciones)}"

    fijas = [f'"{f}"' for f in frases]
    terminos = [_termino(p) for p in palabras]

    def por_palabras(expresion: str) -> list[int]:
        filas = con.execute(
            f"""SELECT f.id FROM buscable JOIN fragmentos f ON f.id = buscable.rowid
                WHERE buscable MATCH ? AND f.documento IN ({filtro})
                ORDER BY bm25(buscable, 4.0, 2.5, 1.0) LIMIT ?""",
            (expresion, *valores, CANDIDATOS),
        )
        return [f["id"] for f in filas]

    exactos = por_palabras(" AND ".join(fijas + terminos))
    parciales: list[int] = []
    if len(terminos) > 1 and len(exactos) < limite:
        opciones = "(" + " OR ".join(terminos) + ")"
        ya = set(exactos)
        parciales = [i for i in por_palabras(" AND ".join([*fijas, opciones])) if i not in ya]

    # Una frase entre comillas pide coincidencia literal: ahí el significado no opina.
    cercanos: list[int] = []
    if significado and not frases:
        permitidos = None
        if materia or solo_examenes:
            permitidos = {
                f["id"]
                for f in con.execute(f"SELECT id FROM fragmentos WHERE documento IN ({filtro})", valores)
            }
        cercanos = [i for i, _ in significado.parecidos(consulta, permitidos, 50)]

    puntos: dict[int, float] = {}
    for lista, peso in ((exactos, 1.5), (parciales, 0.6), (cercanos, 1.0)):
        for puesto, clave in enumerate(lista):
            puntos[clave] = puntos.get(clave, 0) + peso / (_K + puesto)

    # El índice de un libro nombra todos los temas y no explica ninguno: va después.
    for clave in puntos:
        if es_indice(con.execute("SELECT texto FROM fragmentos WHERE id = ?", (clave,)).fetchone()[0]):
            puntos[clave] /= 4

    con_palabras = set(exactos) | set(parciales)
    todas = set(exactos)
    resultados, vistos = [], set()
    for clave in sorted(puntos, key=puntos.get, reverse=True):
        fila = con.execute(
            f"""SELECT f.id, f.documento, f.numero, f.etiqueta, f.texto, a.ruta, a.nombre, a.materia, a.examen,
                       (SELECT count(*) FROM archivos c WHERE c.documento = f.documento) AS copias
                FROM fragmentos f JOIN archivos a ON a.documento = f.documento
                WHERE f.id = ? AND {' AND '.join(condiciones)}
                ORDER BY length(a.ruta) LIMIT 1""",
            (clave, *valores),
        ).fetchone()
        # El mismo apunte guardado como otro PDF cambia el archivo, pero no el texto.
        huella = re.sub(r"\W+", "", sin_tildes(fila["texto"]))[:600]
        if huella in vistos:
            continue
        vistos.add(huella)
        resultados.append({
            "id": fila["id"],
            "numero": fila["numero"],
            "etiqueta": fila["etiqueta"],
            "ruta": fila["ruta"],
            "nombre": fila["nombre"],
            "materia": fila["materia"],
            "examen": bool(fila["examen"]),
            "copias": fila["copias"],
            "coincidencia": "todas" if clave in todas else "algunas" if clave in con_palabras else "significado",
            "extracto": extracto(fila["texto"], frases, palabras),
        })
        if len(resultados) == limite:
            break
    return resultados


def _plano_alineado(texto: str) -> str:
    """Quita tildes conservando el largo, para que las posiciones sigan valiendo."""
    return "".join((sin_tildes(c) or c)[0] for c in texto)


def marcas(texto: str, frases: list[str], palabras: list[str]) -> list[tuple[int, int]]:
    """Posiciones del texto que coinciden con lo buscado."""
    patrones = [r"\W+".join(map(re.escape, f.split())) for f in frases]
    for p in palabras:
        raiz = _raiz(p)
        cola = r"\w*" if len(raiz) >= 6 else r"(?:s|es)?"
        patrones.append(rf"(?:{re.escape(raiz)}{cola}|{re.escape(p)})")
        if raiz.endswith("z"):
            patrones.append(re.escape(raiz[:-1]) + "ces")
    if not patrones:
        return []
    return [m.span() for m in re.finditer(rf"\b(?:{'|'.join(patrones)})\b", _plano_alineado(texto))]


def extracto(texto: str, frases: list[str], palabras: list[str], largo: int = 260) -> list[dict]:
    """Recorta la zona con más palabras distintas, en tramos marcados o sin marcar."""
    texto = re.sub(r"\s+", " ", texto)
    puntos = marcas(texto, frases, palabras)
    inicio = 0
    if puntos:
        plano = _plano_alineado(texto)

        def variedad(desde: int) -> int:
            return len({plano[a:b][:5] for a, b in puntos if desde <= a < desde + largo - 40})

        inicio = max(0, max((a for a, _ in puntos[:200]), key=variedad) - 40)
        if inicio:
            espacio = texto.find(" ", inicio, inicio + 30)
            inicio = espacio + 1 if espacio >= 0 else inicio
    fin = min(len(texto), inicio + largo)
    if fin < len(texto):
        fin = max(texto.rfind(" ", inicio, fin), inicio + largo // 2)

    tramos, cursor = [], inicio
    for a, b in puntos:
        if a < cursor or b > fin:
            continue
        if a > cursor:
            tramos.append({"texto": texto[cursor:a], "marca": False})
        tramos.append({"texto": texto[a:b], "marca": True})
        cursor = b
    tramos.append({"texto": texto[cursor:fin] + ("…" if fin < len(texto) else ""), "marca": False})
    if inicio:
        tramos.insert(0, {"texto": "…", "marca": False})
    return tramos


def agrupar(resultados: list[dict]) -> list[dict]:
    """Junta las páginas de un mismo archivo, en el orden del mejor resultado."""
    grupos: dict[str, dict] = {}
    propias = ("id", "numero", "etiqueta", "coincidencia", "extracto")
    for r in resultados:
        grupo = grupos.setdefault(
            r["ruta"], {k: v for k, v in r.items() if k not in propias} | {"partes": []}
        )
        grupo["partes"].append({k: r[k] for k in propias})
    return list(grupos.values())
