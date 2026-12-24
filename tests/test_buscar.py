import shutil

import pytest
from conftest import hacer_pdf

from apuntero.buscar import buscar, es_indice, extracto, marcas
from apuntero.indexar import actualizar


def lugares(resultados):
    return [(r["nombre"], r["numero"]) for r in resultados]


def test_encuentra_la_pagina_sin_importar_tildes_ni_mayusculas(con, apuntes):
    actualizar(con, [apuntes])
    r = buscar(con, "PLANIFICACION srtf")
    assert set(lugares(r)) == {("Unidad 3.pdf", 2), ("1er parcial 2024.pdf", 1)}
    assert {r["coincidencia"] for r in r} == {"todas"}


def test_filtra_por_examen_y_materia(con, apuntes):
    actualizar(con, [apuntes])
    assert lugares(buscar(con, "srtf", solo_examenes=True)) == [("1er parcial 2024.pdf", 1)]
    assert buscar(con, "srtf", materia="Redes") == []


@pytest.mark.parametrize("consulta", ["red", "redes", "capa", '"siete capas"', "modelo OSI"])
def test_singular_plural_y_frases(con, apuntes, consulta):
    actualizar(con, [apuntes])
    assert ("Capas.pdf", 1) in lugares(buscar(con, consulta))


@pytest.mark.parametrize("consulta", ["", "   ", '"', "AND OR NOT", "a* (b", '""', "NEAR(", "c++", "%_'"])
def test_consultas_raras_no_rompen(con, apuntes, consulta):
    actualizar(con, [apuntes])
    assert isinstance(buscar(con, consulta), list)


def test_un_archivo_repetido_aparece_una_vez(con, apuntes):
    shutil.copy(apuntes / "3er año/Redes/Capas.pdf", apuntes / "3er año/Redes/Capas (1).pdf")
    actualizar(con, [apuntes])
    r = buscar(con, "osi")
    assert len(r) == 1 and r[0]["copias"] == 2


def test_solo_relee_lo_que_cambio(con, apuntes):
    actualizar(con, [apuntes])
    assert actualizar(con, [apuntes]).nuevos == 0
    hacer_pdf(apuntes / "3er año/Redes/Capas.pdf", ["Ahora habla de enrutamiento dinámico y estático"])
    r = actualizar(con, [apuntes])
    assert (r.nuevos, r.iguales) == (1, 2)
    assert buscar(con, "osi") == []
    assert lugares(buscar(con, "enrutamiento")) == [("Capas.pdf", 1)]


def test_borrar_un_archivo_lo_saca_del_indice(con, apuntes):
    actualizar(con, [apuntes])
    (apuntes / "3er año/Redes/Capas.pdf").unlink()
    assert actualizar(con, [apuntes]).quitados == 1
    assert buscar(con, "osi") == []


def test_un_disco_desconectado_no_borra_el_indice(con, apuntes):
    actualizar(con, [apuntes])
    apuntes.rename(apuntes.with_name("otra"))
    assert actualizar(con, [apuntes]).quitados == 0
    assert buscar(con, "osi")


def test_un_pdf_roto_no_frena_a_los_demas(con, apuntes):
    (apuntes / "roto.pdf").write_bytes(b"esto no es un pdf")
    r = actualizar(con, [apuntes])
    assert (r.nuevos, r.con_error) == (4, 1)
    assert buscar(con, "osi")


def test_marcas_y_extracto():
    texto = "Las raíces de la función. Otra función y una raíz."
    assert [texto[a:b] for a, b in marcas(texto, [], ["funciones", "raiz"])] == ["raíces", "función", "función", "raíz"]
    tramos = extracto("relleno " * 200 + "el dato buscado está acá " + "relleno " * 200, [], ["dato", "buscado"])
    assert [t["texto"] for t in tramos if t["marca"]] == ["dato", "buscado"]
    assert sum(len(t["texto"]) for t in tramos) < 300


def test_reconoce_el_indice_de_un_libro():
    assert es_indice("\n".join(f"{n}.1 Tema número {n} {n * 12}" for n in range(1, 20)))
    assert not es_indice("\n".join(["La ley de Gauss relaciona el flujo con la carga encerrada"] * 20 + ["Figura 3"]))
