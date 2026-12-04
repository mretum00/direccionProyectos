"""Repositorio de la BD del RAG (documentos, bloques de contexto, fragmentos y metadatos).

Es el único sitio con consultas a la BD del RAG. La búsqueda no carga la base en memoria:
cada consulta pide a la BD solo lo que necesita (los fragmentos de una versión, unos bloques
concretos...). Si la documentación pasa a una BD externa con búsqueda vectorial (por
ejemplo PostgreSQL + pgvector), solo cambia este archivo: `search_by_vector` se convierte en
un `ORDER BY embedding <=> :vector LIMIT :n` y el resto del backend no se entera.
"""

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
from peewee import fn

from config import settings
from db.models import RAG_TABLES, RagChunk, RagDocument, RagIndexMeta, RagParent, rag_db

# SQLite limita las variables por consulta: se inserta en lotes.
TAMANO_LOTE = 100


class RagRepository:
    def recreate(self) -> None:
        """Deja la BD vacía: borra el archivo si existe y crea las tablas desde cero."""
        self.delete_database()
        with rag_db.connection_context():
            rag_db.create_tables(RAG_TABLES)

    def delete_database(self) -> None:
        """Borra el archivo (lanza PermissionError si otro proceso lo tiene abierto)."""
        rag_db.close()
        if settings.db_path.exists():
            settings.db_path.unlink()

    def add_document(
        self,
        document: RagDocument,
        parents: Iterable[RagParent],
        chunks: Iterable[RagChunk],
    ) -> None:
        """Guarda un documento con sus bloques y fragmentos: o entra todo o nada."""
        with rag_db.connection_context(), rag_db.atomic():
            document.save(force_insert=True)
            RagParent.bulk_create(list(parents), batch_size=TAMANO_LOTE)
            RagChunk.bulk_create(list(chunks), batch_size=TAMANO_LOTE)

    def set_meta(self, values: dict[str, str]) -> None:
        with rag_db.connection_context(), rag_db.atomic():
            for key, value in values.items():
                RagIndexMeta.replace(key=key, value=value).execute()

    def get_meta(self) -> dict[str, str]:
        with rag_db.connection_context():
            if RagIndexMeta._meta.table_name not in rag_db.get_tables():
                return {}
            return {row.key: row.value for row in RagIndexMeta.select()}

    def list_documents(self) -> list[RagDocument]:
        with rag_db.connection_context():
            return list(RagDocument.select().order_by(RagDocument.doc_id))

    def list_parents(self) -> list[RagParent]:
        with rag_db.connection_context():
            return list(RagParent.select())

    def list_chunks(self) -> list[RagChunk]:
        """Todos los fragmentos, con su vector."""
        with rag_db.connection_context():
            return list(RagChunk.select().order_by(RagChunk.doc_id, RagChunk.chunk_id))

    # --- Consultas de la búsqueda -------------------------------------------------------------

    @staticmethod
    def _chunks_with_document():
        """Fragmentos con el código de su documento en `doc_code` (`.objects()` lo deja en la fila)."""
        return (
            RagChunk.select(RagChunk, RagDocument.code.alias("doc_code"))
            .join(RagDocument, on=(RagChunk.doc_id == RagDocument.doc_id))
            .objects()
        )

    @classmethod
    def _chunks_of_version(cls, version: str, doc_types: set[str] | None = None,
                           exclude_types: set[str] | None = None):
        """Fragmentos válidos para la versión (los del caso de servicio mandan sobre los del documento)."""
        consulta = cls._chunks_with_document().where(
            fn.COALESCE(RagChunk.versions, RagDocument.versions).contains(f'"{version}"')
        )
        if doc_types is not None:
            consulta = consulta.where(RagDocument.doc_type.in_(list(doc_types)))
        if exclude_types:
            consulta = consulta.where(RagDocument.doc_type.not_in(list(exclude_types)))
        return consulta

    @staticmethod
    def _with_scores(filas: list[RagChunk], vector: np.ndarray) -> list[tuple[RagChunk, float]]:
        if not filas:
            return []
        matriz = np.vstack([np.frombuffer(f.embedding, dtype=np.float32) for f in filas])
        similitudes = matriz @ vector
        return [(fila, float(similitud)) for fila, similitud in zip(filas, similitudes)]

    def search_by_vector(
        self,
        vector: np.ndarray,
        version: str,
        limit: int,
        doc_types: set[str] | None = None,
        exclude_types: set[str] | None = None,
    ) -> list[tuple[RagChunk, float]]:
        """Los `limit` fragmentos de la versión más parecidos al vector (similitud coseno).

        SQLite no sabe calcular similitudes: filtra por versión y tipo y el producto escalar se
        hace aquí. Los vectores están normalizados, así que el producto escalar es el coseno.
        """
        with rag_db.connection_context():
            filas = list(self._chunks_of_version(version, doc_types, exclude_types))
        puntuadas = self._with_scores(filas, vector)
        puntuadas.sort(key=lambda par: par[1], reverse=True)
        return puntuadas[:limit]

    def chunks_with_codes_in_section(
        self, codes: Iterable[str], version: str, vector: np.ndarray
    ) -> list[tuple[RagChunk, float]]:
        """Fragmentos de la versión cuya sección contiene alguno de los códigos (con su similitud)."""
        codigos = list(codes)
        if not codigos:
            return []
        condicion = RagChunk.section.contains(codigos[0])
        for codigo in codigos[1:]:
            condicion |= RagChunk.section.contains(codigo)
        with rag_db.connection_context():
            filas = list(self._chunks_of_version(version).where(condicion))
        return self._with_scores(filas, vector)

    def best_chunk_of_documents(
        self, doc_codes: Iterable[str], version: str, vector: np.ndarray
    ) -> list[tuple[RagChunk, float]]:
        """El fragmento más parecido al vector de cada documento vigente con esos códigos."""
        codigos = list(doc_codes)
        if not codigos:
            return []
        with rag_db.connection_context():
            filas = list(
                self._chunks_of_version(version)
                .where(RagDocument.code.in_(codigos), RagDocument.superseded == False)  # noqa: E712
            )
        mejores: dict[str, tuple[RagChunk, float]] = {}
        for fila, similitud in self._with_scores(filas, vector):
            if fila.doc_id not in mejores or similitud > mejores[fila.doc_id][1]:
                mejores[fila.doc_id] = (fila, similitud)
        orden = {codigo: i for i, codigo in enumerate(codigos)}
        return sorted(mejores.values(), key=lambda par: orden.get(par[0].doc_code, len(orden)))

    def get_chunks(self, chunk_ids: Iterable[str]) -> list[RagChunk]:
        ids = list(chunk_ids)
        if not ids:
            return []
        with rag_db.connection_context():
            return list(self._chunks_with_document().where(RagChunk.chunk_id.in_(ids)))

    def get_parents(self, parent_ids: Iterable[str]) -> list[RagParent]:
        ids = list(parent_ids)
        if not ids:
            return []
        with rag_db.connection_context():
            return list(RagParent.select().where(RagParent.parent_id.in_(ids)))

    def get_documents(self, doc_ids: Iterable[str]) -> list[RagDocument]:
        ids = list(doc_ids)
        if not ids:
            return []
        with rag_db.connection_context():
            return list(RagDocument.select().where(RagDocument.doc_id.in_(ids)))

    def parents_of_type(self, doc_type: str) -> list[RagParent]:
        """Bloques de los documentos de un tipo, con el código del documento (`doc_code`)."""
        with rag_db.connection_context():
            return list(
                RagParent.select(RagParent, RagDocument.code.alias("doc_code"))
                .join(RagDocument, on=(RagParent.doc_id == RagDocument.doc_id))
                .where(RagDocument.doc_type == doc_type)
                .order_by(RagParent.parent_id)
                .objects()
            )
