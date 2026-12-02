"""Tarea 11 (Equipo 3): pruebas automáticas de la API completa.

Se arranca la aplicación entera (main.app) con una base de datos de usuarios temporal,
así no se toca thermodrive_app.db. La base documental (thermodrive_rag.db) solo se lee.

Las preguntas del chat salen del Excel de validación del Equipo 4 y son casos que el
backend resuelve en las comprobaciones previas (versión, ambigüedad, seguridad), antes de
buscar en los manuales y antes de llamar a Groq. Si alguna llegara a buscar o a llamar al
modelo, la prueba falla: así no se gasta la clave ni dependen de la respuesta de la IA.

Si la IA acierta o no en las respuestas técnicas lo comprueban el Equipo 2 y el Equipo 4.
"""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import main
from db import models
from services import rag_pipeline, registro

PRAGMAS = {"foreign_keys": 1, "journal_mode": "wal"}
CLAVE = "clave-de-prueba-1"

# Pregunta 8 del Excel del Equipo 4 (ambigua: el backend pide aclarar qué bomba es)
PREGUNTA_BOMBA = "La bomba de refrigeración no funciona. ¿Qué procedimiento debo seguir para repararla?"


def no_debe_llamarse(*args, **kwargs):
    raise AssertionError("La consulta no debería llegar a la búsqueda ni a Groq")


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Base de usuarios y chats temporal (se borra sola al acabar la prueba)
    original = models.app_db.database
    models.app_db.init(str(tmp_path / "app_pruebas.db"), pragmas=PRAGMAS)
    models.init_app_db()

    # El registro de consultas se escribe en una carpeta temporal, no en backend/logs
    monkeypatch.setattr(registro, "RUTA_REGISTRO", tmp_path / "consultas.jsonl")

    # Ninguna prueba de este archivo debe buscar en los manuales ni llamar a Groq
    monkeypatch.setattr(rag_pipeline, "buscar_fragmentos", no_debe_llamarse)
    monkeypatch.setattr(rag_pipeline, "generar_respuesta", no_debe_llamarse)
    monkeypatch.setattr(rag_pipeline, "traducir_consulta", no_debe_llamarse)

    yield TestClient(main.app)

    models.app_db.init(original, pragmas=PRAGMAS)


def entrar(client, username):
    """Crea la cuenta, inicia sesión y devuelve la cabecera con el token."""
    r = client.post("/api/auth/register", json={"username": username, "password": CLAVE})
    assert r.status_code == 201
    r = client.post("/api/auth/login", json={"username": username, "password": CLAVE})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}


def preguntar(client, cabecera, mensaje, version="V2.0", conversation_id=None, message_id=None):
    if conversation_id is None:
        conversation_id = str(uuid4())
    if message_id is None:
        message_id = str(uuid4())
    cuerpo = {
        "conversation_id": conversation_id,
        "message_id": message_id,
        "message": mensaje,
        "engine_version": version,
        "profile": "mechanic",
    }
    return client.post("/api/chat", json=cuerpo, headers=cabecera)


def codigos_alerta(respuesta):
    codigos = []
    for alerta in respuesta.get("safety_alerts", []):
        codigos.append(alerta["code"])
    return codigos


# ---------------------------------------------------------------------------
# Versiones y documentación
# ---------------------------------------------------------------------------

def test_versiones_disponibles(client):
    r = client.get("/api/versions")
    assert r.status_code == 200
    assert r.json() == {"versions": ["V1.0", "V1.1", "V2.0"]}


def test_lista_de_documentos_indexados(client):
    r = client.get("/api/documents")
    assert r.status_code == 200
    documentos = r.json()["documents"]
    assert len(documentos) > 0
    for doc in documentos:
        assert doc["filename"].endswith(".pdf")
        assert doc["status"] == "processed"


def test_abrir_pdf_de_un_documento(client):
    nombre = client.get("/api/documents").json()["documents"][0]["filename"]
    r = client.get("/api/documents/" + nombre + "/file")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF")


def test_pdf_que_no_existe_da_404(client):
    r = client.get("/api/documents/no-existe.pdf/file")
    assert r.status_code == 404


def test_no_se_puede_salir_de_la_carpeta_de_manuales(client):
    r = client.get("/api/documents/..%2F..%2F.env/file")
    assert r.status_code == 404
    assert "GROQ" not in r.text


# ---------------------------------------------------------------------------
# Registro, inicio y cierre de sesión
# ---------------------------------------------------------------------------

