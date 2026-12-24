"""Mantiene el índice al día leyendo solo los archivos nuevos o modificados."""

from __future__ import annotations

import hashlib
import os
import sqlite3
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ProcessPoolExecutor, as_completed
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import Path

from .carpetas import MAXIMO_BYTES, buscar_archivos, es_examen, materia
from .extraer import Extraccion, extraer

Avance = Callable[[str, int, int], None]


@dataclass
class Resumen:
    nuevos: int = 0
    iguales: int = 0
    quitados: int = 0
    con_error: int = 0


@dataclass(frozen=True)
class _Lectura:
    ruta: Path
    hash: str = ""
    extraccion: Extraccion | None = None
    error: str | None = None


def _huella(ruta: Path) -> str:
    with ruta.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _leer(ruta: Path, conocidos: frozenset[str]) -> _Lectura:
    try:
        huella = _huella(ruta)
    except OSError as e:
        return _Lectura(ruta, error=str(e))
    if huella in conocidos:
        return _Lectura(ruta, huella)
    try:
        return _Lectura(ruta, huella, extraer(ruta))
    except Exception as e:  # Un archivo roto no puede frenar a los demás.
        return _Lectura(ruta, huella, Extraccion([], 0, 0), f"{type(e).__name__}: {e}")


def _leer_todos(rutas: list[Path], conocidos: frozenset[str]) -> Iterator[_Lectura]:
    """Lee en paralelo. Si un PDF tira abajo un proceso, sigue con los demás."""
    if not rutas:
        return
    pendientes = set(rutas)
    trabajadores = max(1, min(12, (os.cpu_count() or 2) // 2, len(rutas)))
    try:
        with ProcessPoolExecutor(trabajadores) as grupo:
            futuros = {grupo.submit(_leer, r, conocidos): r for r in rutas}
            for futuro in as_completed(futuros):
                lectura = futuro.result()
                pendientes.discard(futuros[futuro])
                yield lectura
    except BrokenProcessPool:
        for ruta in sorted(pendientes):
            try:
                with ProcessPoolExecutor(1) as grupo:
                    yield grupo.submit(_leer, ruta, conocidos).result()
            except BrokenProcessPool:
                yield _Lectura(ruta, error="El archivo está dañado y no se pudo leer")


def actualizar(
    con: sqlite3.Connection,
    raices: Iterable[Path],
    avance: Avance = lambda etapa, hechos, total: None,
) -> Resumen:
    raices = [Path(r).resolve() for r in raices]
    resumen = Resumen()
    guardados = {f["ruta"]: f for f in con.execute("SELECT * FROM archivos")}
    vistos: set[str] = set()
    por_leer: dict[Path, tuple[Path, os.stat_result]] = {}

    avance("buscando", 0, 0)
    for raiz in raices:
        if not raiz.is_dir():
            # Un disco desconectado no borra lo que ya estaba indexado.
            vistos.update(r for r, f in guardados.items() if f["raiz"] == str(raiz))
            continue
        for ruta in buscar_archivos(raiz):
            if str(ruta) in vistos:
                continue
            try:
                datos = ruta.stat()
            except OSError:
                continue
            if datos.st_size > MAXIMO_BYTES:
                continue
            vistos.add(str(ruta))
            previo = guardados.get(str(ruta))
            if previo and (previo["modificado"], previo["bytes"]) == (datos.st_mtime_ns, datos.st_size):
                resumen.iguales += 1
            else:
                por_leer[ruta] = (raiz, datos)

    conocidos = frozenset(f["hash"] for f in con.execute("SELECT hash FROM documentos"))
    for hechos, lectura in enumerate(_leer_todos(list(por_leer), conocidos), 1):
        raiz, datos = por_leer[lectura.ruta]
        if lectura.hash:
            _guardar(con, lectura, raiz, datos)
            resumen.nuevos += 1
        if lectura.error:
            resumen.con_error += 1
        if hechos % 50 == 0:
            con.commit()
        avance("leyendo", hechos, len(por_leer))

    for ruta in guardados.keys() - vistos:
        con.execute("DELETE FROM archivos WHERE ruta = ?", (ruta,))
        resumen.quitados += 1
    con.execute("DELETE FROM documentos WHERE id NOT IN (SELECT documento FROM archivos)")
    con.commit()
    return resumen


def _guardar(con: sqlite3.Connection, lectura: _Lectura, raiz: Path, datos: os.stat_result) -> None:
    fila = con.execute("SELECT id FROM documentos WHERE hash = ?", (lectura.hash,)).fetchone()
    if fila:
        documento = fila["id"]
    else:
        contenido = lectura.extraccion
        documento = con.execute(
            "INSERT INTO documentos (hash, total, sin_texto, error) VALUES (?, ?, ?, ?)",
            (lectura.hash, contenido.total, contenido.sin_texto, lectura.error),
        ).lastrowid
        for f in contenido.fragmentos:
            clave = con.execute(
                "INSERT INTO fragmentos (documento, numero, etiqueta, texto) VALUES (?, ?, ?, ?)",
                (documento, f.numero, f.etiqueta, f.texto),
            ).lastrowid
            con.execute(
                "INSERT INTO buscable (rowid, nombre, etiqueta, texto) VALUES (?, ?, ?, ?)",
                (clave, lectura.ruta.stem.replace("_", " "), f.etiqueta, f.texto),
            )
    con.execute(
        "INSERT OR REPLACE INTO archivos VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (
            str(lectura.ruta), str(raiz), lectura.ruta.name, materia(lectura.ruta, raiz),
            es_examen(lectura.ruta, raiz), datos.st_mtime_ns, datos.st_size, documento,
        ),
    )
