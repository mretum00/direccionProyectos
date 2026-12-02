"""Regresiones R06: consultas y aclaraciones sobre mantenimiento de transmisión."""

from types import SimpleNamespace

import pytest

from services import rag_pipeline
from services.ambiguedad import (
    consulta_autonoma_tras_aclaracion,
    detectar_aclaracion_tecnica,
    responde_a_aclaracion,
    seleccion_tras_aclaracion,
)


PREGUNTA_MANTENIMIENTO = "¿Cada cuánto tengo que hacer el mantenimiento?"
ACLARACION_MANTENIMIENTO = (
    "¿De qué elemento o intervención necesitas conocer el intervalo de mantenimiento: "
    "refrigerante, filtro del circuito de batería CMP-24, bomba auxiliar A/B o "
    "electroventilador CMP-09? También puedes indicar otra operación concreta."
)


def _historial_mantenimiento():
    return [
        {"role": "user", "content": PREGUNTA_MANTENIMIENTO},
        {
            "role": "assistant",
            "content": ACLARACION_MANTENIMIENTO,
            "clarification_kind": "technical",
        },
    ]


@pytest.mark.parametrize(
    "pregunta",
    [
        "¿Cuál es el intervalo de mantenimiento del aceite de la caja de cambios?",
        "¿Cuál es el intervalo de mantenimiento del aceite de transmisión?",
        "¿Cuál es el intervalo de mantenimiento de la caja de velocidades?",
    ],
)
def test_pregunta_de_mantenimiento_que_identifica_transmision_no_pide_aclaracion(pregunta):
    assert detectar_aclaracion_tecnica(pregunta) is None


@pytest.mark.parametrize(
    "respuesta",
    [
        "Aceite de la caja de cambios",
        "Aceite de transmisión",
        "Transmisión",
        "Caja de velocidades",
    ],
)
def test_respuesta_libre_resuelve_aclaracion_de_mantenimiento(respuesta):
    historial = _historial_mantenimiento()

    resultado = seleccion_tras_aclaracion(respuesta, historial)

    assert resultado == (
        PREGUNTA_MANTENIMIENTO,
        "aceite de transmisión de la caja de cambios",
    )
    assert responde_a_aclaracion(respuesta, historial) is True


def test_aclaracion_de_transmision_se_combina_con_la_pregunta_original():
    consulta = consulta_autonoma_tras_aclaracion(
        "Aceite de la caja de cambios",
        _historial_mantenimiento(),
    )

    assert consulta is not None
    assert PREGUNTA_MANTENIMIENTO in consulta
    assert "aceite de transmisión de la caja de cambios" in consulta
    assert "no vuelvas a solicitarla" in consulta


def test_respuesta_vaga_no_resuelve_aclaracion_de_mantenimiento():
    historial = _historial_mantenimiento()

    assert seleccion_tras_aclaracion("No sé", historial) is None
    assert consulta_autonoma_tras_aclaracion("No sé", historial) is None
    # Sigue considerándose una respuesta a la aclaración, por lo que el pipeline
    # puede repetirla sin iniciar una búsqueda con un objetivo inventado.
    assert responde_a_aclaracion("No sé", historial) is True


def test_aclaracion_libre_de_transmision_continua_hasta_r07(monkeypatch):
    """La aclaración resuelta debe buscar y permitir que R07 se abstenga."""
    fragmentos = [
        {
            "chunk_id": "HTM240-BOL-006_Boletin.pdf_1",
            "score": 0.82,
            "texto": "El intervalo correcto de refrigerante es de 60.000 km o 48 meses.",
            "pagina": 1,
            "seccion": "BOL-006",
            "versiones": ["V1.0", "V1.1", "V2.0"],
        }
    ]
    suficiencia_insuficiente = {
        "status": "insufficient",
        "requested_items": [
            {
                "item": "Intervalo de cambio de aceite de la caja de cambios",
                "status": "not_found",
                "source_ids": [],
                "evidence_excerpt": None,
            }
        ],
        "missing_information": [
            "No se ha encontrado el intervalo de mantenimiento de la transmisión."
        ],
    }
    consultas_busqueda = []

    monkeypatch.setattr(
        rag_pipeline,
        "settings",
        SimpleNamespace(
            rag_ambiguity_detection_enabled=True,
            rag_top_k=5,
            rag_evidence_min_score=0.30,
            rag_evidence_high_score=0.50,
            rag_evidence_sufficiency_enabled=True,
            rag_claim_verification_enabled=True,
        ),
    )
    monkeypatch.setattr(rag_pipeline, "traducir_consulta", lambda consulta: consulta)
    monkeypatch.setattr(
        rag_pipeline,
        "buscar_fragmentos",
        lambda consulta, *_args: consultas_busqueda.append(consulta) or fragmentos,
    )
    monkeypatch.setattr(
        rag_pipeline,
        "anadir_notas_de_alcance",
        lambda _pregunta, recuperados, _version: recuperados,
    )
    monkeypatch.setattr(
        rag_pipeline,
        "evaluar_suficiencia_evidencia",
        lambda *_args: suficiencia_insuficiente,
    )
    monkeypatch.setattr(
        rag_pipeline,
        "generar_respuesta",
        lambda *_args: pytest.fail("R07 debe abstenerse antes de generar la respuesta"),
    )

    resultado = rag_pipeline.armar_respuesta(
        "Aceite de la caja de cambios",
        "V2.0",
        "user",
        _historial_mantenimiento(),
    )

    assert len(consultas_busqueda) == 1
    assert "aceite de transmisión de la caja de cambios" in consultas_busqueda[0]
