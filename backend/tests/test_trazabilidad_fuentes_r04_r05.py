"""Regresiones para comprobar la atribución de evidencia en R04/R05."""

from types import SimpleNamespace

from services import rag_pipeline
from services.respuestas import extraer_referencias_verificadas


def test_extraer_referencias_verificadas_usa_el_fragmento_identificado_por_el_verificador():
    fragmentos = [
        {
            "chunk_id": "HTM240-DTC-001_Catalogo_DTC.pdf_1",
            "texto": "HTM-0142 corresponde al sensor CMP-18.",
        },
        {
            "chunk_id": "HTM240-CAT-001_Catalogo_componentes.pdf_2",
            "texto": "CMP-10 es el intercambiador de batería y refrigerante.",
        },
    ]
    verificacion = {
        "claims": [{
            "claim": "CMP-10 es el intercambiador de batería y refrigerante.",
            "status": "supported",
            "source_ids": ["HTM240-CAT-001_Catalogo_componentes.pdf_2"],
            "evidence_excerpt": "CMP-10 es el intercambiador de batería y refrigerante",
        }]
    }

    assert extraer_referencias_verificadas(verificacion, fragmentos) == {2}


def test_extraer_referencias_verificadas_no_busca_la_cita_en_otro_fragmento():
    fragmentos = [
        {
            "chunk_id": "HTM240-DTC-001_Catalogo_DTC.pdf_1",
            "texto": "HTM-0142 corresponde al sensor CMP-18.",
        },
        {
            "chunk_id": "HTM240-CAT-001_Catalogo_componentes.pdf_2",
            "texto": "CMP-10 es el intercambiador de batería y refrigerante.",
        },
    ]
    verificacion = {
        "claims": [{
            "claim": "CMP-10 es el intercambiador de batería y refrigerante.",
            "status": "supported",
            "source_ids": ["HTM240-DTC-001_Catalogo_DTC.pdf_1"],
            "evidence_excerpt": "CMP-10 es el intercambiador de batería y refrigerante",
        }]
    }

    assert extraer_referencias_verificadas(verificacion, fragmentos) == set()


def test_extraer_referencias_verificadas_ignora_claims_no_respaldados_e_ids_desconocidos():
    fragmento_id = "HTM240-CAT-001_Catalogo_componentes.pdf_2"
    fragmentos = [{
        "chunk_id": fragmento_id,
        "texto": "CMP-10 es el intercambiador de batería y refrigerante.",
    }]
    verificacion = {
        "claims": [
            {
                "claim": "Afirmación no verificada",
                "status": "not_found",
                "source_ids": [fragmento_id],
                "evidence_excerpt": "CMP-10 es el intercambiador de batería y refrigerante",
            },
            {
                "claim": "Afirmación con identificador inexistente",
                "status": "supported",
                "source_ids": ["HTM240-CAT-999_no_existe_1"],
                "evidence_excerpt": "CMP-10 es el intercambiador de batería y refrigerante",
            },
        ]
    }

    assert extraer_referencias_verificadas(verificacion, fragmentos) == set()


def test_extraer_referencias_verificadas_devuelve_todos_los_indices_validos():
    fragmentos = [
        {
            "chunk_id": "HTM240-CAT-001_Catalogo_componentes.pdf_1",
            "texto": "CMP-10 es el intercambiador de batería y refrigerante.",
        },
        {
            "chunk_id": "HTM240-DTC-001_Catalogo_DTC.pdf_2",
            "texto": "HTM-0142 corresponde al sensor CMP-18.",
        },
        {
            "chunk_id": "HTM240-MAN-001_Manual_general.pdf_3",
            "texto": "El circuito térmico dispone de una bomba auxiliar CMP-02.",
        },
    ]
    verificacion = {
        "claims": [
            {
                "claim": "CMP-10 es el intercambiador.",
                "status": "supported",
                "source_ids": ["HTM240-CAT-001_Catalogo_componentes.pdf_1"],
                "evidence_excerpt": "CMP-10 es el intercambiador de batería y refrigerante",
            },
            {
                "claim": "El circuito dispone de la bomba CMP-02.",
                "status": "supported",
                "source_ids": "HTM240-MAN-001_Manual_general.pdf_3",
                "evidence_excerpt": "El circuito térmico dispone de una bomba auxiliar CMP-02",
            },
        ]
    }

    assert extraer_referencias_verificadas(verificacion, fragmentos) == {1, 3}


def test_extraer_referencias_verificadas_devuelve_vacio_si_claims_no_es_una_lista():
    assert extraer_referencias_verificadas({"claims": None}, []) == set()


def test_verificacion_reviewed_sin_cita_localizable_restringe_la_respuesta(monkeypatch):
    chunk_id = "HTM240-CAT-001_Catalogo_componentes.pdf_2"
    fragmentos = [{
        "chunk_id": chunk_id,
        "texto": "CMP-10 es el intercambiador de batería y refrigerante.",
        "seccion": "CMP-10",
        "pagina": 3,
        "versiones": ["V1.0", "V1.1", "V2.0"],
        "score": 0.8,
    }]
    verificacion = {
        "status": "reviewed",
        "claims_total": 1,
        "claims_supported": 1,
        "claims": [{
            "claim": "CMP-10 es el intercambiador de batería y refrigerante.",
            "status": "supported",
            "source_ids": [chunk_id],
            "evidence_excerpt": "El CMP-10 está conectado al circuito de frenos ABS",
        }],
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
            "### FUENTE\n- [F1] HTM240-CAT-001, pág. 3."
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

    assert resultado["claim_verification"]["status"] == "needs_review"
    assert resultado["claim_verification"]["answer_restricted"] is True
    assert resultado["evidence_status"] == "insufficient"
    assert "no se muestra la respuesta generada" in resultado["message"]["content"]
    assert "CMP-10 es el intercambiador de batería y refrigerante." not in resultado["message"]["content"]
    assert resultado["sources"][0]["citation_status"] == "retrieved"
    paso_busqueda = next(paso for paso in resultado["steps"] if paso["kind"] == "search")
    assert paso_busqueda["fragments"][0]["used"] is False
