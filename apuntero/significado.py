"""Búsqueda por significado con un modelo multilingüe que corre en esta computadora."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable

import numpy as np

from .base import carpeta_datos

MODELO = "Xenova/multilingual-e5-small"
DIMENSION = 384
LARGO_PARTE = 1200
_BLOQUE = 256


def partir(texto: str) -> list[str]:
    """Corta en partes que el modelo pueda leer enteras, sin partir palabras."""
    partes = []
    while len(texto) > LARGO_PARTE:
        corte = texto.rfind(" ", LARGO_PARTE // 2, LARGO_PARTE)
        corte = corte if corte > 0 else LARGO_PARTE
        partes.append(texto[:corte])
        texto = texto[corte:].lstrip()
    # Una cola mínima no aporta y ensucia los resultados.
    if not partes or len(texto) > 150:
        partes.append(texto)
    return partes


class Modelo:
    def __init__(self) -> None:
        from fastembed import TextEmbedding
        from fastembed.common.model_description import ModelSource, PoolingType

        if MODELO not in {m["model"] for m in TextEmbedding.list_supported_models()}:
            TextEmbedding.add_custom_model(
                model=MODELO, pooling=PoolingType.MEAN, normalization=True,
                sources=ModelSource(hf=MODELO), dim=DIMENSION,
                model_file="onnx/model_quantized.onnx",
            )
        self._red = TextEmbedding(MODELO, cache_dir=str(carpeta_datos() / "modelo"))

    def textos(self, textos: list[str]) -> np.ndarray:
        return self._calcular([f"passage: {t}" for t in textos])

    def pregunta(self, texto: str) -> np.ndarray:
        return self._calcular([f"query: {texto}"])[0]

    def _calcular(self, textos: list[str]) -> np.ndarray:
        return np.stack(list(self._red.embed(textos, batch_size=32))).astype(np.float32)


class Significado:
    """Guarda los vectores en memoria y encuentra los más parecidos a una pregunta."""

    def __init__(self, modelo: Modelo) -> None:
        self.modelo = modelo
        self._ids = np.empty(0, np.int64)
        self._vectores = np.empty((0, DIMENSION), np.float32)
        self._candado = threading.Lock()

    def completar(self, con: sqlite3.Connection, avance: Callable[[str, int, int], None]) -> int:
        """Calcula los vectores que falten, de los apuntes cortos a los libros."""
        faltan = [
            f["id"]
            for f in con.execute(
                """SELECT f.id FROM fragmentos f JOIN documentos d ON d.id = f.documento
                   WHERE f.id NOT IN (SELECT fragmento FROM vectores) ORDER BY d.total, f.id"""
            )
        ]
        for inicio in range(0, len(faltan), _BLOQUE):
            avance("entendiendo", inicio, len(faltan))
            bloque = faltan[inicio : inicio + _BLOQUE]
            filas = con.execute(
                f"SELECT id, texto FROM fragmentos WHERE id IN ({','.join('?' * len(bloque))})", bloque
            )
            partes = [(f["id"], i, t) for f in filas for i, t in enumerate(partir(f["texto"]))]
            # Con largos parecidos en cada lote, el modelo no pierde tiempo en relleno.
            partes.sort(key=lambda p: len(p[2]))
            vectores = self.modelo.textos([t for _, _, t in partes]).astype(np.float16)
            # Cada bloque se guarda entero: si se corta, la próxima vez sigue desde ahí.
            with con:
                con.executemany(
                    "INSERT OR IGNORE INTO vectores SELECT ?1, ?2, ?3 "
                    "WHERE EXISTS (SELECT 1 FROM fragmentos WHERE id = ?1)",
                    [(clave, n, v.tobytes()) for (clave, n, _), v in zip(partes, vectores)],
                )
            if inicio // _BLOQUE % 20 == 19:
                self.cargar(con)
        self.cargar(con)
        return len(faltan)

    def cargar(self, con: sqlite3.Connection) -> None:
        filas = con.execute("SELECT fragmento, vector FROM vectores").fetchall()
        ids = np.array([f["fragmento"] for f in filas], np.int64)
        crudo = b"".join(f["vector"] for f in filas)
        vectores = np.frombuffer(crudo, np.float16).reshape(-1, DIMENSION).astype(np.float32)
        with self._candado:
            self._ids, self._vectores = ids, vectores

    def parecidos(self, consulta: str, permitidos: set[int] | None, limite: int) -> list[tuple[int, float]]:
        with self._candado:
            ids, vectores = self._ids, self._vectores
        if not len(ids):
            return []
        puntajes = vectores @ self.modelo.pregunta(consulta)
        mejores: dict[int, float] = {}
        for i in np.argsort(-puntajes):
            clave = int(ids[i])
            if clave not in mejores and (permitidos is None or clave in permitidos):
                mejores[clave] = float(puntajes[i])
                if len(mejores) == limite:
                    break
        return list(mejores.items())
