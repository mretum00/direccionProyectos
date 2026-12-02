"""Pruebas de seguridad y relevancia del enriquecimiento desde el glosario."""

from types import SimpleNamespace

import numpy as np

from services import llm


VECTOR_CONSULTA = np.array([1.0, 0.0], dtype=np.float32)


def _entrada(
    identificador: str,
    seccion: str,
    texto: str,
    score: float = 0.6,
) -> dict:
    return {
        "chunk_id": identificador,
        "texto": texto,
        "categoria": "Dictionary",
        "seccion": seccion,
        "vector": np.array([score, 0.0], dtype=np.float32),
    }


def _seleccionar(consulta: str, entradas: list[dict], maximo: int = 10) -> list[dict]:
    return llm._seleccionar_candidatos_glosario(
        consulta,
        entradas,
        VECTOR_CONSULTA,
        umbral=0.30,
        maximo=maximo,
    )


def test_bol002_no_asocia_bomba_auxiliar_cmp02_con_bomba_mecanica_cmp01():
    consulta = (
        "En una prueba de la bomba auxiliar A CMP-02 a 12 voltios, "
        "¿qué consumo de corriente se considera correcto para un vehículo V2.0?"
    )
    entradas = [
        _entrada(
            "DIC0",
            "Se calienta",
            "El motor o la batería superan su temperatura normal. Ver HTM-0101, HTM-0201.",
            0.60,
        ),
        _entrada(
            "DIC18",
            "Tarda mucho en calentar",
            "Tiempo de calentamiento superior al esperado.",
            0.58,
        ),
        _entrada(
            "DIC24",
            "Bomba de agua",
            "Expresión coloquial para la bomba mecánica de refrigerante CMP-01.",
            0.56,
        ),
    ]

    assert _seleccionar(consulta, entradas) == []


def test_prc001_selecciona_nivel_refrigerante_y_vaso_expansion_no_sobrecalentamiento():
    consulta = (
        "Quiero revisar el refrigerante antes de usar el vehículo. "
        "¿Cómo puedo comprobar el nivel sin abrir el vaso de expansión "
        "cuando el motor aún está caliente?"
    )
    entradas = [
        _entrada(
            "DIC0",
            "Se calienta",
            "El motor o la batería superan su temperatura normal. Ver HTM-0101, HTM-0201.",
            0.61,
        ),
        _entrada(
            "DIC18",
            "Tarda mucho en calentar",
            "Tiempo de calentamiento del habitáculo o motor superior al esperado.",
            0.59,
        ),
        _entrada(
            "DIC49",
            "Calor residual",
            "Calor generado por el motor que puede reaprovecharse.",
            0.57,
        ),
        _entrada(
            "DIC52",
            "Nivel de refrigerante",
            "Cantidad de fluido presente en el vaso de expansión.",
            0.55,
        ),
        _entrada(
            "DIC27",
            "Vaso de expansión",
            "Componente CMP-07; depósito que compensa la dilatación del refrigerante.",
            0.54,
        ),
        _entrada(
            "DIC22",
            "El líquido refrigerante",
            "Fluido que circula por los tres circuitos térmicos.",
            0.53,
        ),
    ]

    resultado = _seleccionar(consulta, entradas, maximo=3)

    assert {item["chunk_id"] for item in resultado} == {"DIC52", "DIC27", "DIC22"}
    assert "DIC0" not in {item["chunk_id"] for item in resultado}
    assert "DIC18" not in {item["chunk_id"] for item in resultado}
    assert "DIC49" not in {item["chunk_id"] for item in resultado}


def test_prc003_identifica_filtro_cmp24_sin_confundirlo_con_sensor_o_bomba():
    consulta = (
        "La bomba auxiliar A funciona, pero el caudal del circuito de batería "
        "es bajo. ¿Qué comprobación permite detectar si el filtro está obstruido?"
    )
    entradas = [
        _entrada(
            "DIC63",
            "Filtro del circuito",
            "Elemento CMP-24 que retiene partículas en el circuito de batería.",
            0.67,
        ),
        _entrada(
            "DIC61",
            "Sensor de caudal",
            "Sensor que mide la cantidad de refrigerante que circula por un circuito.",
            0.64,
        ),
        _entrada(
            "DIC51",
            "Caudal",
            "Cantidad de refrigerante que circula por unidad de tiempo.",
            0.63,
        ),
        _entrada(
            "DIC24",
            "Bomba de agua",
            "Bomba mecánica de refrigerante CMP-01.",
            0.62,
        ),
        _entrada(
            "DIC89",
            "Prueba funcional",
            "Comprobación activa de un componente mediante órdenes de prueba.",
            0.61,
        ),
    ]

    resultado = _seleccionar(consulta, entradas)

    assert [item["chunk_id"] for item in resultado] == ["DIC63"]


