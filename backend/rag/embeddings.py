"""Modelo de embeddings, compartido por la ingesta y la búsqueda.

El modelo por defecto es `intfloat/multilingual-e5-small` (384 dimensiones, hasta 512 tokens).
Los modelos E5 se entrenaron con prefijos: "query: " para la pregunta y "passage: " para
los fragmentos. Sin ellos la similitud empeora, así que se aplican aquí y en ningún otro sitio.
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

from config import settings


@lru_cache(maxsize=1)
def _modelo():
    # Import diferido: cargar sentence-transformers tarda varios segundos.
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(settings.embedding_model)


def max_tokens() -> int:
    """Longitud máxima que lee el modelo; lo que pase de ahí no influye en el vector."""
    return int(_modelo().max_seq_length)


def contar_tokens(texto: str) -> int:
    return len(_modelo().tokenizer(texto)["input_ids"])


def _codificar(textos: list[str], prefijo_e5: str) -> np.ndarray:
    """Vectores normalizados (float32): el producto escalar de dos de ellos es la similitud coseno."""
    prefijo = prefijo_e5 if "e5" in settings.embedding_model.lower() else ""
    vectores = _modelo().encode(
        [prefijo + texto for texto in textos],
        batch_size=32,
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
    return vectores.astype(np.float32)


def codificar_pasajes(textos: list[str]) -> np.ndarray:
    """Vectores de los fragmentos que se indexan."""
    return _codificar(textos, "passage: ")


def codificar_consulta(texto: str) -> np.ndarray:
    """Vector de una consulta."""
    return _codificar([texto], "query: ")[0]
