"""Dibuja páginas de PDF y ubica en ellas las palabras buscadas."""

from __future__ import annotations

import ctypes
import threading
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as c

from .buscar import interpretar, marcas

# PDFium no admite dos llamadas al mismo tiempo.
_candado = threading.Lock()
_ESCALA = 10_000


@lru_cache(maxsize=48)
def dibujar(ruta: Path, numero: int, ancho: int = 1400) -> bytes:
    with _candado, pdfium.PdfDocument(ruta) as pdf:
        pagina = pdf[numero - 1]
        imagen = pagina.render(scale=min(6, ancho / pagina.get_width())).to_pil()
        pagina.close()
    salida = BytesIO()
    imagen.convert("RGB").save(salida, "JPEG", quality=88)
    return salida.getvalue()


def ubicar(ruta: Path, numero: int, consulta: str) -> list[dict]:
    """Rectángulos a resaltar, en fracciones del ancho y del alto de la página."""
    frases, palabras = interpretar(consulta)
    with _candado, pdfium.PdfDocument(ruta) as pdf:
        pagina = pdf[numero - 1]
        letras = pagina.get_textpage()
        codigos = (c.FPDFText_GetUnicode(letras, i) for i in range(letras.count_chars()))
        texto = "".join(chr(n) if 31 < n < 0x110000 else " " for n in codigos)
        rectangulos = []
        for desde, hasta in marcas(texto, frases, palabras):
            rectangulos += [_a_imagen(pagina, r) for r in _renglones(letras, desde, hasta)]
        letras.close()
        pagina.close()
    return [{"x": x1, "y": y1, "ancho": x2 - x1, "alto": y2 - y1} for x1, y1, x2, y2 in rectangulos]


def _renglones(letras, desde: int, hasta: int) -> list[list[float]]:
    """Une las letras de una coincidencia; si cruza de renglón, devuelve uno por cada parte."""
    renglones: list[list[float]] = []
    for i in range(desde, hasta):
        x1, y1, x2, y2 = letras.get_charbox(i, loose=True)
        if x2 <= x1 or y2 <= y1:
            continue
        ultimo = renglones[-1] if renglones else None
        if ultimo and x1 >= ultimo[0] and abs(y1 - ultimo[1]) < ultimo[3] - ultimo[1]:
            ultimo[1:] = [min(ultimo[1], y1), max(ultimo[2], x2), max(ultimo[3], y2)]
        else:
            renglones.append([x1, y1, x2, y2])
    return renglones


def _a_imagen(pagina, caja: list[float]) -> tuple[float, float, float, float]:
    """Pasa a fracciones de la imagen; PDFium contempla páginas giradas o recortadas."""
    esquinas = []
    for x, y in (caja[:2], caja[2:]):
        px, py = ctypes.c_int(), ctypes.c_int()
        c.FPDF_PageToDevice(pagina, 0, 0, _ESCALA, _ESCALA, 0, x, y, px, py)
        esquinas.append((px.value / _ESCALA, py.value / _ESCALA))
    (ax, ay), (bx, by) = esquinas
    return min(ax, bx), min(ay, by), max(ax, bx), max(ay, by)
