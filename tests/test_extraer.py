import zipfile

import pytest
from conftest import hacer_docx, hacer_pdf

from apuntero.extraer import extraer, limpiar


def test_pdf_conserva_el_numero_de_pagina_y_cuenta_las_que_no_tienen_texto(tmp_path):
    pdf = hacer_pdf(tmp_path / "a.pdf", ["Primera página con contenido", "", "Tercera página con contenido"])
    r = extraer(pdf)
    assert [(f.numero, f.etiqueta) for f in r.fragmentos] == [(1, "Página 1"), (3, "Página 3")]
    assert (r.total, r.sin_texto) == (3, 1)


def test_docx_separa_por_titulos_y_no_repite_los_cuadros_de_texto(tmp_path):
    cuadro = "<w:p><w:r><w:t>Texto dentro de un cuadro</w:t></w:r></w:p>"
    docx = hacer_docx(tmp_path / "a.docx", f"""
        <w:p><w:pPr><w:pStyle w:val="Ttulo1"/></w:pPr><w:r><w:t>Normalización</w:t></w:r></w:p>
        <w:p><w:r><w:t>Primera forma </w:t></w:r><w:r><w:t>normal</w:t></w:r></w:p>
        <w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Transacciones</w:t></w:r></w:p>
        <w:p><w:r><mc:AlternateContent><mc:Choice>{cuadro}</mc:Choice><mc:Fallback>{cuadro}</mc:Fallback></mc:AlternateContent></w:r></w:p>
    """)
    f = extraer(docx).fragmentos
    assert [x.etiqueta for x in f] == ["Normalización", "Transacciones"]
    assert "Primera forma normal" in f[0].texto
    assert f[1].texto.count("Texto dentro de un cuadro") == 1


def test_pptx_respeta_el_orden_de_la_presentacion(tmp_path):
    a = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
    ruta = tmp_path / "a.pptx"
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("ppt/presentation.xml", """<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
            xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
            <p:sldIdLst><p:sldId r:id="r2"/><p:sldId r:id="r1"/></p:sldIdLst></p:presentation>""")
        z.writestr("ppt/_rels/presentation.xml.rels",
                   '<R><r Id="r1" Target="slides/slide1.xml"/><r Id="r2" Target="/ppt/slides/slide2.xml"/></R>')
        z.writestr("ppt/slides/slide1.xml", f"<s {a}><a:p><a:t>Esta va en segundo lugar</a:t></a:p></s>")
        z.writestr("ppt/slides/slide2.xml", f"<s {a}><a:p><a:t>Esta va en primer lugar</a:t></a:p></s>")
    assert [(f.etiqueta, f.texto) for f in extraer(ruta).fragmentos] == [
        ("Diapositiva 1", "Esta va en primer lugar"), ("Diapositiva 2", "Esta va en segundo lugar"),
    ]


def test_texto_viejo_de_windows_mantiene_las_tildes(tmp_path):
    ruta = tmp_path / "a.txt"
    ruta.write_bytes("Análisis numérico y ecuación diferencial".encode("cp1252"))
    assert "ecuación" in extraer(ruta).fragmentos[0].texto


@pytest.mark.parametrize("crudo, limpio", [
    ("planifi-\ncación de procesos", "planificación de procesos"),
    ("eﬁciente", "eficiente"),
    ("acción".encode().decode().replace("ó", "o\u0301"), "acción"),
    ("Entidad-\nRelación", "Entidad-\nRelación"),
])
def test_limpiar(crudo, limpio):
    assert limpiar(crudo) == limpio
