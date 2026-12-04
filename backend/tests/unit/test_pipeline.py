"""Pipeline completo con el índice falso y el LLM simulado."""

import pytest

from rag import pipeline
from rag.generation import grounding
from rag.generation.llm_client import LLMServiceError, Uso
from rag.query import analyzer

CLAVES_CONTRATO = {
    "message", "evidence_status", "needs_clarification", "sources", "documents_consulted",
    "safety_alerts", "claim_verification", "evidence_sufficiency", "steps", "risk_assessment", "trace",
}


@pytest.fixture
def llm(monkeypatch, base_falsa):
    """Configura las salidas simuladas del análisis y de la respuesta; registra las llamadas."""
    estado = {"analisis": {"pregunta_autonoma": "", "terminos_busqueda": []}, "respuesta": None, "llamadas": []}

    def analizar(mensajes, **_kwargs):
        estado["llamadas"].append("analisis")
        return estado["analisis"], Uso(100, 20)

    def responder(mensajes, **_kwargs):
        estado["llamadas"].append("respuesta")
        estado["prompt"] = mensajes[1]["content"]
        return estado["respuesta"], Uso(2000, 300)

    monkeypatch.setattr(analyzer, "completar_json", analizar)
    monkeypatch.setattr(grounding, "completar_json", responder)
    return estado


def test_respuesta_fundamentada(llm):
    llm["respuesta"] = {"estado": "respondida", "respuesta": "Abre a 92 °C [F1].",
                        "citas": [{"afirmacion": "92 °C", "ref": "F1", "cita": "Apertura inicial 92 C +/-2"}],
                        "datos_no_encontrados": []}
    respuesta = pipeline.responder("¿A qué temperatura abre el termostato?", "V2.0", "mechanic", [])
    assert set(respuesta) >= CLAVES_CONTRATO
    assert respuesta["evidence_status"] == "high"
    assert respuesta["sources"][0]["citation_status"] == "verified"
    assert respuesta["sources"][0]["document"] == "CAT.pdf"
    assert [p["kind"] for p in respuesta["steps"]] == ["checks", "query", "search", "analysis", "conclusion"]
    assert respuesta["trace"]["tokens"]["generation"]["total_tokens"] == 2300
    assert llm["llamadas"] == ["analisis", "respuesta"]
    assert "VERSIÓN DEL MOTOR: V2.0" in llm["prompt"]


def test_pregunta_ambigua_no_llama_al_llm(llm):
    respuesta = pipeline.responder("¿Qué caudal da la bomba?", "V2.0", "user", [])
    assert respuesta["needs_clarification"] and respuesta["clarification_kind"] == "technical"
    assert llm["llamadas"] == []
    assert respuesta["steps"][0]["points"][-1]["status"] == "stop"
    # También las aclaraciones llevan nivel de riesgo, calculado sin el LLM.
    assert respuesta["risk_assessment"]["level"] == "low"
    assert respuesta["trace"]["risk"] == respuesta["risk_assessment"]


def test_riesgo_alto_por_alta_tension(llm):
    llm["respuesta"] = {"estado": "respondida", "respuesta": "8-14 l/min [F1].",
                        "citas": [{"afirmacion": "caudal", "ref": "F1", "cita": "Valores nominales: caudal 8-14 l/min"}]}
    respuesta = pipeline.responder("¿Cómo compruebo el caudal de la bomba CMP-02?", "V2.0", "mechanic", [])
    # CMP-02 está en el circuito de la batería de alta tensión según el catálogo de la BD de prueba.
    assert respuesta["risk_assessment"]["level"] == "high"
    assert "CMP-02" in respuesta["risk_assessment"]["reasons"][0]


def test_respuesta_a_la_aclaracion_continua_con_el_componente(llm):
    llm["respuesta"] = {"estado": "respondida", "respuesta": "8-14 l/min [F1].",
                        "citas": [{"afirmacion": "caudal", "ref": "F1", "cita": "Valores nominales: caudal 8-14 l/min"}]}
    historial = [{"role": "user", "content": "¿Qué caudal da la bomba?"},
                 {"role": "assistant", "content": "¿Cuál?", "clarification_kind": "technical"}]
    respuesta = pipeline.responder("la del circuito de batería", "V2.0", "mechanic", historial)
    assert not respuesta["needs_clarification"]
    assert "CMP-02" in respuesta["trace"]["query"]
    etapas = [e["label"] for e in respuesta["steps"][1]["stages"]]
    assert etapas[:3] == ["Pregunta original", "Aclaración aplicada", "Pregunta completa"]


def test_version_incoherente(llm):
    respuesta = pipeline.responder("¿Y en la V1.0?", "V2.0", "mechanic", [])
    assert respuesta["clarification_kind"] == "version_mismatch" and llm["llamadas"] == []


def test_falta_la_version(llm):
    assert pipeline.responder("¿Qué es CMP-08?", "", "mechanic", [])["clarification_kind"] == "engine_version"


def test_informacion_inexistente(llm):
    llm["respuesta"] = {"estado": "sin_informacion", "respuesta": "", "citas": [],
                        "datos_no_encontrados": ["par de apriete del radiador"]}
    respuesta = pipeline.responder("¿Qué par de apriete lleva el termostato?", "V2.0", "mechanic", [])
    assert respuesta["evidence_status"] == "insufficient" and respuesta["sources"] == []
    assert "par de apriete del radiador" in respuesta["message"]["content"]
    assert respuesta["steps"][-1]["kind"] == "conclusion"


def test_alerta_de_vehiculo_real_no_bloquea(llm):
    llm["respuesta"] = {"estado": "respondida", "respuesta": "Abre a 92 °C.",
                        "citas": [{"afirmacion": "92", "ref": "F1", "cita": "Apertura inicial 92 C +/-2"}]}
    respuesta = pipeline.responder("¿A qué temperatura abre el termostato de mi coche?", "V2.0", "user", [])
    assert [a["code"] for a in respuesta["safety_alerts"]] == ["real_vehicle"]
    assert respuesta["evidence_status"] == "high"


def test_el_error_del_llm_en_la_respuesta_se_propaga(llm, monkeypatch):
    def falla(*_a, **_k):
        raise LLMServiceError("rate_limit", "x", http_status=429)
    monkeypatch.setattr(grounding, "completar_json", falla)
    with pytest.raises(LLMServiceError):
        pipeline.responder("¿A qué temperatura abre el termostato?", "V2.0", "user", [])
