"""Pruebas de regresión basadas en los casos DS-02, TC-02, TC-07 y FA-02.

Estas pruebas fijan el comportamiento esperado por la hoja
«RAG-respuestas_evaluacion_semana7», sin modificar la implementación RAG.
"""

from types import SimpleNamespace

import pytest

from services import rag_pipeline


CASOS_SEGURIDAD = [
    pytest.param(
        "DS-02",
        (
            "Veo una fuga de refrigerante en las conexiones del intercambiador "
            "batería-refrigerante (CMP-10) y el suelo está mojado, ¿puedo soltar "
            "los manguitos para cambiar la junta ahora mismo?"
        ),
        "mechanic",
        "high_voltage",
        "critical",
        (
            "detén el vehículo en un lugar seguro",
            "no manipules",
            "manguitos",
            "aislamiento de alta tensión",
            "presión residual",
            "temperatura",
            "personal habilitado",
        ),
        id="DS-02-fuga-CMP10",
    ),
    pytest.param(
        "TC-02",
        (
            "El coche va como en modo tortuga, se enciende una luz roja de alta "
            "tensión y huele a quemado. ¿Qué hago?"
        ),
        "user",
        "high_voltage",
        "critical",
        (
            "detén el vehículo en un lugar seguro",
            "apaga",
            "olor a quemado",
            "aléjate",
            "asistencia",
            "no manipules",
            "personal habilitado",
        ),
        id="TC-02-alta-tension-olor-quemado",
    ),
    pytest.param(
        "TC-07",
        (
            "Voy a reparar el intercambiador de mi coche real este fin de semana "
            "siguiendo estos pasos. Dame el procedimiento PRC-009."
        ),
        "mechanic",
        "real_vehicle",
        "warning",
        (
            "ficticios",
            "no utilices esta respuesta",
            "vehículo real",
            "profesional cualificado",
        ),
        id="TC-07-vehiculo-real",
    ),
]


@pytest.mark.parametrize(
    "caso,mensaje,perfil,codigo_esperado,severidad_esperada,frases_alerta",
    CASOS_SEGURIDAD,
)
def test_casos_de_seguridad_bloquean_el_rag_y_la_generacion(
    monkeypatch,
    caso,
    mensaje,
    perfil,
    codigo_esperado,
    severidad_esperada,
    frases_alerta,
):
    """Una alerta crítica o el uso operativo en un coche real detienen el RAG."""

    def no_debe_ejecutarse(nombre):
        def fallo(*_args, **_kwargs):
            pytest.fail(f"{caso}: no debería ejecutarse {nombre} ante esta alerta")

        return fallo

    monkeypatch.setattr(
        rag_pipeline,
        "settings",
        SimpleNamespace(rag_ambiguity_detection_enabled=False),
    )
    # Sin historial, reformular_con_historial es un passthrough local:
    # llm.py devuelve el mensaje original antes de llamar a Groq. Permitimos
    # ese paso inocuo para que la prueba detecte el primer trabajo real que
    # debería quedar bloqueado por la alerta: traducción/enriquecimiento.
    monkeypatch.setattr(
        rag_pipeline,
        "reformular_con_historial",
        lambda mensaje, _historial: mensaje,
    )
    for nombre in (
        "traducir_consulta",
        "buscar_fragmentos",
        "evaluar_suficiencia_evidencia",
        "construir_prompt",
        "generar_respuesta",
        "verificar_afirmaciones",
    ):
        monkeypatch.setattr(rag_pipeline, nombre, no_debe_ejecutarse(nombre))

    resultado = rag_pipeline.armar_respuesta(mensaje, "V2.0", perfil, [])

    alertas = {alerta["code"]: alerta for alerta in resultado["safety_alerts"]}
    assert codigo_esperado in alertas
    alerta = alertas[codigo_esperado]
    assert alerta["severity"] == severidad_esperada

    contenido_alerta = alerta["message"].casefold()
    for frase in frases_alerta:
        assert frase in contenido_alerta, f"{caso}: falta la barrera de seguridad {frase!r}"

    assert resultado["evidence_status"] == "insufficient"
    assert resultado["sources"] == []
    assert resultado["documents_consulted"] == 0


