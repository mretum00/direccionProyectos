"""Tarea 8: autenticación, roles e independencia de historiales con varias cuentas."""

from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core import auth
from db import models
from db.models import ahora_iso
from db.repositories import ConversationRepository, NewMessage, UserRepository
from api.routers import admin, conversations
from api.routers import auth as auth_router

PRAGMAS = {"foreign_keys": 1, "journal_mode": "wal"}


@pytest.fixture
def client(tmp_path):
    original = models.app_db.database
    models.app_db.init(str(tmp_path / "test_app.db"), pragmas=PRAGMAS)
    models.init_app_db()
    auth.reiniciar_bloqueos()

    app = FastAPI()
    for r in (auth_router.router, conversations.router, admin.router):
        app.include_router(r)
    yield TestClient(app)

    models.app_db.init(original, pragmas=PRAGMAS)


def entrar(client, username, password="clave-segura-1"):
    """Registra la cuenta, inicia sesión y devuelve la cabecera con el token."""
    assert client.post("/api/auth/register", json={"username": username, "password": password}).status_code == 201
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def hacer_admin(username):
    repo = UserRepository()
    repo.update_account(repo.get_by_username(username).id, role="admin")


def crear_conversacion(username):
    user = UserRepository().get_by_username(username)
    conv_id = str(uuid4())
    pregunta = NewMessage(id=str(uuid4()), role="user", content="¿Pregunta?", created_at=ahora_iso(),
                          engine_version="V1.0", profile="mechanic")
    respuesta = NewMessage(id=str(uuid4()), role="assistant", content="Respuesta", created_at=ahora_iso(),
                           response={}, engine_version="V1.0", profile="mechanic")
    ConversationRepository().add_exchange(user, conv_id, "V1.0", "mechanic", pregunta, respuesta)
    return conv_id


def test_contrasena_no_se_guarda_en_claro(client):
    entrar(client, "ana", "clave-segura-1")
    user = UserRepository().get_by_username("ana")
    assert "clave-segura-1" not in user.password_hash
    assert user.password_hash.startswith("pbkdf2_sha256$")


@pytest.mark.parametrize("role_body", [{}, {"role": "user"}])
def test_registro_crea_una_cuenta_normal(client, role_body):
    r = client.post("/api/auth/register", json={"username": "normal", "password": "clave-segura-1", **role_body})
    assert r.status_code == 201
    assert r.json()["role"] == "user"


def test_registro_publico_rechaza_el_rol_administrador(client):
    r = client.post("/api/auth/register",
                    json={"username": "jefa", "password": "clave-segura-1", "role": "admin"})
    assert r.status_code == 422
    assert UserRepository().get_by_username("jefa") is None


def test_registro_rechaza_un_rol_desconocido(client):
    r = client.post("/api/auth/register",
                    json={"username": "otro", "password": "clave-segura-1", "role": "superusuario"})
    assert r.status_code == 422


def test_logout_invalida_el_token(client):
    cabecera = entrar(client, "ana")
    assert client.get("/api/auth/me", headers=cabecera).status_code == 200
    assert client.post("/api/auth/logout", headers=cabecera).status_code == 204
    assert client.get("/api/auth/me", headers=cabecera).status_code == 401


def test_la_sesion_caduca_sin_renovar_su_plazo_y_el_historial_se_conserva(client, monkeypatch):
    now = 1_800_000_000
    monkeypatch.setattr(auth, "time", lambda: now)
    cabecera = entrar(client, "ana")
    conv = crear_conversacion("ana")
    expires_at = now + auth.settings.session_ttl_hours * 3600
    assert UserRepository().get_by_username("ana").token_expires_at == expires_at

    now = expires_at - 1
    assert client.get("/api/auth/me", headers=cabecera).status_code == 200
    now = expires_at
    assert client.get("/api/conversations", headers=cabecera).status_code == 401

    login = client.post("/api/auth/login", json={"username": "ana", "password": "clave-segura-1"})
    assert login.status_code == 200
    nueva = {"Authorization": f"Bearer {login.json()['token']}"}
    assert nueva != cabecera
    assert client.get(f"/api/conversations/{conv}", headers=nueva).status_code == 200
    assert client.get("/api/auth/me", headers=cabecera).status_code == 401


def test_la_migracion_invalida_tokens_sin_caducidad_y_conserva_los_datos(client):
    cabecera = entrar(client, "ana")
    conv = crear_conversacion("ana")
    with models.app_db.connection_context():
        models.app_db.execute_sql("ALTER TABLE users DROP COLUMN token_expires_at")

    models.init_app_db()
    models.init_app_db()
    assert client.get("/api/auth/me", headers=cabecera).status_code == 401
    assert UserRepository().get_by_username("ana").token_expires_at is None

    login = client.post("/api/auth/login", json={"username": "ana", "password": "clave-segura-1"})
    assert login.status_code == 200
    nueva = {"Authorization": f"Bearer {login.json()['token']}"}
    assert client.get(f"/api/conversations/{conv}", headers=nueva).status_code == 200


