from dataclasses import replace
from types import SimpleNamespace

import pytest

from rag.generation import llm_client
from rag.generation.llm_client import (
    LLMServiceError,
    clasificar_error,
    completar_json,
    segundos_de_espera,
    transcribir_audio,
)


class RateLimitError(Exception):
    status_code = 429


class AuthenticationError(Exception):
    status_code = 401


def test_clasifica_errores_del_proveedor():
    assert clasificar_error(RateLimitError("x")).code == "rate_limit"
    assert clasificar_error(RateLimitError("x")).http_status == 429
    assert clasificar_error(AuthenticationError("x")).code == "provider_authentication"
    assert clasificar_error(ValueError("x")).code == "provider_error"


@pytest.mark.parametrize("mensaje, esperado", [
    ("Please try again in 1.5s.", 1.5),
    ("Please try again in 850ms.", 0.85),
    ("Please try again in 2m3.5s.", 123.5),
    ("sin indicación", None),
])
def test_espera_sugerida_por_un_429(mensaje, esperado):
    assert segundos_de_espera(Exception(mensaje)) == esperado


class ClienteFalso:
    def __init__(self, fallos: list[Exception], contenido: str = '{"ok": true}'):
        self.fallos = fallos
        self.llamadas = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._crear))
        self.contenido = contenido

    def _crear(self, **_kwargs):
        self.llamadas += 1
        if self.fallos:
            raise self.fallos.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self.contenido))],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
        )


def test_reintenta_un_429_con_espera_corta(monkeypatch):
    cliente = ClienteFalso([RateLimitError("Please try again in 10ms.")])
    monkeypatch.setattr(llm_client, "_obtener_cliente", lambda: cliente)
    datos, uso = completar_json([{"role": "user", "content": "hola"}])
    assert datos == {"ok": True} and cliente.llamadas == 2 and uso.total == 120


def test_no_reintenta_si_la_espera_es_larga(monkeypatch):
    cliente = ClienteFalso([RateLimitError("Please try again in 7m12s.")])
    monkeypatch.setattr(llm_client, "_obtener_cliente", lambda: cliente)
    with pytest.raises(LLMServiceError) as error:
        completar_json([{"role": "user", "content": "hola"}])
    assert error.value.code == "rate_limit" and cliente.llamadas == 1


def test_salida_no_json_es_un_error_controlado(monkeypatch):
    monkeypatch.setattr(llm_client, "_obtener_cliente", lambda: ClienteFalso([], contenido="no es json"))
    with pytest.raises(LLMServiceError) as error:
        completar_json([{"role": "user", "content": "hola"}])
    assert error.value.code == "invalid_output"


def test_sin_clave_de_api(monkeypatch):
    monkeypatch.setattr(llm_client, "_cliente", None)
    monkeypatch.setattr(llm_client, "settings", replace(llm_client.settings, groq_api_key=None))
    with pytest.raises(LLMServiceError) as error:
        llm_client._obtener_cliente()
    assert error.value.code == "missing_api_key"


# --- Dictado por voz -----------------------------------------------------------------------------

class BadRequestError(Exception):
    status_code = 400


class TranscriptorFalso:
    """Cliente de Groq con solo `audio.transcriptions.create`; guarda los argumentos de la llamada."""

    def __init__(self, texto: str = "  El testigo TES‑01 parpadea  ", fallo: Exception | None = None):
        self.texto = texto
        self.fallo = fallo
        self.argumentos: dict = {}
        self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=self._crear))

    def _crear(self, **kwargs):
        self.argumentos = kwargs
        if self.fallo:
            raise self.fallo
        return SimpleNamespace(text=self.texto)


def test_transcribe_en_espanol_con_el_modelo_configurado(monkeypatch):
    cliente = TranscriptorFalso()
    monkeypatch.setattr(llm_client, "_obtener_cliente", lambda: cliente)
    texto = transcribir_audio(b"audio", "pregunta.webm", pista="TES-01")
    # Se limpian espacios y el guion tipográfico del modelo.
    assert texto == "El testigo TES-01 parpadea"
    assert cliente.argumentos["file"] == ("pregunta.webm", b"audio")
    assert cliente.argumentos["language"] == "es"
    assert cliente.argumentos["model"] == llm_client.settings.stt_model
    assert cliente.argumentos["prompt"] == "TES-01"


def test_audio_ilegible_es_un_error_controlado(monkeypatch):
    monkeypatch.setattr(llm_client, "_obtener_cliente", lambda: TranscriptorFalso(fallo=BadRequestError("bad audio")))
    with pytest.raises(LLMServiceError) as error:
        transcribir_audio(b"audio", "pregunta.webm")
    assert error.value.code == "invalid_audio" and error.value.http_status == 422


def test_limite_de_groq_al_transcribir(monkeypatch):
    monkeypatch.setattr(llm_client, "_obtener_cliente", lambda: TranscriptorFalso(fallo=RateLimitError("x")))
    with pytest.raises(LLMServiceError) as error:
        transcribir_audio(b"audio", "pregunta.webm")
    assert error.value.code == "rate_limit"
