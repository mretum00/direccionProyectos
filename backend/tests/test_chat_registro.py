"""A-275: una consulta fallida se registra en auditoría y no se guarda en el historial."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import chat as chat_router
from services.auth import usuario_actual


class RepositorioFalso:
    """Sustituye a ConversationRepository para no tocar la base de datos."""

    def __init__(self):
        self.guardados = []

    def exists_for_other_user(self, user, conversation_id):
        return False

    def find_exchange(self, user, conversation_id, question_id):
        return None

    def message_id_taken(self, question_id):
        return False

    def recent_history(self, user, conversation_id, limit):
        return []

    def add_exchange(self, *args, **kwargs):
        self.guardados.append(args)
        return {}

    def delete_exchange(self, user, question_id):
        return False


@pytest.fixture
def entorno(monkeypatch):
    repo = RepositorioFalso()
    monkeypatch.setattr(chat_router, "conversaciones", repo)

    registros = []
    monkeypatch.setattr(
        chat_router.registro, "registrar_consulta",
        lambda *args, **kwargs: registros.append(kwargs),
    )

    app = FastAPI()
    app.include_router(chat_router.router)
    app.dependency_overrides[usuario_actual] = lambda: SimpleNamespace(id=1)

    yield TestClient(app), repo, registros


def _pregunta(message_id):
    return {
        "conversation_id": str(uuid4()),
        "message_id": message_id,
        "message": "pregunta de prueba",
        "engine_version": "V1.0",
        "profile": "mechanic",
    }


def test_consulta_fallida_se_registra_y_no_entra_en_historial(entorno, monkeypatch):
    client, repo, registros = entorno

    def rag_que_falla(*args, **kwargs):
        raise RuntimeError("fallo simulado")

    monkeypatch.setattr(chat_router.rag_pipeline, "armar_respuesta", rag_que_falla)

    message_id = str(uuid4())
    respuesta = client.post("/api/chat", json=_pregunta(message_id))

    # El usuario recibe un error genérico
    assert respuesta.status_code == 500
    assert respuesta.json()["detail"] == "Error interno al procesar la consulta"

    # Queda una entrada en el registro de auditoría con estado de error
    assert len(registros) == 1
    assert registros[0]["estado"] == "error"
    assert registros[0]["error"] == "RuntimeError"
    assert registros[0]["message_id"] == message_id

    # No se guarda nada en el historial
    assert repo.guardados == []