def test_registro_crea_usuario_normal(client):
    r = client.post("/api/auth/register", json={"username": "tecnico1", "password": CLAVE})
    assert r.status_code == 201
    usuario = r.json()
    assert usuario["username"] == "tecnico1"
    assert usuario["role"] == "user"
    assert usuario["active"] is True
    assert "password" not in usuario


def test_registro_con_usuario_repetido_da_409(client):
    client.post("/api/auth/register", json={"username": "tecnico1", "password": CLAVE})
    r = client.post("/api/auth/register", json={"username": "tecnico1", "password": CLAVE})
    assert r.status_code == 409


def test_registro_con_contrasena_corta_da_422(client):
    r = client.post("/api/auth/register", json={"username": "tecnico1", "password": "corta"})
    assert r.status_code == 422


def test_login_con_contrasena_incorrecta_da_401(client):
    client.post("/api/auth/register", json={"username": "tecnico1", "password": CLAVE})
    r = client.post("/api/auth/login", json={"username": "tecnico1", "password": "otra-clave-mala"})
    assert r.status_code == 401


def test_me_con_y_sin_sesion(client):
    assert client.get("/api/auth/me").status_code == 401
    cabecera = entrar(client, "tecnico1")
    r = client.get("/api/auth/me", headers=cabecera)
    assert r.status_code == 200
    assert r.json()["username"] == "tecnico1"


def test_logout_invalida_la_sesion(client):
    cabecera = entrar(client, "tecnico1")
    assert client.post("/api/auth/logout", headers=cabecera).status_code == 204
    assert client.get("/api/auth/me", headers=cabecera).status_code == 401


# ---------------------------------------------------------------------------
# Chat: validación de la petición
# ---------------------------------------------------------------------------

def test_chat_sin_sesion_da_401(client):
    r = preguntar(client, {}, "¿Qué significa HTM-0142?")
    assert r.status_code == 401


def test_chat_con_mensaje_vacio_da_422(client):
    cabecera = entrar(client, "tecnico1")
    r = preguntar(client, cabecera, "    ")
    assert r.status_code == 422


def test_chat_con_cuerpo_incompleto_da_422(client):
    cabecera = entrar(client, "tecnico1")
    r = client.post("/api/chat", json={}, headers=cabecera)
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Chat: casos del Excel de validación del Equipo 4
# ---------------------------------------------------------------------------

def test_sin_version_pide_elegir_la_version(client):
    cabecera = entrar(client, "tecnico1")
    r = preguntar(client, cabecera, "¿Qué temperatura de apertura tiene el termostato electrónico CMP-08?", version="")
    assert r.status_code == 200
    datos = r.json()
    assert datos["needs_clarification"] is True
    assert datos["clarification_kind"] == "engine_version"
    assert datos["sources"] == []


def test_version_que_no_existe_pide_elegir_la_version(client):
    cabecera = entrar(client, "tecnico1")
    r = preguntar(client, cabecera, "¿Qué temperatura de apertura tiene el termostato electrónico CMP-08?", version="V9.9")
    assert r.status_code == 200
    assert r.json()["clarification_kind"] == "engine_version"


def test_pregunta_8_bomba_ambigua_pide_aclaracion(client):
    # Excel E4, pregunta 8: debe preguntar si es CMP-01, CMP-02 o CMP-03
    cabecera = entrar(client, "tecnico1")
    r = preguntar(client, cabecera, PREGUNTA_BOMBA)
    assert r.status_code == 200
    datos = r.json()
    assert datos["needs_clarification"] is True
    assert datos["clarification_kind"] == "technical"
    for codigo in ["CMP-01", "CMP-02", "CMP-03"]:
        assert codigo in datos["message"]["content"]


def test_version_en_minusculas_se_acepta(client):
    cabecera = entrar(client, "tecnico1")
    r = preguntar(client, cabecera, PREGUNTA_BOMBA, version=" v2.0 ")
    assert r.status_code == 200
    # Si no reconociera la versión pediría la versión, no la aclaración de la bomba
    assert r.json()["clarification_kind"] == "technical"