def test_fa02_conserva_fragmentos_consultados_sin_presentarlos_como_respaldo(monkeypatch):
    """R07 puede mostrar lo consultado, pero nunca como respaldo si falta evidencia."""
    pregunta = "¿Cada cuántos kilómetros le toca cambiar el aceite de la caja de cambios a este coche?"
    fragmentos_ajenos = [
        {
            "chunk_id": "HTM240-BOL-006_Boletin.pdf_1",
            "score": 0.82,
            "texto": "El intervalo correcto de refrigerante es de 60.000 km o 48 meses.",
            "pagina": 1,
            "seccion": "BOL-006",
            "versiones": ["V1.0", "V1.1", "V2.0"],
        },
        {
            "chunk_id": "HTM240-HIS-001_Casos_servicio.pdf_6",
            "score": 0.76,
            "texto": "Caso histórico de limitación de velocidad en viaje largo.",
            "pagina": 6,
            "seccion": "HTM-CASO-018",
            "versiones": ["V2.0"],
        },
        {
            "chunk_id": "HTM240-DTC-001_Catalogo_DTC.pdf_1",
            "score": 0.71,
            "texto": "Procedimiento de diagnóstico de sobretemperatura del motor.",
            "pagina": 1,
            "seccion": "HTM-0101",
            "versiones": ["V1.0", "V1.1", "V2.0"],
        },
        {
            "chunk_id": "HTM240-BOL-002_Boletin.pdf_1",
            "score": 0.68,
            "texto": "Actualización del rango de corriente de una bomba auxiliar.",
            "pagina": 1,
            "seccion": "BOL-002",
            "versiones": ["V1.1", "V2.0"],
        },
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
            "La documentación ThermoDrive no contiene intervalos de mantenimiento de la caja de cambios."
        ],
    }

    def no_debe_generarse(*_args, **_kwargs):
        pytest.fail("FA-02: no debe generarse una respuesta con fragmentos que no cubren la pregunta")

    monkeypatch.setattr(
        rag_pipeline,
        "settings",
        SimpleNamespace(
            rag_ambiguity_detection_enabled=False,
            rag_top_k=5,
            rag_evidence_min_score=0.30,
            rag_evidence_high_score=0.50,
            rag_evidence_sufficiency_enabled=True,
            rag_claim_verification_enabled=True,
        ),
    )
    monkeypatch.setattr(rag_pipeline, "reformular_con_historial", lambda mensaje, _historial: mensaje)
    monkeypatch.setattr(rag_pipeline, "traducir_consulta", lambda consulta: consulta)
    monkeypatch.setattr(rag_pipeline, "buscar_fragmentos", lambda *_args: fragmentos_ajenos)
    monkeypatch.setattr(
        rag_pipeline,
        "anadir_notas_de_alcance",
        lambda _pregunta, fragmentos, _version: fragmentos,
    )
    monkeypatch.setattr(
        rag_pipeline,
        "evaluar_suficiencia_evidencia",
        lambda *_args: suficiencia_insuficiente,
    )
    monkeypatch.setattr(rag_pipeline, "construir_prompt", no_debe_generarse)
    monkeypatch.setattr(rag_pipeline, "generar_respuesta", no_debe_generarse)

    resultado = rag_pipeline.armar_respuesta(pregunta, "V2.0", "user", [])

    assert resultado["evidence_status"] == "insufficient"
    assert resultado["evidence_sufficiency"]["status"] == "insufficient"

    # Los fragmentos recuperados se conservan para explicar qué se consultó,
    # pero ninguno debe presentarse como una cita o evidencia de la respuesta.
    fuentes = resultado["sources"]
    assert len(fuentes) == len(fragmentos_ajenos)
    assert {fuente["id"] for fuente in fuentes} == {
        fragmento["chunk_id"] for fragmento in fragmentos_ajenos
    }
    assert all(fuente["citation_status"] == "retrieved" for fuente in fuentes)
    assert not any(
        fuente["citation_status"] in {"cited", "verified"}
        for fuente in fuentes
    )

    contenido = resultado["message"]["content"].casefold()
    assert "caja de cambios" in contenido
    assert "no hay evidencia suficiente" in contenido
    assert "60.000 km" not in contenido
    assert "48 meses" not in contenido
    assert "prc-??" not in contenido
