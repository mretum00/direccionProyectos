"""Configuración compartida por las pruebas del backend.

- Añade backend/ al path para poder ejecutar pytest desde cualquier carpeta.
- `base_falsa`: una BD del RAG pequeña en un archivo temporal, con embeddings deterministas
  (bolsa de palabras), para probar búsqueda, ambigüedad y pipeline con consultas reales a la BD
  pero sin cargar el modelo ni la BD real. Las pruebas con la BD real están en
  tests/integration (marca `integration`).
"""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from db.models import RAG_SCHEMA_VERSION, RagChunk, RagDocument, RagParent, rag_db  # noqa: E402
from db.repositories import RagRepository  # noqa: E402
from rag.ingestion.chunking import texto_para_vector  # noqa: E402
from rag.retrieval import search, store  # noqa: E402
from rag.retrieval.store import Documento  # noqa: E402
from rag.texto import tokens  # noqa: E402

DIMENSIONES = 256
TODAS = ("V1.0", "V1.1", "V2.0")


def vector_falso(texto: str) -> np.ndarray:
    """Embedding determinista: bolsa de palabras (recortadas a 6 letras) proyectada con un hash."""
    vector = np.zeros(DIMENSIONES, dtype=np.float32)
    for raiz in (t if any(c.isdigit() for c in t) else t[:6] for t in tokens(texto)):
        vector[int(hashlib.md5(raiz.encode()).hexdigest(), 16) % DIMENSIONES] += 1.0
    norma = np.linalg.norm(vector)
    return vector / norma if norma else vector


DOCUMENTOS = [
    Documento("CAT.pdf", "HTM240-CAT-001", "HTM240-CAT-001 — Catálogo de componentes", "CAT", "manual", TODAS, {}, False, 3),
    Documento("DTC.pdf", "HTM240-DTC-001", "HTM240-DTC-001 — Catálogo de códigos DTC", "DTC", "dtc_catalog", TODAS, {}, False, 2),
    Documento("PRC-005.pdf", "HTM240-PRC-005", "HTM240-PRC-005 — Prueba funcional del electroventilador", "PRC", "manual", TODAS, {}, False, 1),
    Documento("PRC-003.pdf", "HTM240-PRC-003", "HTM240-PRC-003 — Verificación de la bomba auxiliar A", "PRC", "manual", TODAS,
              {"V1.0": "La edición sustituida indica una corriente de 3-5 A para V1.0."}, False, 1),
    Documento("BOL-001.pdf", "HTM240-BOL-001", "HTM240-BOL-001 — Boletín solo para V1.0", "BOL", "manual", ("V1.0",), {}, False, 1),
    Documento("DIC.pdf", "HTM240-DIC-001", "HTM240-DIC-001 — Diccionario técnico", "DIC", "glossary", TODAS, {}, False, 1),
]

