"""Reglas del nivel de riesgo (rag/riesgo.py): una prueba por regla, sin BD ni LLM."""

import pytest

from rag import riesgo
from rag.retrieval.context import BloqueContexto
from rag.retrieval.store import Bloque, Documento
from rag.riesgo import evaluar_riesgo
from rag.safety import evaluar_alertas_seguridad


def _doc(code: str, doc_type: str) -> Documento:
    return Documento(f"{code}.pdf", code, code, doc_type, "manual", ("V2.0",), {}, False, 1)


ENTRADAS = {
    "DTC": [
        ("HTM240-DTC-001", Bloque("d1", "DTC.pdf", "HTM-0101", 1,
                                               "HTM-0101 — Sobretemperatura • Severidad: Alta • Condición: Temp > 118 C")),
        ("HTM240-DTC-001", Bloque("d2", "DTC.pdf", "HTM-0102", 1,
                                               "HTM-0102 — Sensor fuera de rango • Severidad: Media • Condición: ...")),
        ("HTM240-DTC-001", Bloque("d3", "DTC.pdf", "HTM-0503", 1,
                                               "HTM-0503 — Estimación de vida • Severidad: Baja • Condición: ...")),
        ("HTM240-DTC-001", Bloque("d4", "DTC.pdf", "HTM-0207", 1,
                                               "HTM-0207 — Aislamiento degradado • Severidad: Muy alta • Condición: ...")),
    ],
    "PRC": [
        ("HTM240-PRC-001", Bloque("p1", "PRC-001.pdf", "Documento completo", 1,
                                               "Perfil autorizado Técnico de mantenimiento nivel 1. Riesgos Riesgo térmico.")),
        ("HTM240-PRC-002", Bloque("p2", "PRC-002.pdf", "Documento completo", 1,
                                               "Perfil autorizado Técnico de mantenimiento nivel 2. Riesgos Presión residual.")),
        ("HTM240-PRC-003", Bloque("p3", "PRC-003.pdf", "Documento completo", 1,
                                               "Perfil autorizado Técnico de mantenimiento nivel 2, con formación en alta "
                                               "tensión básica. Riesgos Riesgo eléctrico moderado.")),
    ],
    "BOL": [
        ("HTM240-BOL-003", Bloque("b3", "BOL-003.pdf", "Documento completo", 1, "Versiones | Prioridad: Alta Contenido")),
        ("HTM240-BOL-005", Bloque("b5", "BOL-005.pdf", "Documento completo", 1, "Versiones | Prioridad: Baja Contenido")),
    ],
    "CAT": [
        ("HTM240-CAT-001", Bloque("c7", "CAT.pdf", "CMP-07", 1, "CMP-07 — Vaso de expansión • Circuito motor")),
        ("HTM240-CAT-001", Bloque("c12", "CAT.pdf", "CMP-12", 1,
                                               "CMP-12 — Calentador PTC • Circuito de la batería de alta tensión")),
    ],
}


@pytest.fixture(autouse=True)
def documentacion(monkeypatch):
    monkeypatch.setattr(riesgo.store, "entradas_de_tipo", lambda tipo: ENTRADAS.get(tipo, []))


def nivel(pregunta: str, perfil: str = "mechanic", citados=()) -> str:
    return evaluar_riesgo([pregunta], perfil, evaluar_alertas_seguridad(pregunta), citados).nombre


def _bloque_citado(entrada: tuple[str, Bloque], doc_type: str) -> BloqueContexto:
    codigo, bloque = entrada
    return BloqueContexto("F1", bloque.parent_id, _doc(codigo, doc_type), bloque.section, 1, bloque.text, 0.8, None)


# --- Bajo ----------------------------------------------------------------------------------

@pytest.mark.parametrize("pregunta", [
    "¿Qué es el componente CMP-07?",
    "¿Cada cuánto se revisa el filtro del circuito?",
    "¿Qué modos de funcionamiento tiene la TCU?",
])
def test_preguntas_informativas_son_bajo(pregunta):
    assert nivel(pregunta) == "bajo"


def test_sin_senales_explica_que_es_informativa():
    assert evaluar_riesgo(["¿Qué es CMP-07?"], "mechanic").como_dict() == {
        "level": "low", "reasons": ["Consulta informativa: no se han detectado señales de riesgo."],
    }


# --- Avisos de seguridad -------------------------------------------------------------------

def test_aviso_critico_es_alto():
    assert nivel("Sale humo del capó") == "alto"


def test_vehiculo_real_es_medio():
    assert nivel("¿Esto vale para mi coche?") == "medio"


# --- Códigos que nombra la pregunta ----------------------------------------------------------

@pytest.mark.parametrize("codigo, esperado", [
    ("HTM-0207", "alto"),   # Muy alta
    ("HTM-0102", "medio"),  # Media
    ("HTM-0503", "bajo"),   # Baja
])
def test_dtc_segun_su_severidad(codigo, esperado):
    assert nivel(f"¿Qué significa el código {codigo}?") == esperado


def test_dtc_deja_el_motivo_con_la_severidad():
    motivos = evaluar_riesgo(["¿Qué es HTM-0102?"], "mechanic").como_dict()["reasons"]
    assert motivos == ["Nombra el código HTM-0102: severidad Media en el catálogo DTC."]


