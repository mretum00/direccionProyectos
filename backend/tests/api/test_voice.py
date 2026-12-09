"""Dictado por voz: POST /api/voice/transcribe (el cliente de Groq se sustituye por uno falso)."""

from types import SimpleNamespace

import groq
import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routers import auth as auth_router
from api.routers import voice
from db import models

PRAGMAS = {"foreign_keys": 1, "journal_mode": "wal"}
AUDIO = b"\x1aE\xdf\xa3 audio de prueba"


@pytest.fixture
def client(tmp_path):
    original = models.app_db.database
    models.app_db.init(str(tmp_path / "test_app.db"), pragmas=PRAGMAS)
    models.init_app_db()

    app = FastAPI()
    for r in (auth_router.router, voice.router):
        app.include_router(r)
    yield TestClient(app)

    models.app_db.init(original, pragmas=PRAGMAS)


@pytest.fixture
def cabecera(client):
    """Cuenta con sesión iniciada: devuelve la cabecera Authorization."""
    credenciales = {"username": "dictado", "password": "clave-segura-1"}
    assert client.post("/api/auth/register", json=credenciales).status_code == 201
    token = client.post("/api/auth/login", json=credenciales).json()["token"]
    return {"Authorization": f"Bearer {token}"}


class GroqFalso:
    """Solo `audio.transcriptions.create`: guarda los argumentos y devuelve `texto` o lanza `fallo`."""

    def __init__(self, texto="  El testigo TES-01 parpadea en rojo  ", fallo=None):
        self.texto, self.fallo, self.llamadas = texto, fallo, []
        self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=self._crear))

    def _crear(self, **kwargs):
        self.llamadas.append(kwargs)
        if self.fallo:
            raise self.fallo
        return SimpleNamespace(text=self.texto)


@pytest.fixture
def groq_falso(monkeypatch):
    falso = GroqFalso()
    monkeypatch.setattr(voice, "_obtener_cliente", lambda: falso)
    return falso


def error_de_groq(clase, estado):
    respuesta = httpx.Response(estado, request=httpx.Request("POST", "https://api.groq.com/openai/v1/audio/transcriptions"))
    return clase("fallo de prueba", response=respuesta, body=None)


def enviar(client, cabecera, audio=AUDIO, tipo="audio/webm", nombre="dictado.webm"):
    return client.post("/api/voice/transcribe", headers=cabecera, files={"file": (nombre, audio, tipo)})


def test_sin_sesion_no_se_transcribe(client, groq_falso):
    assert enviar(client, {}).status_code == 401
    assert groq_falso.llamadas == []


def test_devuelve_el_texto_limpio(client, cabecera, groq_falso):
    r = enviar(client, cabecera)
    assert r.status_code == 200
    assert r.json() == {"text": "El testigo TES-01 parpadea en rojo"}
    llamada = groq_falso.llamadas[0]
    assert llamada["file"] == ("grabacion.webm", AUDIO)
    assert llamada["language"] == "es"
    assert llamada["model"] == voice.settings.stt_model


@pytest.mark.parametrize(("tipo", "extension"), [("audio/mp4", "mp4"), ("audio/ogg;codecs=opus", "ogg")])
def test_la_extension_sale_del_tipo_y_no_del_nombre(client, cabecera, groq_falso, tipo, extension):
    # Safari graba en mp4 y Firefox puede mandar ogg; el nombre que ponga el navegador no importa.
    assert enviar(client, cabecera, tipo=tipo, nombre="cualquier-cosa.bin").status_code == 200
    assert groq_falso.llamadas[0]["file"][0] == f"grabacion.{extension}"


def test_lo_que_no_es_audio_no_llega_a_groq(client, cabecera, groq_falso):
    r = enviar(client, cabecera, audio=b"esto no es audio", tipo="text/plain", nombre="notas.txt")
    assert r.status_code == 415
    assert groq_falso.llamadas == []


def test_rechaza_una_grabacion_vacia(client, cabecera, groq_falso):
    assert enviar(client, cabecera, audio=b"").status_code == 400
    assert groq_falso.llamadas == []


def test_rechaza_una_grabacion_demasiado_grande(client, cabecera, groq_falso, monkeypatch):
    monkeypatch.setattr(voice, "MAX_AUDIO_BYTES", 10)
    assert enviar(client, cabecera, audio=b"x" * 11).status_code == 413
    assert groq_falso.llamadas == []


def test_sin_voz_reconocida(client, cabecera, groq_falso):
    groq_falso.texto = "   "
    assert enviar(client, cabecera).status_code == 422


def test_audio_que_groq_no_puede_leer(client, cabecera, groq_falso):
    # Un 400 de Groq es culpa del archivo, no una caída del servicio de IA (antes salía como 502).
    groq_falso.fallo = error_de_groq(groq.BadRequestError, 400)
    r = enviar(client, cabecera)
    assert r.status_code == 422
    assert "grabación" in r.json()["detail"]


def test_limite_de_groq(client, cabecera, groq_falso):
    groq_falso.fallo = error_de_groq(groq.RateLimitError, 429)
    assert enviar(client, cabecera).status_code == 429