# (id bloque, documento, sección, texto)
BLOQUES = [
    ("CAT.pdf#S1", "CAT.pdf", "CMP-01", "CMP-01 — Bomba mecanica de refrigerante • Función: Impulsar refrigerante • Circuito / ubicación funcional: Circuito termico del motor de combustion • Valores nominales: caudal 60 l/min"),
    ("CAT.pdf#S2", "CAT.pdf", "CMP-02", "CMP-02 — Bomba electrica auxiliar A (circuito bateria) • Función: Refrigerar la batería • Circuito / ubicación funcional: Circuito termico de la bateria de alta tension • Valores nominales: caudal 8-14 l/min"),
    ("CAT.pdf#S3", "CAT.pdf", "CMP-03", "CMP-03 — Bomba electrica auxiliar B (circuito electronica de potencia) • Función: Refrigerar el inversor • Circuito / ubicación funcional: Circuito de refrigeracion de electronica de potencia • Valores nominales: caudal 6-10 l/min"),
    ("CAT.pdf#S8", "CAT.pdf", "CMP-08", "CMP-08 — Termostato electronico • Función: Regular el paso al radiador • Circuito / ubicación funcional: Circuito termico del motor de combustion • Valores nominales: Apertura inicial 92 C +/-2"),
    ("CAT.pdf#S9", "CAT.pdf", "CMP-09", "CMP-09 — Electroventilador de velocidad variable • Función: Forzar aire por los radiadores • Circuito / ubicación funcional: Circuitos motor y batería • Valores nominales: consumo max 18A"),
    ("DTC.pdf#S5", "DTC.pdf", "HTM-0105", "HTM-0105 — Electroventilador sin respuesta • Posibles causas: Motor del ventilador danado; fusible fundido • Procedimiento recomendado: HTM240-PRC-005"),
    ("DTC.pdf#S6", "DTC.pdf", "HTM-0106", "HTM-0106 — Presión baja en el circuito motor • Posibles causas: fuga en manguitos • Procedimiento recomendado: HTM240-PRC-009"),
    ("PRC-005.pdf#doc", "PRC-005.pdf", "Documento completo", "Perfil autorizado Técnico Nivel 2 • Herramientas necesarias HTM-SCAN y tacómetro óptico • Pasos 1. Ordenar consignas de 25 %, 50 % y 100 % de PWM al electroventilador"),
    ("PRC-003.pdf#doc", "PRC-003.pdf", "Documento completo", "Pasos 1. Activar la bomba auxiliar CMP-02 al 100 % y medir el caudal a los 15 segundos • Valores esperados 8-14 l/min"),
    ("BOL-001.pdf#doc", "BOL-001.pdf", "Documento completo", "Boletín: el intervalo de inspección de la bomba auxiliar A en V1.0 pasa a 15.000 km"),
    ("DIC.pdf#T1", "DIC.pdf", "Ventilador a tope", "Ventilador a tope: expresión coloquial para el electroventilador CMP-09 funcionando al 100 %"),
]


def _crear_base(ruta: Path) -> None:
    rag_db.init(str(ruta))
    repositorio = RagRepository()
    repositorio.recreate()
    for documento in DOCUMENTOS:
        propios = [b for b in BLOQUES if b[1] == documento.doc_id]
        padres = [RagParent(parent_id=b[0], doc_id=b[1], section=b[2], page=1, text=b[3]) for b in propios]
        fragmentos = []
        for b in propios:
            seccion = b[2] if b[2] != "Documento completo" else "Pasos"
            vector = vector_falso(texto_para_vector(documento.title, seccion, b[3]))
            fragmentos.append(RagChunk(chunk_id=f"{b[0]}.0", parent_id=b[0], doc_id=b[1], section=seccion,
                                       page=1, text=b[3], embedding=vector.tobytes()))
        repositorio.add_document(
            RagDocument(doc_id=documento.doc_id, code=documento.code, title=documento.title,
                        doc_type=documento.doc_type, source_type=documento.source_type,
                        versions=json.dumps(list(documento.versions)),
                        version_notes=json.dumps(documento.version_notes), superseded=documento.superseded,
                        pages=documento.pages),
            padres, fragmentos,
        )
    repositorio.set_meta({"schema_version": RAG_SCHEMA_VERSION, "embedding_model": store.settings.embedding_model})


@pytest.fixture
def base_falsa(tmp_path, monkeypatch):
    """BD del RAG temporal con los documentos de arriba; los embeddings de consulta quedan simulados."""
    original = rag_db.database
    ruta = tmp_path / "rag_prueba.db"
    monkeypatch.setattr(store, "settings", replace(store.settings, db_path=ruta))
    monkeypatch.setattr(search, "codificar_consulta", vector_falso)
    import db.repositories.rag_repository as rag_repository

    monkeypatch.setattr(rag_repository, "settings", replace(rag_repository.settings, db_path=ruta))
    _crear_base(ruta)
    yield {b[0]: b[3] for b in BLOQUES}
    rag_db.close()
    rag_db.init(original)
