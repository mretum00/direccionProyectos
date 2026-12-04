from rag.retrieval.search import buscar


def test_codigo_exacto_va_primero(base_falsa):
    resultados = buscar("¿Qué consumo tiene CMP-09?", "V2.0", 5)
    assert resultados[0].fragmento.section == "CMP-09"
    assert resultados[0].exacto


def test_entrada_exacta_arrastra_el_procedimiento_al_que_remite(base_falsa):
    resultados = buscar("Aparece HTM-0105, ¿qué hago?", "V2.0", 4)
    assert resultados[0].fragmento.section == "HTM-0105"
    assert resultados[1].fragmento.doc_id == "PRC-005.pdf"
    assert resultados[1].referencia


def test_filtra_por_version(base_falsa):
    assert all(r.fragmento.doc_id != "BOL-001.pdf" for r in buscar("intervalo de inspección bomba auxiliar", "V2.0", 20))
    assert any(r.fragmento.doc_id == "BOL-001.pdf" for r in buscar("intervalo de inspección bomba auxiliar", "V1.0", 20))


def test_limita_fragmentos_por_documento(base_falsa):
    resultados = buscar("bomba caudal refrigerante", "V2.0", 10)
    por_documento = {}
    for r in resultados:
        por_documento[r.fragmento.doc_id] = por_documento.get(r.fragmento.doc_id, 0) + 1
    assert max(por_documento.values()) <= 2


def test_filtro_por_tipo(base_falsa):
    resultados = buscar("ventilador a tope", "V2.0", 3, tipos={"DIC"})
    assert resultados and all(r.fragmento.doc_id == "DIC.pdf" for r in resultados)


def test_sin_candidatos_devuelve_lista_vacia(base_falsa):
    assert buscar("lo que sea", "V9.9", 5) == []


def test_cada_consulta_lee_la_bd(base_falsa):
    """Sin caché en memoria: un cambio en la BD se ve en la siguiente búsqueda."""
    from db.models import RagChunk, rag_db

    assert buscar("¿Qué consumo tiene CMP-09?", "V2.0", 5)[0].fragmento.section == "CMP-09"
    with rag_db.connection_context():
        RagChunk.delete().where(RagChunk.section == "CMP-09").execute()
    assert all(r.fragmento.section != "CMP-09" for r in buscar("¿Qué consumo tiene CMP-09?", "V2.0", 5))


def test_sin_bd_la_base_no_esta_disponible(monkeypatch, tmp_path):
    from dataclasses import replace

    import pytest

    from rag.retrieval import store

    monkeypatch.setattr(store, "settings", replace(store.settings, db_path=tmp_path / "no_existe.db"))
    with pytest.raises(store.BaseDocumentalNoDisponible):
        store.comprobar_base()
    assert not (tmp_path / "no_existe.db").exists()
