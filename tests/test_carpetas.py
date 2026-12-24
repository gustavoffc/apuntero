from pathlib import Path

import pytest

from apuntero.carpetas import buscar_archivos, es_examen, materia

RAIZ = Path("/facultad")


@pytest.mark.parametrize("ruta, esperada", [
    ("2do año/so/teoria.pdf", "so"),
    ("3er año/Tercer Año/Comunicaciones de Datos/U1/a.pdf", "Comunicaciones de Datos"),
    ("Nueva carpeta (2)/Física/a.pdf", "Física"),
    ("suelto.pdf", "Sin materia"),
])
def test_materia(ruta, esperada):
    assert materia(RAIZ / ruta, RAIZ) == esperada


@pytest.mark.parametrize("ruta, esperado", [
    ("so/1er parcial so.pdf", True),
    ("so/1erParcial_2023.pdf", True),
    ("so/Recuperatorio.pdf", True),
    ("so/Parciales/modelo 3.pdf", True),
    ("so/Resumen 1er parcial.pdf", False),
    ("so/Parciales/Resumen teoría.pdf", False),
    ("so/Trabajo Práctico Final.pdf", False),
    ("Diseño/FINAL/patrones.pdf", False),
    ("so/imparcialidad.pdf", False),
])
def test_es_examen(ruta, esperado):
    assert es_examen(RAIZ / ruta, RAIZ) is esperado


def test_ignora_programas_y_temporales(tmp_path):
    for ruta in ("a.pdf", "~$a.docx", "._a.pdf", "foto.png", "x/node_modules/b.md", "py/pyvenv.cfg", "py/c.txt"):
        (tmp_path / ruta).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / ruta).touch()
    assert [r.name for r in buscar_archivos(tmp_path)] == ["a.pdf"]
