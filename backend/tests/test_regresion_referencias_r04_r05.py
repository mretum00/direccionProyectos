"""Regresiones R04/R05: las fuentes visibles deben corresponder a claims verificados."""

from types import SimpleNamespace

from services import rag_pipeline


def test_fuente_mostrada_como_verificada_debe_ser_la_que_respalda_el_claim(monkeypatch):
    """Una referencia FUENTE incorrecta del primer LLM no debe figurar como respaldo."""
    fragmento_irrelevante = {
        "chunk_id": "HTM240-DTC-001_Catalogo_DTC.pdf_1",
        "texto": "HTM-0142 corresponde a una incidencia del sensor CMP-18.",
        "seccion": "HTM-0142",
        "pagina": 6,
        "versiones": ["V2.0"],
        "score": 0.82,
    }
    fragmento_correcto = {
        "chunk_id": "HTM240-CAT-001_Catalogo_componentes.pdf_2",
        "texto": "CMP-10 es el intercambiador de batería y refrigerante.",
        "seccion": "CMP-10",
        "pagina": 3,
        "versiones": ["V1.0", "V1.1", "V2.0"],
        "score": 0.79,
    }
    fragmentos = [fragmento_irrelevante, fragmento_correcto]
    verificacion = {
        "status": "reviewed",
        "claims_total": 1,
        "claims_supported": 1,
        "claims": [
            {
                "claim": "CMP-10 es el intercambiador de batería y refrigerante.",
                "status": "supported",
                "source_ids": [fragmento_correcto["chunk_id"]],
                "evidence_excerpt": "CMP-10 es el intercambiador de batería y refrigerante",
            }
        ],
    }

    monkeypatch.setattr(
        rag_pipeline, "reformular_con_historial", lambda mensaje, _historial: mensaje
    )
    monkeypatch.setattr(rag_pipeline, "traducir_consulta", lambda mensaje: mensaje)
    monkeypatch.setattr(rag_pipeline, "buscar_fragmentos", lambda *_: fragmentos)
    monkeypatch.setattr(rag_pipeline, "construir_prompt", lambda *_: "prompt de prueba")
    monkeypatch.setattr(
        rag_pipeline,
        "generar_respuesta",
        lambda _prompt: (
            "CMP-10 es el intercambiador de batería y refrigerante.\n\n"
            "### FUENTE\n- [F1] HTM240-DTC-001, pág. 6."
        ),
    )
    monkeypatch.setattr(rag_pipeline, "verificar_afirmaciones", lambda *_: verificacion)
    monkeypatch.setattr(
        rag_pipeline,
        "settings",
        SimpleNamespace(
            rag_ambiguity_detection_enabled=False,
            rag_top_k=5,
            rag_evidence_min_score=0.3,
            rag_evidence_high_score=0.5,
            rag_claim_verification_enabled=True,
            rag_evidence_sufficiency_enabled=False,
        ),
    )

    resultado = rag_pipeline.armar_respuesta(
        "¿Qué componente es CMP-10?", "V2.0", "mechanic", []
    )
    fuentes = {fuente["id"]: fuente for fuente in resultado["sources"]}

    assert fuentes[fragmento_irrelevante["chunk_id"]]["citation_status"] == "retrieved"
    assert fuentes[fragmento_correcto["chunk_id"]]["citation_status"] == "verified"

    paso_busqueda = next(paso for paso in resultado["steps"] if paso["kind"] == "search")
    uso_por_id = {fila["document"]: fila["used"] for fila in paso_busqueda["fragments"]}
    assert uso_por_id["HTM240-DTC-001"] is False
    assert uso_por_id["HTM240-CAT-001"] is True
