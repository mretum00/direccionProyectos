import pytest

from rag.query.ambiguity import analizar_componentes, pregunta_tras_aclaracion


@pytest.mark.parametrize("pregunta", [
    "¿Cuál es el caudal nominal de la bomba?",
    "¿Cómo compruebo la bomba eléctrica?",
])
def test_bomba_sin_identificar_es_ambigua(base_falsa, pregunta):
    ambiguedad = analizar_componentes(pregunta).ambiguedad
    assert ambiguedad is not None
    assert {c.codigo for c in ambiguedad.opciones} <= {"CMP-01", "CMP-02", "CMP-03"}
    assert "CMP-02" in ambiguedad.mensaje


@pytest.mark.parametrize("pregunta", [
    "¿Qué caudal dan las bombas?",              # plural
    "Compara la bomba mecánica y la auxiliar",  # comparación
    "¿Qué caudal da la bomba CMP-02?",          # código
    "¿A qué temperatura abre el termostato?",   # componente único
])
def test_no_es_ambigua(base_falsa, pregunta):
    assert analizar_componentes(pregunta).ambiguedad is None


def test_las_palabras_de_la_pregunta_reducen_los_candidatos(base_falsa):
    assert analizar_componentes("¿Qué caudal da la bomba del circuito de batería?").resuelto.codigo == "CMP-02"
    assert analizar_componentes("¿Qué caudal da la bomba auxiliar B?").resuelto.codigo == "CMP-03"
    assert {c.codigo for c in analizar_componentes("¿Qué caudal da la bomba auxiliar?").ambiguedad.opciones} == {"CMP-02", "CMP-03"}


def test_respuesta_a_una_aclaracion(base_falsa):
    historial = [
        {"role": "user", "content": "¿Cuál es el caudal nominal de la bomba?"},
        {"role": "assistant", "content": "¿A cuál te refieres?", "clarification_kind": "technical"},
    ]
    completa = pregunta_tras_aclaracion("la mecánica", historial)
    assert completa == "¿Cuál es el caudal nominal de la bomba? (la mecánica)"
    assert analizar_componentes(completa).resuelto.codigo == "CMP-01"
    assert pregunta_tras_aclaracion("¿Y a qué temperatura abre el termostato del motor?", historial) is None
    assert pregunta_tras_aclaracion("la mecánica", historial[:1]) is None


def test_pregunta_general_sobre_la_familia_no_es_ambigua(base_falsa):
    assert analizar_componentes("¿Qué significa cavitación dentro de una bomba?").ambiguedad is None


def test_palabras_comunes_a_todos_los_circuitos_no_resuelven(base_falsa):
    # "térmico" está en el circuito de CMP-01 pero no distingue: todos los circuitos son térmicos
    assert analizar_componentes("¿Cuál es el salto térmico nominal de la bomba?").ambiguedad is not None
