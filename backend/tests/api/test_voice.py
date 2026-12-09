"""Dictado por voz: POST /api/transcribe (Groq se sustituye por una función falsa)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.routers import auth as auth_router
from api.routers import voice
from db import models
from rag.generation.llm_client import LLMServiceError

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


@pytest.fixture
def transcripciones(monkeypatch):
    """Sustituye la llamada a Groq y guarda con qué se ha llamado."""
    llamadas = []

    def falsa(audio, nombre_archivo, *, pista=""):
        llamadas.append({"audio": audio, "nombre": nombre_archivo, "pista": pista})
        return "El testigo TES-01 parpadea en rojo"

    monkeypatch.setattr(voice, "transcribir_audio", falsa)
    return llamadas


def enviar(client, cabecera, audio=AUDIO, tipo="audio/webm;codecs=opus"):
    return client.post("/api/transcribe", content=audio, headers={**cabecera, "Content-Type": tipo})


def test_sin_sesion_no_se_transcribe(client, transcripciones):
    r = client.post("/api/transcribe", content=AUDIO, headers={"Content-Type": "audio/webm"})
    assert r.status_code == 401
    assert transcripciones == []


def test_devuelve_el_texto_y_pasa_el_formato_y_la_pista(client, cabecera, transcripciones):
    r = enviar(client, cabecera)
    assert r.status_code == 200
    assert r.json() == {"text": "El testigo TES-01 parpadea en rojo"}
    # "audio/webm;codecs=opus" -> archivo .webm para Groq, con el audio tal cual y la pista de vocabulario.
    assert transcripciones[0]["nombre"] == "pregunta.webm"
    assert transcripciones[0]["audio"] == AUDIO
    assert "TES-01" in transcripciones[0]["pista"]


@pytest.mark.parametrize(("tipo", "extension"), [("audio/ogg;codecs=opus", "ogg"), ("audio/mp4", "mp4")])
def test_acepta_los_formatos_de_firefox_y_safari(client, cabecera, transcripciones, tipo, extension):
    assert enviar(client, cabecera, tipo=tipo).status_code == 200
    assert transcripciones[0]["nombre"] == f"pregunta.{extension}"


def test_rechaza_un_formato_que_no_es_audio(client, cabecera, transcripciones):
    r = enviar(client, cabecera, tipo="application/json")
    assert r.status_code == 415
    assert transcripciones == []


def test_rechaza_una_grabacion_vacia(client, cabecera, transcripciones):
    assert enviar(client, cabecera, audio=b"").status_code == 400
    assert transcripciones == []


def test_rechaza_una_grabacion_demasiado_grande(client, cabecera, transcripciones, monkeypatch):
    monkeypatch.setattr(voice, "MAX_BYTES", 10)
    r = enviar(client, cabecera, audio=b"x" * 11)
    assert r.status_code == 413
    assert transcripciones == []


def test_un_fallo_de_groq_llega_con_su_mensaje(client, cabecera, monkeypatch):
    def falla(*_args, **_kwargs):
        raise LLMServiceError("rate_limit", "Demasiadas solicitudes.", http_status=429)

    monkeypatch.setattr(voice, "transcribir_audio", falla)
    r = enviar(client, cabecera)
    assert r.status_code == 429
    assert r.json()["detail"] == "Demasiadas solicitudes."
