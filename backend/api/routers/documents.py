"""Documentación de solo lectura: versiones admitidas, documentos indexados y el PDF de cada uno.

- GET /api/versions: versiones del sistema que ofrece el selector del frontend.
- GET /api/documents: documentos de la BD del RAG.
- GET /api/documents/{filename}/file: el PDF, para abrirlo en el navegador.

Los documentos se añaden regenerando la BD del RAG (`python -m rag.ingestion.build_index`), no desde la app.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from api.schemas import DocumentsListResponse, VersionsResponse
from config import ENGINE_VERSIONS, settings
from db.repositories import RagRepository

router = APIRouter(prefix="/api", tags=["documents"])


@router.get("/versions", response_model=VersionsResponse)
def list_versions():
    return {"versions": list(ENGINE_VERSIONS)}


@router.get("/documents", response_model=DocumentsListResponse)
def list_documents():
    """Documentos de la BD del RAG, ordenados por nombre de archivo."""
    if not settings.db_path.exists():
        return {"documents": []}
    repositorio = RagRepository()
    creada = repositorio.get_meta().get("created_at")
    subido_en = creada or datetime.fromtimestamp(settings.db_path.stat().st_mtime, tz=timezone.utc).isoformat()
    return {
        "documents": [
            {
                "id": documento.doc_id,
                "filename": documento.doc_id,
                "type": documento.source_type,
                "engine_version": _texto_versiones(json.loads(documento.versions)),
                "pages": documento.pages,
                "uploaded_at": subido_en,
                "status": "processed",
            }
            for documento in repositorio.list_documents()
        ]
    }


@router.get("/documents/{filename}/file")
def get_document_file(filename: str):
    """Devolver el PDF para abrirlo en el navegador (inline = se muestra, no se descarga)."""
    ruta = _ruta_pdf(filename)
    if ruta is None:
        raise HTTPException(status_code=404, detail="Documento no encontrado")
    return FileResponse(ruta, media_type="application/pdf", filename=ruta.name, content_disposition_type="inline")


def _texto_versiones(versiones: list[str]) -> str:
    ordenadas = [v for v in ENGINE_VERSIONS if v in versiones]
    return "Todas las versiones" if set(ordenadas) == set(ENGINE_VERSIONS) else ", ".join(ordenadas)


def _ruta_pdf(nombre: str) -> Path | None:
    """Ruta del PDF con ese nombre dentro de la carpeta de manuales, o None si no existe.

    Se busca entre los PDF que hay en disco en vez de construir la ruta con el texto recibido:
    así nadie puede pedir "../../.env" y salirse de la carpeta de manuales.
    """
    return next((ruta for ruta in settings.manuals_dir.rglob("*.pdf") if ruta.name == nombre), None)
