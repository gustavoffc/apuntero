"""Servidor local: solo responde a esta computadora."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import base, buscar, indexar, paginas

WEB = Path(__file__).parent / "web"
_LOCALES = {"127.0.0.1", "localhost"}


class Carpeta(BaseModel):
    ruta: str


class Apertura(BaseModel):
    fragmento: int
    que: str = "archivo"


class Biblioteca:
    """El índice y el trabajo que lo mantiene al día en segundo plano."""

    def __init__(self, con_significado: bool = True) -> None:
        self.con_significado = con_significado
        self.significado = None
        self.estado = {"etapa": "listo", "hechos": 0, "total": 0, "aviso": ""}
        self._trabajando = threading.Lock()
        self._repetir = threading.Event()

    def actualizar(self) -> None:
        self._repetir.set()
        threading.Thread(target=self._trabajar, daemon=True).start()

    def _avance(self, etapa: str, hechos: int, total: int) -> None:
        self.estado |= {"etapa": etapa, "hechos": hechos, "total": total}

    def _trabajar(self) -> None:
        if not self._trabajando.acquire(blocking=False):
            return
        con = base.abrir()
        try:
            while self._repetir.is_set():
                self._repetir.clear()
                raices = [Path(f["ruta"]) for f in con.execute("SELECT ruta FROM carpetas")]
                indexar.actualizar(con, raices, self._avance)
                if self.con_significado and raices:
                    self._completar_significado(con)
        except Exception as e:
            self.estado["aviso"] = f"No se pudo actualizar el índice: {e}"
        finally:
            con.close()
            self.estado["etapa"] = "listo"
            self._trabajando.release()
        if self._repetir.is_set():
            self._trabajar()

    def _completar_significado(self, con) -> None:
        try:
            if self.significado is None:
                self._avance("preparando", 0, 0)
                from .significado import Modelo, Significado

                nuevo = Significado(Modelo())
                nuevo.cargar(con)
                self.significado = nuevo
            self.significado.completar(con, self._avance)
            self.estado["aviso"] = ""
        except Exception as e:
            self.estado["aviso"] = (
                "La búsqueda por significado no está disponible; por palabras funciona igual. "
                f"Detalle: {type(e).__name__}"
            )


def crear(con_significado: bool = True) -> FastAPI:
    biblioteca = Biblioteca(con_significado)

    @asynccontextmanager
    async def ciclo(_: FastAPI):
        biblioteca.actualizar()
        yield

    app = FastAPI(title="Apuntero", lifespan=ciclo, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def solo_local(pedido: Request, seguir):
        # Impide que otra página abierta en el navegador lea los apuntes o abra archivos.
        if pedido.url.hostname not in _LOCALES:
            return JSONResponse({"detail": "Apuntero solo responde a esta computadora"}, 403)
        if pedido.method != "GET" and pedido.headers.get("x-apuntero") != "1":
            return JSONResponse({"detail": "Pedido no permitido"}, 403)
        respuesta = await seguir(pedido)
        respuesta.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        respuesta.headers["X-Content-Type-Options"] = "nosniff"
        respuesta.headers["X-Frame-Options"] = "SAMEORIGIN"
        return respuesta

    def consultar(sql: str, *valores) -> list:
        con = base.abrir()
        try:
            return con.execute(sql, valores).fetchall()
        finally:
            con.close()

    def fragmento(clave: int):
        filas = consultar(
            """SELECT f.*, a.ruta, a.nombre, a.materia, a.examen, d.total
               FROM fragmentos f JOIN documentos d ON d.id = f.documento
               JOIN archivos a ON a.documento = d.id
               WHERE f.id = ? ORDER BY length(a.ruta)""",
            clave,
        )
        if not filas:
            raise HTTPException(404, "Ese resultado ya no está en el índice. Buscá de nuevo.")
        fila = next((f for f in filas if Path(f["ruta"]).is_file()), None)
        if fila is None:
            raise HTTPException(410, "El archivo ya no está en su carpeta. Actualizá el índice.")
        return fila

    def pdf(clave: int, numero: int):
        fila = fragmento(clave)
        if not fila["ruta"].lower().endswith(".pdf") or not 1 <= numero <= fila["total"]:
            raise HTTPException(404, "Esa página no existe")
        return Path(fila["ruta"])

    @app.get("/api/estado")
    def estado():
        totales = consultar(
            """SELECT (SELECT count(*) FROM archivos) AS archivos,
                      (SELECT coalesce(sum(total), 0) FROM documentos) AS paginas,
                      (SELECT coalesce(sum(sin_texto), 0) FROM documentos) AS sin_texto,
                      (SELECT count(*) FROM documentos WHERE error IS NOT NULL) AS con_error"""
        )[0]
        materias = consultar(
            """SELECT materia, count(DISTINCT documento) AS archivos,
                      count(DISTINCT CASE WHEN examen THEN documento END) AS examenes
               FROM archivos GROUP BY materia ORDER BY materia COLLATE NOCASE"""
        )
        return {
            **dict(totales),
            "materias": [dict(m) for m in materias],
            "carpetas": [f["ruta"] for f in consultar("SELECT ruta FROM carpetas ORDER BY ruta")],
            "trabajo": biblioteca.estado,
        }

    @app.get("/api/buscar")
    def hacer_busqueda(q: str, materia: str = "", examenes: bool = False):
        con = base.abrir()
        try:
            encontrados = buscar.buscar(
                con, q[:300], materia or None, examenes, biblioteca.significado, limite=60
            )
        finally:
            con.close()
        return buscar.agrupar(encontrados)

    @app.get("/api/fragmento/{clave}")
    def ver_fragmento(clave: int, q: str = ""):
        fila = fragmento(clave)
        frases, palabras = buscar.interpretar(q)
        tramos, cursor = [], 0
        for a, b in buscar.marcas(fila["texto"], frases, palabras):
            tramos += [
                {"texto": fila["texto"][cursor:a], "marca": False},
                {"texto": fila["texto"][a:b], "marca": True},
            ]
            cursor = b
        tramos.append({"texto": fila["texto"][cursor:], "marca": False})
        vecinos = consultar(
            """SELECT (SELECT id FROM fragmentos WHERE documento = ?1 AND numero < ?2 ORDER BY numero DESC LIMIT 1) AS anterior,
                      (SELECT id FROM fragmentos WHERE documento = ?1 AND numero > ?2 ORDER BY numero LIMIT 1) AS siguiente""",
            fila["documento"], fila["numero"],
        )[0]
        return {
            "id": clave, "numero": fila["numero"], "etiqueta": fila["etiqueta"], "total": fila["total"],
            "nombre": fila["nombre"], "ruta": fila["ruta"], "materia": fila["materia"],
            "pdf": fila["ruta"].lower().endswith(".pdf"), "tramos": tramos, **dict(vecinos),
        }

    @app.get("/api/pagina/{clave}/{numero}")
    def ver_pagina(clave: int, numero: int):
        return Response(paginas.dibujar(pdf(clave, numero), numero), media_type="image/jpeg")

    @app.get("/api/marcas/{clave}/{numero}")
    def ver_marcas(clave: int, numero: int, q: str = ""):
        return paginas.ubicar(pdf(clave, numero), numero, q)

    @app.get("/api/pdf/{clave}")
    def ver_pdf(clave: int):
        return FileResponse(pdf(clave, 1), media_type="application/pdf")

    @app.post("/api/abrir")
    def abrir_archivo(pedido: Apertura):
        ruta = fragmento(pedido.fragmento)["ruta"]
        if sys.platform != "win32":
            destino = ruta if pedido.que == "archivo" else str(Path(ruta).parent)
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", destino])
        elif pedido.que == "carpeta":
            subprocess.Popen(f'explorer /select,"{ruta}"')
        else:
            os.startfile(ruta)
        return {"ok": True}

    @app.post("/api/elegir-carpeta")
    def elegir_carpeta():
        codigo = (
            "import tkinter as t, tkinter.filedialog as d; v = t.Tk(); v.withdraw(); "
            "v.attributes('-topmost', True); "
            "print(ascii(d.askdirectory(title='Elegí una carpeta con apuntes', mustexist=True)))"
        )
        salida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True)
        import ast

        return {"ruta": ast.literal_eval(salida.stdout.strip() or "''") or ""}

    @app.post("/api/carpetas")
    def agregar_carpeta(carpeta: Carpeta):
        ruta = Path(carpeta.ruta.strip().strip('"'))
        if not carpeta.ruta.strip() or not ruta.is_dir():
            raise HTTPException(400, "Esa carpeta no existe. Revisá la ruta.")
        ruta = ruta.resolve()
        for fila in consultar("SELECT ruta FROM carpetas"):
            if ruta.is_relative_to(fila["ruta"]):
                raise HTTPException(400, f"Ya está incluida en {fila['ruta']}")
        con = base.abrir()
        with con:
            con.execute("INSERT INTO carpetas VALUES (?)", (str(ruta),))
        con.close()
        biblioteca.actualizar()
        return {"ok": True}

    @app.delete("/api/carpetas")
    def quitar_carpeta(carpeta: Carpeta):
        con = base.abrir()
        with con:
            con.execute("DELETE FROM carpetas WHERE ruta = ?", (carpeta.ruta,))
        con.close()
        biblioteca.actualizar()
        return {"ok": True}

    @app.post("/api/actualizar")
    def pedir_actualizacion():
        biblioteca.actualizar()
        return {"ok": True}

    app.mount("/", StaticFiles(directory=WEB, html=True))
    return app