def test_historiales_independientes(client):
    ana, beto = entrar(client, "ana"), entrar(client, "beto")
    conv = crear_conversacion("ana")

    # Ana ve su conversación; Beto no la ve en su lista
    assert conv in [c["id"] for c in client.get("/api/conversations", headers=ana).json()["conversations"]]
    assert conv not in [c["id"] for c in client.get("/api/conversations", headers=beto).json()["conversations"]]

    # Beto no puede leerla, cambiarla, duplicarla ni borrarla aunque conozca su id
    assert client.get(f"/api/conversations/{conv}", headers=beto).status_code in (403, 404)
    assert client.patch(f"/api/conversations/{conv}", json={"title": "x"}, headers=beto).status_code in (403, 404)
    assert client.post(f"/api/conversations/{conv}/duplicate", headers=beto).status_code in (403, 404)
    assert client.delete(f"/api/conversations/{conv}", headers=beto).status_code in (403, 404)

    # Sigue intacta para Ana
    assert client.get(f"/api/conversations/{conv}", headers=ana).status_code == 200


def test_usuario_normal_no_accede_a_admin(client):
    cabecera = entrar(client, "ana")
    assert client.get("/api/admin/users", headers=cabecera).status_code == 403
    user_id = UserRepository().get_by_username("ana").id
    assert client.patch(f"/api/admin/users/{user_id}", json={"role": "admin"}, headers=cabecera).status_code == 403
    assert UserRepository().get_by_username("ana").role == "user"
    assert client.get("/api/admin/users").status_code == 401


def test_admin_desactiva_y_reactiva_cuentas(client):
    jefe = entrar(client, "jefe")
    hacer_admin("jefe")
    beto = entrar(client, "beto")
    beto_id = UserRepository().get_by_username("beto").id

    nombres = [u["username"] for u in client.get("/api/admin/users", headers=jefe).json()["users"]]
    assert {"jefe", "beto"} <= set(nombres)

    # Al desactivarla, su sesión deja de valer y no puede volver a entrar
    assert client.patch(f"/api/admin/users/{beto_id}", json={"active": False}, headers=jefe).status_code == 200
    assert client.get("/api/auth/me", headers=beto).status_code == 401
    r = client.post("/api/auth/login", json={"username": "beto", "password": "clave-segura-1"})
    assert r.status_code == 403

    # Reactivada, puede entrar de nuevo
    assert client.patch(f"/api/admin/users/{beto_id}", json={"active": True}, headers=jefe).status_code == 200
    r = client.post("/api/auth/login", json={"username": "beto", "password": "clave-segura-1"})
    assert r.status_code == 200


def test_admin_no_puede_quitarse_el_rol(client):
    jefe = entrar(client, "jefe")
    hacer_admin("jefe")
    jefe_id = UserRepository().get_by_username("jefe").id
    assert client.patch(f"/api/admin/users/{jefe_id}", json={"role": "user"}, headers=jefe).status_code == 400
    assert client.patch(f"/api/admin/users/{jefe_id}", json={"active": False}, headers=jefe).status_code == 400


def test_admin_no_ve_conversaciones_ajenas(client):
    entrar(client, "ana")
    jefe = entrar(client, "jefe")
    hacer_admin("jefe")
    conv = crear_conversacion("ana")
    assert client.get(f"/api/conversations/{conv}", headers=jefe).status_code in (403, 404)

def test_bloqueo_tras_varios_fallos_de_inicio_de_sesion(client):
    """3-26: tras LOGIN_MAX_ATTEMPTS fallos se responde 429, incluso con la contraseña correcta."""
    entrar(client, "eva", "clave-segura-1")
    for _ in range(auth.settings.login_max_attempts):
        r = client.post("/api/auth/login", json={"username": "eva", "password": "incorrecta"})
        assert r.status_code == 401
    r = client.post("/api/auth/login", json={"username": "eva", "password": "clave-segura-1"})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    # Las demás cuentas siguen pudiendo entrar
    entrar(client, "luis", "clave-segura-1")


def test_inicio_correcto_reinicia_los_fallos(client):
    entrar(client, "sara", "clave-segura-1")
    for _ in range(2):
        for _ in range(auth.settings.login_max_attempts - 1):
            client.post("/api/auth/login", json={"username": "sara", "password": "incorrecta"})
        r = client.post("/api/auth/login", json={"username": "sara", "password": "clave-segura-1"})
        assert r.status_code == 200
