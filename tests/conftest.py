"""Arma apuntes de prueba mínimos, sin depender de archivos ajenos."""

import zipfile
from pathlib import Path

import pytest

from apuntero import base

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'


def hacer_pdf(ruta: Path, paginas: list[str], rotar: int = 0) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    hijos = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(paginas)))
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{hijos}] /Count {len(paginas)} >>".encode(),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for i, texto in enumerate(paginas):
        objetos.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Rotate {rotar} /Contents {5 + 2 * i} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>".encode()
        )
        plano = texto.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)").encode("cp1252")
        dibujo = b"BT /F1 20 Tf 60 700 Td (" + plano + b") Tj ET"
        objetos.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(dibujo), dibujo))
    salida, posiciones = bytearray(b"%PDF-1.4\n"), []
    for n, objeto in enumerate(objetos, 1):
        posiciones.append(len(salida))
        salida += b"%d 0 obj\n%s\nendobj\n" % (n, objeto)
    tabla = len(salida)
    salida += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    salida += b"".join(b"%010d 00000 n \n" % p for p in posiciones)
    salida += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objetos) + 1, tabla)
    ruta.write_bytes(salida)
    return ruta


def hacer_docx(ruta: Path, cuerpo: str) -> Path:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("word/document.xml", f"<w:document {W}><w:body>{cuerpo}</w:body></w:document>")
    return ruta


@pytest.fixture
def apuntes(tmp_path):
    raiz = tmp_path / "facultad"
    hacer_pdf(raiz / "2do año/Sistemas Operativos/Unidad 3.pdf", [
        "Introducción a los procesos y sus estados",
        "La planificación SRTF elige el proceso con menor tiempo restante",
    ])
    hacer_pdf(raiz / "2do año/Sistemas Operativos/Parciales/1er parcial 2024.pdf", [
        "Ejercicio 1: resolver con planificación SRTF y memoria fija",
    ])
    hacer_pdf(raiz / "3er año/Redes/Capas.pdf", ["El modelo OSI divide las redes en siete capas"])
    return raiz


@pytest.fixture
def con(tmp_path, monkeypatch):
    monkeypatch.setenv("APUNTERO_DATOS", str(tmp_path / "datos"))
    conexion = base.abrir()
    yield conexion
    conexion.close()
