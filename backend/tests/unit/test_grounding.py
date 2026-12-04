from rag.generation.grounding import suficiencia_evidencia, validar_salida, verificacion_afirmaciones
from rag.retrieval.context import construir_contexto
from rag.retrieval.search import buscar


def _contexto():
    return construir_contexto(buscar("¿A qué temperatura abre el termostato CMP-08?", "V2.0", 3), "V2.0", 9000)


def test_valida_citas_contra_el_fragmento(base_falsa):
    contexto = _contexto()
    datos = {
        "estado": "respondida",
        "respuesta": "Empieza a abrir a 92 °C [F1].",
        "citas": [
            {"afirmacion": "Apertura a 92 °C", "ref": "F1", "cita": "Apertura inicial 92 C +/-2"},
            {"afirmacion": "Inventado", "ref": "F1", "cita": "abre completamente a 105 grados centígrados"},
        ],
        "datos_no_encontrados": [],
    }
    respuesta = validar_salida(datos, contexto)
    assert [c.valida for c in respuesta.citas] == [True, False]
    assert respuesta.respondida and not respuesta.restringida
    assert respuesta.marcadas == {"F1"}
    verificacion = verificacion_afirmaciones(respuesta, contexto)
    assert verificacion["status"] == "needs_review" and verificacion["claims_supported"] == 1
    assert verificacion["claims"][0]["source_ids"] == [contexto[0].id]


def test_corrige_la_referencia_si_la_cita_esta_en_otro_fragmento(base_falsa):
    contexto = _contexto()
    datos = {"estado": "respondida", "respuesta": "x", "citas": [
        {"afirmacion": "a", "ref": "F3", "cita": "Apertura inicial 92 C +/-2"}]}
    respuesta = validar_salida(datos, contexto)
    assert respuesta.citas[0].valida and respuesta.citas[0].ref == "F1"


def test_sin_citas_validas_no_se_responde(base_falsa):
    contexto = _contexto()
    datos = {"estado": "respondida", "respuesta": "El par es 25 Nm.",
             "citas": [{"afirmacion": "25 Nm", "ref": "F1", "cita": "par de apriete de 25 Nm en los tornillos"}],
             "datos_no_encontrados": ["par de apriete"]}
    respuesta = validar_salida(datos, contexto)
    assert not respuesta.respondida
    assert suficiencia_evidencia(respuesta, contexto)["status"] == "insufficient"


def test_restringe_la_respuesta_si_falla_la_mayoria_de_citas(base_falsa):
    contexto = _contexto()
    datos = {"estado": "respondida", "respuesta": "Texto largo", "citas": [
        {"afirmacion": "bien", "ref": "F1", "cita": "Apertura inicial 92 C +/-2"},
        {"afirmacion": "mal 1", "ref": "F1", "cita": "un dato que no aparece en ningún sitio"},
        {"afirmacion": "mal 2", "ref": "F2", "cita": "otro dato que tampoco aparece"},
    ]}
    respuesta = validar_salida(datos, contexto)
    assert respuesta.restringida
    assert "Apertura inicial 92 C" in respuesta.texto and "mal 1" not in respuesta.texto


def test_cobertura_parcial_con_datos_no_encontrados(base_falsa):
    contexto = _contexto()
    datos = {"estado": "parcial", "respuesta": "Abre a 92 °C; el par no consta.",
             "citas": [{"afirmacion": "92 °C", "ref": "F1", "cita": "Apertura inicial 92 C +/-2"}],
             "datos_no_encontrados": ["par de apriete del termostato"]}
    suficiencia = suficiencia_evidencia(validar_salida(datos, contexto), contexto)
    assert suficiencia["status"] == "partial"
    assert suficiencia["missing_information"] == ["par de apriete del termostato"]
