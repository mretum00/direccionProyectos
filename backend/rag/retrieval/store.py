"""Acceso de la búsqueda a la base documental, siempre a través de la BD.

No se guarda nada en memoria entre consultas: cada búsqueda pide a la BD lo que necesita.
Así la documentación puede vivir en una BD externa compartida por varios servidores, y si se
regenera la base, la siguiente consulta ya usa la nueva. Las consultas SQL están en
`db/repositories/rag_repository.py`; aquí se convierten las filas en objetos del RAG.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import numpy as np

from config import settings
from db.models import RAG_SCHEMA_VERSION
from db.repositories import RagRepository


class BaseDocumentalNoDisponible(RuntimeError):
    """La BD del RAG no existe o no es compatible con la configuración actual."""


@dataclass(frozen=True)
class Documento:
    doc_id: str
    code: str | None
    title: str
    doc_type: str | None
    source_type: str
    versions: tuple[str, ...]
    version_notes: dict[str, str]
    superseded: bool
    pages: int


@dataclass(frozen=True)
class Bloque:
    parent_id: str
    doc_id: str
    section: str
    page: int | None
    text: str


@dataclass(frozen=True)
class Fragmento:
    chunk_id: str
    parent_id: str
    doc_id: str
    section: str
    page: int | None
    text: str


# --- Comprobaciones -----------------------------------------------------------------------------

def comprobar_compatibilidad(meta: dict[str, str]) -> list[str]:
    """Diferencias entre los parámetros de la BD y la configuración actual."""
    if not meta:
        return ["La BD del RAG no tiene metadatos: regenérala con `python -m rag.ingestion.build_index`."]
    errores = []
    if meta.get("schema_version") != RAG_SCHEMA_VERSION:
        errores.append(f"Esquema de BD {meta.get('schema_version')!r}; se esperaba {RAG_SCHEMA_VERSION!r}.")
    if meta.get("embedding_model") != settings.embedding_model:
        errores.append(
            f"La BD se generó con {meta.get('embedding_model')!r} y el backend usa {settings.embedding_model!r}."
        )
    return errores


def _repositorio() -> RagRepository:
    # SQLite crearía un archivo vacío al conectarse a una ruta que no existe.
    if not settings.db_path.exists():
        raise BaseDocumentalNoDisponible(
            f"No existe la BD del RAG ({settings.db_path}). Genérala con `python -m rag.ingestion.build_index`."
        )
    return RagRepository()


def comprobar_base() -> dict[str, str]:
    """Metadatos de la BD si es utilizable; si no, lanza BaseDocumentalNoDisponible.

    Con otro modelo de embeddings los vectores no son comparables y la búsqueda devolvería basura.
    """
    meta = _repositorio().get_meta()
    errores = comprobar_compatibilidad(meta)
    if errores:
        raise BaseDocumentalNoDisponible(
            " ".join(errores) + " Regenera la BD con `python -m rag.ingestion.build_index`."
        )
    return meta


# --- Conversión de filas ------------------------------------------------------------------------

def _fragmento(fila) -> Fragmento:
    return Fragmento(fila.chunk_id, fila.parent_id, fila.doc_id, fila.section, fila.page, fila.text)


def _bloque(fila) -> Bloque:
    return Bloque(fila.parent_id, fila.doc_id, fila.section, fila.page, fila.text)


def _con_similitud(pares) -> list[tuple[Fragmento, float]]:
    return [(_fragmento(fila), similitud) for fila, similitud in pares]


# --- Consultas ----------------------------------------------------------------------------------

def buscar_por_vector(
    vector: np.ndarray,
    version: str,
    limite: int,
    tipos: set[str] | None = None,
    excluir_tipos: set[str] | None = None,
) -> list[tuple[Fragmento, float]]:
    """Los fragmentos de la versión más parecidos al vector, con su similitud coseno."""
    return _con_similitud(_repositorio().search_by_vector(vector, version, limite, tipos, excluir_tipos))


def fragmentos_con_codigo(codigos: set[str], version: str, vector: np.ndarray) -> list[tuple[Fragmento, float]]:
    """Fragmentos de la versión cuya sección es la entrada de alguno de los códigos."""
    return _con_similitud(_repositorio().chunks_with_codes_in_section(sorted(codigos), version, vector))


def mejor_fragmento_de_documentos(
    codigos_documento: list[str], version: str, vector: np.ndarray
) -> list[tuple[Fragmento, float]]:
    """El fragmento más parecido de cada documento vigente con esos códigos, en ese orden."""
    return _con_similitud(_repositorio().best_chunk_of_documents(codigos_documento, version, vector))


def fragmentos(ids: list[str]) -> dict[str, Fragmento]:
    return {f.chunk_id: _fragmento(f) for f in _repositorio().get_chunks(ids)}


def bloques(ids: list[str]) -> dict[str, Bloque]:
    return {p.parent_id: _bloque(p) for p in _repositorio().get_parents(ids)}


def documentos(ids: list[str]) -> dict[str, Documento]:
    return {
        d.doc_id: Documento(
            d.doc_id, d.code, d.title, d.doc_type, d.source_type, tuple(json.loads(d.versions or "[]")),
            json.loads(d.version_notes or "{}"), bool(d.superseded), d.pages,
        )
        for d in _repositorio().get_documents(ids)
    }


def entradas_de_tipo(doc_type: str) -> list[tuple[str | None, Bloque]]:
    """Bloques de un tipo de documento (p. ej. las entradas del catálogo) con el código de su documento."""
    return [(p.doc_code, _bloque(p)) for p in _repositorio().parents_of_type(doc_type)]
