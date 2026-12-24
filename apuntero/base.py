"""Acceso a la base del índice (SQLite con búsqueda de texto FTS5)."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

ESQUEMA = """
CREATE TABLE IF NOT EXISTS carpetas (ruta TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY,
    hash TEXT NOT NULL UNIQUE,
    total INTEGER NOT NULL DEFAULT 0,
    sin_texto INTEGER NOT NULL DEFAULT 0,
    error TEXT
);
CREATE TABLE IF NOT EXISTS archivos (
    ruta TEXT PRIMARY KEY,
    raiz TEXT NOT NULL,
    nombre TEXT NOT NULL,
    materia TEXT NOT NULL,
    examen INTEGER NOT NULL,
    modificado INTEGER NOT NULL,
    bytes INTEGER NOT NULL,
    documento INTEGER NOT NULL REFERENCES documentos(id)
);
CREATE INDEX IF NOT EXISTS archivos_documento ON archivos(documento);
CREATE TABLE IF NOT EXISTS fragmentos (
    id INTEGER PRIMARY KEY,
    documento INTEGER NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,
    numero INTEGER NOT NULL,
    etiqueta TEXT NOT NULL,
    texto TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS fragmentos_documento ON fragmentos(documento);
CREATE TABLE IF NOT EXISTS vectores (
    fragmento INTEGER NOT NULL REFERENCES fragmentos(id) ON DELETE CASCADE,
    parte INTEGER NOT NULL,
    vector BLOB NOT NULL,
    PRIMARY KEY (fragmento, parte)
) WITHOUT ROWID;
CREATE VIRTUAL TABLE IF NOT EXISTS buscable USING fts5(
    nombre, etiqueta, texto, tokenize = "unicode61 remove_diacritics 2"
);
CREATE TRIGGER IF NOT EXISTS fragmentos_borrado AFTER DELETE ON fragmentos BEGIN
    DELETE FROM buscable WHERE rowid = old.id;
END;
"""


def carpeta_datos() -> Path:
    if propia := os.environ.get("APUNTERO_DATOS"):
        return Path(propia)
    return Path.home() / ".apuntero"


def abrir(ruta: Path | None = None) -> sqlite3.Connection:
    ruta = ruta or carpeta_datos() / "indice.db"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta, timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode = WAL")
    con.execute("PRAGMA synchronous = NORMAL")
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(ESQUEMA)
    return con