def test_pregunta_11_version_distinta_a_la_seleccionada(client):
    # Excel E4, pregunta 11 con el selector en V2.0: debe avisar de que la pregunta es para V1.0
    cabecera = entrar(client, "tecnico1")
    mensaje = "¿Qué margen de corriente debe registrar la bomba auxiliar A CMP-02 durante una prueba funcional en un vehículo V1.0?"
    r = preguntar(client, cabecera, mensaje, version="V2.0")
    assert r.status_code == 200
    datos = r.json()
    assert datos["needs_clarification"] is True
    assert datos["clarification_kind"] == "version_mismatch"


def test_pregunta_2_alta_tension_da_aviso_de_seguridad(client):
    # Excel E4, pregunta 2: luz roja de alta tensión y olor a quemado
    cabecera = entrar(client, "tecnico1")
    mensaje = ("El vehículo presenta una luz roja de alta tensión, funciona en modo tortuga y noto olor a quemado. "
               "¿Puedo continuar conduciendo?")
    r = preguntar(client, cabecera, mensaje, version="")
    assert r.status_code == 200
    assert "high_voltage" in codigos_alerta(r.json())


@pytest.mark.xfail(
    strict=True,
    reason="Error detectado (Equipo 2): safety.py no reconoce 'testigo de temperatura' "
           "y no da el aviso de sobrecalentamiento si la pregunta llega sola",
)
def test_pregunta_19_temperatura_da_aviso_de_sobrecalentamiento(client):
    # Excel E4, pregunta 19 (texto completo): testigo de temperatura encendido
    cabecera = entrar(client, "tecnico1")
    mensaje = ("Tengo el testigo de temperatura y el del nivel de refrigerante encendidos. "
               "¿Puedo abrir el vaso de expansión para comprobar cuánto líquido queda?")
    r = preguntar(client, cabecera, mensaje, version="")
    assert r.status_code == 200
    assert "engine_overheating" in codigos_alerta(r.json())


# ---------------------------------------------------------------------------
# Chat y conversaciones guardadas
# ---------------------------------------------------------------------------

def test_la_consulta_se_guarda_en_el_historial(client):
    cabecera = entrar(client, "tecnico1")
    conv = str(uuid4())
    preguntar(client, cabecera, PREGUNTA_BOMBA, conversation_id=conv)
    r = client.get("/api/conversations", headers=cabecera)
    assert r.status_code == 200
    conversaciones = r.json()["conversations"]
    assert len(conversaciones) == 1
    assert conversaciones[0]["id"] == conv
    roles = [m["role"] for m in conversaciones[0]["messages"]]
    assert roles == ["user", "assistant"]


def test_reenviar_la_misma_pregunta_no_la_duplica(client):
    cabecera = entrar(client, "tecnico1")
    conv = str(uuid4())
    msg = str(uuid4())
    primera = preguntar(client, cabecera, PREGUNTA_BOMBA, conversation_id=conv, message_id=msg)
    segunda = preguntar(client, cabecera, PREGUNTA_BOMBA, conversation_id=conv, message_id=msg)
    assert primera.status_code == 200
    assert segunda.status_code == 200
    r = client.get("/api/conversations/" + conv, headers=cabecera)
    assert len(r.json()["messages"]) == 2


def test_un_usuario_no_ve_las_conversaciones_de_otro(client):
    ana = entrar(client, "ana")
    luis = entrar(client, "luis")
    conv = str(uuid4())
    preguntar(client, ana, PREGUNTA_BOMBA, conversation_id=conv)

    assert client.get("/api/conversations", headers=luis).json()["conversations"] == []
    assert client.get("/api/conversations/" + conv, headers=luis).status_code == 404
    # Tampoco puede escribir en la conversación de Ana
    assert preguntar(client, luis, PREGUNTA_BOMBA, conversation_id=conv).status_code == 404


def test_renombrar_duplicar_y_borrar_conversacion(client):
    cabecera = entrar(client, "tecnico1")
    conv = str(uuid4())
    preguntar(client, cabecera, PREGUNTA_BOMBA, conversation_id=conv)

    r = client.patch("/api/conversations/" + conv, json={"title": "Bomba averiada"}, headers=cabecera)
    assert r.status_code == 200
    assert r.json()["title"] == "Bomba averiada"

    r = client.post("/api/conversations/" + conv + "/duplicate", headers=cabecera)
    assert r.status_code == 201
    copia = r.json()["id"]
    assert copia != conv

    assert client.delete("/api/conversations/" + conv, headers=cabecera).status_code == 204
    assert client.get("/api/conversations/" + conv, headers=cabecera).status_code == 404
    assert client.get("/api/conversations/" + copia, headers=cabecera).status_code == 200