@pytest.mark.parametrize("pregunta, esperado", [
    ("¿Qué EPI necesita el HTM240-PRC-001?", "bajo"),             # nivel 1
    ("¿Qué EPI necesita el HTM240-PRC-002?", "medio"),            # nivel 2
    ("¿Qué documento sustituye al HTM240-PRC-003?", "medio"),     # alta tensión, solo pregunta por él
    ("¿Cuáles son los pasos del HTM240-PRC-003?", "alto"),        # alta tensión y quiere hacerlo
])
def test_procedimiento_segun_su_perfil(pregunta, esperado):
    assert nivel(pregunta) == esperado


def test_boletin_de_prioridad_alta_es_medio():
    assert nivel("¿Qué cambia el HTM240-BOL-003?") == "medio"
    assert nivel("¿Qué cambia el HTM240-BOL-005?") == "bajo"


# --- Intervenciones -----------------------------------------------------------------------

def test_intervencion_es_medio():
    assert nivel("¿Cómo se purga el circuito CIR-01?") == "medio"


@pytest.mark.parametrize("pregunta", [
    "¿Cómo desmonto el calentador CMP-12?",       # componente de alta tensión según el catálogo
    "¿Cómo compruebo el circuito CIR-02?",        # circuito de alta tensión
])
def test_intervencion_en_alta_tension_es_alto(pregunta):
    assert nivel(pregunta) == "alto"


def test_conductor_que_pide_una_intervencion_deja_su_motivo():
    motivos = evaluar_riesgo(["¿Cómo purgo el circuito?"], "user").como_dict()["reasons"]
    assert "Un conductor pregunta por una intervención reservada al taller." in motivos


# --- Documentos citados (como mucho medio) ---------------------------------------------------

def test_dtc_grave_citado_sin_nombrarlo_solo_sube_a_medio():
    citado = _bloque_citado(ENTRADAS["DTC"][3], "DTC")  # HTM-0207, Muy alta
    assert nivel("¿Qué puede fallar en el aislamiento?", citados=[citado]) == "medio"


def test_procedimiento_citado_a_un_conductor_es_medio():
    citado = _bloque_citado(ENTRADAS["PRC"][0], "PRC")  # nivel 1
    assert nivel("¿Cómo veo el nivel de refrigerante?", "mechanic", [citado]) == "bajo"
    assert nivel("¿Cómo veo el nivel de refrigerante?", "user", [citado]) == "medio"


@pytest.mark.parametrize("pregunta", [
    "¿Cómo se comprueba la válvula CMP-04?",
    "¿Cómo verifico el sensor de temperatura?",
    "¿Qué prueba confirma que el circuito está bien?",
    "¿Cómo se sustituye el termostato CMP-08?",
])
def test_preguntar_como_hacer_una_comprobacion_o_intervencion_es_medio(pregunta):
    assert nivel(pregunta) == "medio"


@pytest.mark.parametrize("pregunta", [
    "¿Cuál es el intervalo para sustituir el refrigerante?",   # pregunta un dato, no cómo hacerlo
    "¿A qué temperatura empieza a abrir el termostato?",      # describe el componente
    "¿Qué componente se sustituyó en el caso de servicio?",   # pasado, no una petición
])
def test_acciones_que_no_son_una_peticion_de_intervenir(pregunta):
    assert nivel(pregunta) == "bajo"


def test_intervenir_con_el_sistema_caliente_es_alto():
    assert nivel("¿Puedo abrir el tapón del vaso con el motor caliente?") == "alto"
    # Negada, la acción no cuenta: queda en una comprobación de taller.
    assert nivel("¿Cómo compruebo el nivel sin abrir el vaso con el motor caliente?") == "medio"


def test_circuito_de_la_bateria_cuenta_como_alta_tension():
    assert nivel("¿Cómo purgo el aire del circuito de la batería?") == "alto"


# --- Testigos y síntomas ------------------------------------------------------------------

@pytest.mark.parametrize("pregunta", [
    "Se ha encendido un testigo rojo, ¿debo detenerme?",
    "¿Qué hago si el testigo TES-02 se pone rojo mientras circulo?",
    "Se han encendido tres o más testigos a la vez",
    "El ventilador no se enciende aunque el motor está muy caliente",
])
def test_testigos_rojos_varios_testigos_o_sobrecalentamiento_son_alto(pregunta):
    assert nivel(pregunta) == "alto"


# --- Situación en curso -------------------------------------------------------------------

def test_situacion_en_curso_sube_un_nivel():
    assert nivel("¿Qué significa HTM-0102?") == "medio"
    # Medio por la severidad del código + situación en curso -> alto.
    assert nivel("Me sale el HTM-0102 conduciendo, ¿qué hago?") == "alto"
    assert nivel("Se me ha encendido el testigo TES-04") == "medio"
    assert nivel("Noto olor a refrigerante dentro del coche") == "medio"


def test_en_curso_no_sube_a_alto_si_el_medio_es_solo_por_pedir_un_procedimiento():
    assert nivel("Hay una pérdida de refrigerante. ¿Cómo se localiza el origen?") == "medio"


def test_el_nivel_no_pasa_de_alto():
    assert evaluar_riesgo(["Me sale humo ahora mismo"], "user", evaluar_alertas_seguridad("humo")).nivel == riesgo.ALTO


def test_reformulaciones_cuentan_para_el_riesgo():
    # Tras el análisis, "¿y cómo lo desmonto?" pasa a nombrar el componente.
    assert evaluar_riesgo(["¿Y cómo lo desmonto?", "¿Cómo se desmonta el CMP-12?"], "mechanic").nombre == "alto"