def test_prc004_no_infiere_cmp24_a_partir_de_componente_no_identificado():
    consulta = (
        "Tras sustituir un componente del circuito de batería CIR-02, "
        "¿qué prueba funcional confirma que el circuito vuelve a estar conforme "
        "y qué valores deben registrarse?"
    )
    entradas = [
        _entrada(
            "DIC89",
            "Prueba funcional",
            "Comprobación activa de un componente mediante órdenes de prueba.",
            0.62,
        ),
        _entrada(
            "DIC63",
            "Filtro del circuito",
            "Elemento CMP-24 que retiene partículas en el circuito de batería.",
            0.64,
        ),
        _entrada(
            "DIC6",
            "Se ha quedado sin batería",
            "Confusión entre agotamiento de carga y avería térmica.",
            0.63,
        ),
        _entrada(
            "DIC77",
            "Módulo de batería",
            "Subconjunto de celdas dentro del pack de batería.",
            0.59,
        ),
    ]

    resultado = _seleccionar(consulta, entradas)

    assert [item["chunk_id"] for item in resultado] == ["DIC89"]
    assert "DIC63" not in {item["chunk_id"] for item in resultado}


def test_prc005_usa_alias_de_cmp09_sin_inventar_estado_pegado_o_a_tope():
    consulta = (
        "El electroventilador CMP-09 no parece responder a las órdenes "
        "de la unidad de control. ¿Cómo se comprueba su funcionamiento?"
    )
    entradas = [
        _entrada(
            "DIC17",
            "Se queda pegado el ventilador",
            "El electroventilador no responde a las órdenes de parada; ver HTM-0404.",
            0.74,
        ),
        _entrada(
            "DIC25",
            "Ventilador del radiador",
            "Expresión coloquial para el electroventilador CMP-09.",
            0.72,
        ),
        _entrada(
            "DIC3",
            "Ventilador a tope",
            "El electroventilador CMP-09 funciona al 100% de su velocidad.",
            0.68,
        ),
    ]

    resultado = _seleccionar(consulta, entradas)

    assert [item["chunk_id"] for item in resultado] == ["DIC25"]


def test_codigo_cmp_explicito_permite_recuperar_su_entrada_de_glosario():
    consulta = "¿Qué mide exactamente el CMP-18?"
    entradas = [
        _entrada(
            "DIC61",
            "Sensor de caudal",
            "Sensor que mide el caudal del circuito (p. ej. CMP-18).",
            0.62,
        ),
        _entrada(
            "DIC63",
            "Filtro del circuito",
            "Elemento CMP-24 que retiene partículas.",
            0.80,
        ),
    ]

    resultado = _seleccionar(consulta, entradas)

    assert [item["chunk_id"] for item in resultado] == ["DIC61"]


def test_no_asigna_un_radiador_generico_a_una_variante_pequena_o_grande():
    consulta = "¿Qué radiador está dando problemas?"
    entradas = [
        _entrada(
            "DIC28",
            "Radiador pequeño",
            "Radiador auxiliar de baja temperatura CMP-06.",
            0.70,
        ),
        _entrada(
            "DIC29",
            "Radiador grande",
            "Radiador principal CMP-05.",
            0.68,
        ),
    ]

    assert _seleccionar(consulta, entradas) == []


def test_cmp_explicito_permite_su_variante_aunque_el_score_sea_bajo():
    consulta = "¿Qué radiador corresponde al CMP-06?"
    entradas = [
        _entrada(
            "DIC28",
            "Radiador pequeño",
            "Radiador auxiliar de baja temperatura CMP-06.",
            0.10,
        ),
        _entrada(
            "DIC29",
            "Radiador grande",
            "Radiador principal CMP-05.",
            0.90,
        ),
    ]

    resultado = _seleccionar(consulta, entradas)

    assert [item["chunk_id"] for item in resultado] == ["DIC28"]



def test_consulta_generica_por_sensor_no_infiere_sensor_de_temperatura():
    consulta = "¿Qué sensor está fallando?"
    entradas = [
        _entrada(
            "DIC32",
            "Sensor de temperatura",
            "Sensores térmicos CMP-14, CMP-15, CMP-16 y CMP-20.",
            0.90,
        ),
    ]

    assert _seleccionar(consulta, entradas) == []


