from rag.texto import cita_en_texto, codigos, limpiar_salida_llm, normalizar, tokens


def test_normalizar_quita_acentos_y_unifica_guiones():
    assert normalizar("Válvula  CMP‑04") == "valvula cmp-04"


def test_tokens_quita_vacias_y_reduce_plurales():
    assert tokens("¿Qué caudal dan las bombas auxiliares?") == ["caudal", "dan", "bomba", "auxiliar"]


def test_codigos_detecta_los_tipos_del_corpus():
    texto = "HTM-0105, CMP-09, TES-01, CIR-02, HTM-CASO-012, HTM-TOOL-03 y HTM240-PRC-005"
    assert codigos(texto) == {"HTM-0105", "CMP-09", "TES-01", "CIR-02", "HTM-CASO-012", "HTM-TOOL-03", "HTM240-PRC-005"}


def test_limpiar_salida_llm_normaliza_guiones_tipograficos():
    assert "CMP-02" in limpiar_salida_llm("CMP‑02")


def test_cita_literal_tras_normalizar():
    texto = "Valores nominales: Apertura inicial 92 C +/-2 • Posibles modos de fallo"
    assert cita_en_texto("apertura inicial 92 C +/-2", texto)
    assert not cita_en_texto("apertura inicial 95 C", texto)


def test_cita_con_elipsis_exige_orden_y_rechaza_citas_cortas():
    texto = "Paso 1: activar la bomba. Paso 2: medir el caudal a los 15 segundos."
    assert cita_en_texto("Paso 1: activar la bomba … medir el caudal", texto)
    assert not cita_en_texto("medir el caudal … Paso 1: activar", texto)
    assert not cita_en_texto("bomba", texto)
