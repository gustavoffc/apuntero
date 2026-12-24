import time

import pytest
from conftest import hacer_pdf
from fastapi.testclient import TestClient

from apuntero.paginas import ubicar
from apuntero.servidor import crear

PROPIO = {"x-apuntero": "1"}


@pytest.fixture
def cliente(con, apuntes):
    with TestClient(crear(con_significado=False), base_url="http://127.0.0.1") as c:
        assert c.post("/api/carpetas", json={"ruta": str(apuntes)}, headers=PROPIO).status_code == 200
        for _ in range(100):
            estado = c.get("/api/estado").json()
            if estado["trabajo"]["etapa"] == "listo" and estado["archivos"] == 3:
                break
            time.sleep(0.05)
        else:
            pytest.fail(f"El índice no terminó: {estado}")
        yield c


def test_de_la_busqueda_a_la_pagina(cliente):
    archivos = cliente.get("/api/buscar", params={"q": "srtf"}).json()
    parte = next(a for a in archivos if a["nombre"] == "Unidad 3.pdf")["partes"][0]
    f = cliente.get(f"/api/fragmento/{parte['id']}", params={"q": "srtf"}).json()
    assert (f["numero"], f["total"], f["pdf"]) == (2, 2, True)
    assert [t["texto"] for t in f["tramos"] if t["marca"]] == ["SRTF"]
    imagen = cliente.get(f"/api/pagina/{parte['id']}/2")
    assert imagen.headers["content-type"] == "image/jpeg" and len(imagen.content) > 1000
    assert len(cliente.get(f"/api/marcas/{parte['id']}/2", params={"q": "srtf"}).json()) == 1
    assert cliente.get(f"/api/pagina/{parte['id']}/3").status_code == 404


def test_otra_pagina_web_no_puede_usarlo(cliente):
    assert cliente.get("/api/estado", headers={"host": "malicioso.com"}).status_code == 403
    assert cliente.post("/api/actualizar").status_code == 403


def test_carpetas_invalidas_o_repetidas(cliente, apuntes):
    for ruta in ("", str(apuntes / "no existe"), str(apuntes), str(apuntes / "3er año")):
        assert cliente.post("/api/carpetas", json={"ruta": ruta}, headers=PROPIO).status_code == 400


@pytest.mark.parametrize("giro, vertical", [(0, False), (90, True)])
def test_el_resaltado_cae_sobre_la_palabra(tmp_path, giro, vertical):
    pdf = hacer_pdf(tmp_path / "a.pdf", ["Una palabra marcada en la hoja"], giro)
    [caja] = ubicar(pdf, 1, "marcada")
    # El texto arranca en x=60, y=700 de una hoja de 600 x 800.
    assert (caja["alto"] > caja["ancho"]) is vertical
    if not giro:
        assert 0.25 < caja["x"] < 0.35 and 0.09 < caja["y"] < 0.13
