from rag.generation.llm_client import LLMServiceError, Uso
from rag.query import analyzer


def _simular(monkeypatch, salida):
    def falso(_mensajes, **_kwargs):
        if isinstance(salida, Exception):
            raise salida
        return salida, Uso(50, 10)
    monkeypatch.setattr(analyzer, "completar_json", falso)


def test_descarta_codigos_inventados(monkeypatch, base_falsa):
    _simular(monkeypatch, {"pregunta_autonoma": "x", "terminos_busqueda": ["electroventilador", "CMP-09", "CMP-77"]})
    analisis = analyzer.analizar_consulta("el ventilador va a tope", "V2.0", [])
    assert analisis.terminos == ["electroventilador", "CMP-09"]   # CMP-09 viene del glosario
    assert analisis.pregunta == "el ventilador va a tope"          # sin historial no se reescribe


def test_reformula_con_historial(monkeypatch, base_falsa):
    _simular(monkeypatch, {"pregunta_autonoma": "¿Cómo se comprueba el termostato CMP-08?", "terminos_busqueda": []})
    historial = [{"role": "user", "content": "¿Qué es el CMP-08?"}, {"role": "assistant", "content": "Un termostato."}]
    analisis = analyzer.analizar_consulta("¿y cómo lo compruebo?", "V2.0", historial)
    assert analisis.pregunta == "¿Cómo se comprueba el termostato CMP-08?"
    assert analisis.consulta_busqueda == analisis.pregunta


def test_si_falla_busca_con_la_pregunta_original(monkeypatch, base_falsa):
    _simular(monkeypatch, LLMServiceError("rate_limit", "x"))
    analisis = analyzer.analizar_consulta("¿y cómo lo compruebo?", "V2.0", [{"role": "user", "content": "hola"}])
    assert analisis.pregunta == "¿y cómo lo compruebo?" and analisis.error == "rate_limit" and not analisis.ejecutado
