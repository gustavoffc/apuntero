"""Punto de entrada: `python -m apuntero`."""

import argparse
import socket
import threading
import webbrowser
from pathlib import Path

import uvicorn

from . import __version__, base
from .servidor import crear


def main() -> None:
    opciones = argparse.ArgumentParser("apuntero", description="Buscador local de apuntes")
    opciones.add_argument("carpetas", nargs="*", type=Path, help="carpetas para agregar al índice")
    opciones.add_argument("--puerto", type=int, default=8765)
    opciones.add_argument("--sin-navegador", action="store_true")
    opciones.add_argument("--sin-significado", action="store_true", help="buscar solo por palabras")
    opciones.add_argument("--version", action="version", version=__version__)
    args = opciones.parse_args()

    direccion = f"http://127.0.0.1:{args.puerto}"
    with socket.socket() as prueba:
        ocupado = prueba.connect_ex(("127.0.0.1", args.puerto)) == 0
    if ocupado:
        print(f"El puerto {args.puerto} ya está en uso. Si es Apuntero, está en {direccion}")
        return

    con = base.abrir()
    with con:
        for carpeta in args.carpetas:
            if not carpeta.is_dir():
                opciones.error(f"no existe la carpeta {carpeta}")
            con.execute("INSERT OR IGNORE INTO carpetas VALUES (?)", (str(carpeta.resolve()),))
    con.close()

    if not args.sin_navegador:
        threading.Timer(1.2, webbrowser.open, [direccion]).start()
    print(f"Apuntero está en {direccion}. Para cerrarlo: Ctrl+C")
    uvicorn.run(crear(not args.sin_significado), host="127.0.0.1", port=args.puerto, log_level="warning")


if __name__ == "__main__":
    main()