def test_ignora_scores_no_finitos_en_candidatos():
    consulta = "¿Qué significa el nivel de refrigerante?"
    entradas = [
        _entrada("DIC52", "Nivel de refrigerante", "Cantidad en vaso de expansión.", float("nan")),
    ]

    assert _seleccionar(consulta, entradas) == []

def test_ids_de_groq_se_limita_a_los_candidatos_permitidos():
    salida = '{"ids_aplicables": ["DIC63", "CMP-999", "DIC63", 12]}'

    assert llm._extraer_ids_glosario(salida, {"DIC63", "DIC27"}) == ["DIC63"]
    assert llm._extraer_ids_glosario('{"ids_aplicables": "DIC63"}', {"DIC63"}) == []
    assert llm._extraer_ids_glosario("no es JSON", {"DIC63"}) == []


def test_traducir_consulta_anade_solo_codigo_validado_y_no_duplica_pregunta(monkeypatch):
    consulta = (
        "La bomba auxiliar A funciona, pero el caudal del circuito de batería "
        "es bajo. ¿Qué comprobación permite detectar si el filtro está obstruido?"
    )
    entradas = [
        _entrada(
            "DIC63",
            "Filtro del circuito",
            "Elemento CMP-24 que retiene partículas en el circuito de batería.",
            0.67,
        ),
        _entrada(
            "DIC24",
            "Bomba de agua",
            "Bomba mecánica de refrigerante CMP-01.",
            0.65,
        ),
    ]
    llamada = {}
    monkeypatch.setattr(llm, "cargar_fragmentos", lambda: entradas)
    monkeypatch.setattr(llm, "embedding_normalizado", lambda _texto: VECTOR_CONSULTA)
    monkeypatch.setattr(
        llm,
        "settings",
        SimpleNamespace(rag_dictionary_min_score=0.30, rag_dictionary_top_k=3),
    )

    def responder(prompt, **kwargs):
        llamada["prompt"] = prompt
        llamada["kwargs"] = kwargs
        return '{"ids_aplicables": ["DIC63", "DIC24"]}'

    monkeypatch.setattr(llm, "_llamar_groq", responder)

    resultado = llm.traducir_consulta(consulta)

    assert resultado == f"{consulta} (Términos técnicos: CMP-24)"
    assert resultado.count(consulta) == 1
    assert "DIC63" in llamada["prompt"]
    assert "DIC24" not in llamada["prompt"]
    assert llamada["kwargs"]["json"] is True
    assert llamada["kwargs"]["verificacion"] is True


def test_traducir_consulta_no_llama_a_groq_si_no_hay_terminos_anclados(monkeypatch):
    consulta = "¿Qué consumo tiene la bomba auxiliar A CMP-02?"
    entradas = [
        _entrada(
            "DIC24",
            "Bomba de agua",
            "Bomba mecánica de refrigerante CMP-01.",
            0.90,
        ),
        _entrada(
            "DIC0",
            "Se calienta",
            "El motor o batería superan su temperatura normal.",
            0.89,
        ),
    ]
    monkeypatch.setattr(llm, "cargar_fragmentos", lambda: entradas)
    monkeypatch.setattr(llm, "embedding_normalizado", lambda _texto: VECTOR_CONSULTA)
    monkeypatch.setattr(
        llm,
        "settings",
        SimpleNamespace(rag_dictionary_min_score=0.30, rag_dictionary_top_k=3),
    )
    monkeypatch.setattr(
        llm,
        "_llamar_groq",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(AssertionError("No debe llamar a Groq")),
    )

    assert llm.traducir_consulta(consulta) == consulta


def test_traducir_consulta_ignora_ids_inventados_por_groq(monkeypatch):
    consulta = "El filtro del circuito está obstruido."
    entradas = [
        _entrada(
            "DIC63",
            "Filtro del circuito",
            "Elemento CMP-24 que retiene partículas en el circuito de batería.",
            0.67,
        ),
    ]
    monkeypatch.setattr(llm, "cargar_fragmentos", lambda: entradas)
    monkeypatch.setattr(llm, "embedding_normalizado", lambda _texto: VECTOR_CONSULTA)
    monkeypatch.setattr(
        llm,
        "settings",
        SimpleNamespace(rag_dictionary_min_score=0.30, rag_dictionary_top_k=3),
    )
    monkeypatch.setattr(
        llm,
        "_llamar_groq",
        lambda *_args, **_kwargs: '{"ids_aplicables": ["CMP-24", "CMP-999"]}',
    )

    assert llm.traducir_consulta(consulta) == consulta
