"""Pruebas con la BD real del RAG y el modelo de embeddings (marca `integration`).

    python -m pytest -m integration

Requieren haber generado la BD con `python -m rag.ingestion.build_index`. No llaman al LLM.
"""

import pytest

from config import settings
from rag.query.ambiguity import analizar_componentes
from rag.retrieval.context import construir_contexto
from db.repositories import RagRepository
from rag.retrieval import store
from rag.retrieval.search import buscar

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def base():
    if not settings.db_path.exists():
        pytest.skip("No existe la BD del RAG")
    return store.comprobar_base()


def test_la_bd_es_compatible_con_la_configuracion(base):
    assert store.comprobar_compatibilidad(base) == []
    fragmentos = RagRepository().list_chunks()
    assert fragmentos
    assert set(store.bloques([f.parent_id for f in fragmentos])) == {f.parent_id for f in fragmentos}


@pytest.mark.parametrize("pregunta, version, esperado", [
    ("¿A qué temperatura empieza a abrir el termostato electrónico CMP-08?", "V2.0", "HTM240-CAT-001_Catalogo_componentes.pdf#S8"),
    ("¿Cuánto tarda la autocomprobación del sistema al dar el contacto?", "V1.1", "HTM240-OPE-001"),
    ("¿Cada cuánto se sustituye por completo el refrigerante?", "V2.0", "HTM240-BOL-006"),
    ("Aparece el código HTM-0105. ¿Qué herramientas necesito para el procedimiento recomendado?", "V1.1", "HTM240-PRC-005"),
])
def test_recupera_el_documento_esperado(base, pregunta, version, esperado):
    contexto = construir_contexto(buscar(pregunta, version, settings.rag_top_k), version, settings.rag_context_max_chars)
    assert any(b.id.startswith(esperado) for b in contexto)


def test_la_edicion_sustituida_solo_aparece_en_su_version(base):
    for version, visible in (("V1.0", True), ("V2.0", False)):
        resultados = buscar("verificación de la bomba eléctrica auxiliar A corriente nominal", version, 30)
        documentos = store.documentos([r.fragmento.doc_id for r in resultados])
        assert any(d.superseded for d in documentos.values()) is visible


def test_ambiguedad_con_el_catalogo_real(base):
    assert {c.codigo for c in analizar_componentes("¿Qué caudal da la bomba?").ambiguedad.opciones} == {"CMP-01", "CMP-02", "CMP-03"}
    assert {c.codigo for c in analizar_componentes("¿Qué rango tiene el sensor de temperatura?").ambiguedad.opciones} == {
        "CMP-14", "CMP-15", "CMP-16", "CMP-20"}
    assert analizar_componentes("¿Qué caudal da la bomba auxiliar A?").ambiguedad is None
