"""
Configuración centralizada del backend.

Todos los valores salen de variables de entorno (archivo `.env` en la raíz del
repositorio). Ningún otro módulo debe leer `os.environ` ni hardcodear rutas,
modelos, puertos u orígenes: se importan desde aquí.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent

# Versiones del sistema ThermoDrive HTM-240 que cubre la documentación. Es la ÚNICA lista:
# el generador de la BD, el pipeline RAG y el frontend (GET /api/versions) la leen de aquí.
# Al añadir una versión, hay que regenerar la BD (python -m rag.ingestion.build_index).
ENGINE_VERSIONS = ("V1.0", "V1.1", "V2.0")

# Carga explícita del .env de la raíz, sin depender del directorio desde el que
# se lance uvicorn. Las variables ya definidas en el entorno tienen prioridad.
load_dotenv(PROJECT_ROOT / ".env")


def _get_str(name: str, default: str) -> str:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else default


def _get_number(name: str, default: int | float) -> int | float:
    """Entero o decimal según el tipo del valor por defecto."""
    raw = _get_str(name, "")
    if not raw:
        return default
    tipo = type(default)
    try:
        return tipo(raw)
    except ValueError as exc:
        esperado = "un entero" if tipo is int else "un número"
        raise ValueError(f"La variable de entorno {name} debe ser {esperado}, recibido: {raw!r}") from exc


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    valor = raw.strip().lower()
    if valor in {"1", "true", "yes", "on", "si", "sí"}:
        return True
    if valor in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"La variable de entorno {name} debe ser booleana (true/false), recibido: {raw!r}")


def _get_list(name: str, default: str) -> list[str]:
    return [item.strip() for item in _get_str(name, default).split(",") if item.strip()]


def _resolve(base: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (base / path).resolve()


@dataclass(frozen=True)
class Settings:
    # --- Servidor ---
    api_host: str
    api_port: int
    cors_origins: list[str]
    log_level: str

    # --- Rutas ---
    db_path: Path
    app_db_path: Path
    manuals_dir: Path

    # --- Usuarios y chats ---
    chat_history_limit: int
    session_ttl_hours: int
    login_max_attempts: int
    login_lockout_minutes: int
    chat_max_message_chars: int

    # --- IA ---
    embedding_model: str
    groq_api_key: str | None
    llm_model: str
    llm_temperature: float
    llm_max_tokens: int
    llm_reasoning_effort: str

    # --- RAG: ingesta ---
    rag_chunk_max_chars: int
    rag_chunk_overlap: int
    rag_parent_max_chars: int

    # --- RAG: búsqueda y contexto ---
    rag_top_k: int
    rag_max_chunks_per_document: int
    rag_context_max_chars: int
    rag_query_analysis_enabled: bool
    rag_ambiguity_detection_enabled: bool
    source_excerpt_chars: int
    rag_preload_model: bool


def load_settings() -> Settings:
    chunk_max = _get_number("RAG_CHUNK_MAX_CHARS", 1400)
    overlap = _get_number("RAG_CHUNK_OVERLAP", 150)
    if not 0 <= overlap < chunk_max:
        raise ValueError("RAG_CHUNK_OVERLAP debe ser >= 0 y menor que RAG_CHUNK_MAX_CHARS")

    session_ttl_hours = _get_number("SESSION_TTL_HOURS", 8)
    if session_ttl_hours <= 0:
        raise ValueError("SESSION_TTL_HOURS debe ser un entero positivo")

    login_max_attempts = _get_number("LOGIN_MAX_ATTEMPTS", 5)
    login_lockout_minutes = _get_number("LOGIN_LOCKOUT_MINUTES", 15)
    chat_max_message_chars = _get_number("CHAT_MAX_MESSAGE_CHARS", 2000)
    if login_max_attempts <= 0 or login_lockout_minutes <= 0 or chat_max_message_chars <= 0:
        raise ValueError("LOGIN_MAX_ATTEMPTS, LOGIN_LOCKOUT_MINUTES y CHAT_MAX_MESSAGE_CHARS deben ser enteros positivos")

    return Settings(
        api_host=_get_str("API_HOST", "127.0.0.1"),
        api_port=_get_number("API_PORT", 8000),
        cors_origins=_get_list("CORS_ORIGINS", "http://localhost:5173,http://localhost:3000"),
        log_level=_get_str("LOG_LEVEL", "INFO").upper(),
        # DB_NAME es relativo a la raíz del repo (o ruta absoluta).
        db_path=_resolve(PROJECT_ROOT, _get_str("DB_NAME", "thermodrive_rag.db")),
        # Usuarios, sesiones y chats. Es OTRA BD: la del RAG se borra cada vez que se regenera.
        app_db_path=_resolve(PROJECT_ROOT, _get_str("APP_DB_NAME", "thermodrive_app.db")),
        # MANUALS_DIR es relativo a backend/db/ (o ruta absoluta).
        manuals_dir=_resolve(BACKEND_DIR / "db", _get_str("MANUALS_DIR", "manual_htm240")),
        # Mensajes previos de la conversación que se usan para entender preguntas de seguimiento.
        chat_history_limit=_get_number("CHAT_HISTORY_LIMIT", 6),
        session_ttl_hours=session_ttl_hours,
        # Intentos fallidos de inicio de sesión (por usuario y dirección) antes de bloquear temporalmente.
        login_max_attempts=login_max_attempts,
        login_lockout_minutes=login_lockout_minutes,
        # Longitud máxima de una pregunta: limita abusos y el coste de las llamadas al modelo.
        chat_max_message_chars=chat_max_message_chars,
        # Debe ser el mismo al generar la BD y al responder: el backend lo comprueba al arrancar.
        embedding_model=_get_str("EMBEDDING_MODEL", "intfloat/multilingual-e5-small"),
        groq_api_key=os.getenv("GROQ_API_KEY") or None,
        llm_model=_get_str("LLM_MODEL", "openai/gpt-oss-20b"),
        llm_temperature=_get_number("LLM_TEMPERATURE", 0.1),
        # Tokens máximos de la respuesta (incluye el razonamiento interno de gpt-oss).
        llm_max_tokens=_get_number("LLM_MAX_TOKENS", 2048),
        # low | medium | high para modelos que razonan (gpt-oss). Vacío = no se envía.
        llm_reasoning_effort=os.getenv("LLM_REASONING_EFFORT", "low").strip(),
        # Tamaño máximo de un fragmento de búsqueda: e5-small lee 512 tokens (~1500 caracteres).
        rag_chunk_max_chars=chunk_max,
        rag_chunk_overlap=overlap,
        # Un documento no catalogado más corto que esto se entrega entero al LLM (procedimientos, boletines).
        rag_parent_max_chars=_get_number("RAG_PARENT_MAX_CHARS", 3500),
        rag_top_k=_get_number("RAG_TOP_K", 6),
        rag_max_chunks_per_document=_get_number("RAG_MAX_CHUNKS_PER_DOCUMENT", 2),
        # Presupuesto de contexto para el LLM, en caracteres (~3 caracteres por token).
        rag_context_max_chars=_get_number("RAG_CONTEXT_MAX_CHARS", 9000),
        # Llamada que resuelve el historial y añade términos del glosario a la búsqueda.
        rag_query_analysis_enabled=_get_bool("RAG_QUERY_ANALYSIS_ENABLED", True),
        # Aclaración ante preguntas que nombran un componente del que hay varios ("la bomba").
        rag_ambiguity_detection_enabled=_get_bool("RAG_AMBIGUITY_DETECTION_ENABLED", True),
        source_excerpt_chars=_get_number("SOURCE_EXCERPT_CHARS", 700),
        # Comprueba la BD del RAG y carga el modelo de embeddings al arrancar (la primera consulta no espera).
        rag_preload_model=_get_bool("RAG_PRELOAD_MODEL", True),
    )


settings = load_settings()
