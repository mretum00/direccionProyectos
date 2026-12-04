"""
Modelos Peewee de las tablas SQLite del backend.

Hay DOS bases de datos, separadas a propósito:

- `rag_db` -> thermodrive_rag.db (settings.db_path): documentos, bloques y fragmentos indexados.
  La genera `python -m rag.ingestion.build_index`, que la BORRA y la vuelve a crear cada vez.
- `app_db` -> thermodrive_app.db (settings.app_db_path): usuarios (con su sesión) y el historial
  de conversaciones. Se crea sola al arrancar el backend (`init_app_db`) y nunca se borra.

Los modelos solo describen las tablas. Quien lee y escribe en ellas son los repositorios
(backend/db/repositories/): nadie más debería usar estos modelos directamente.
"""

from datetime import datetime, timezone

from peewee import (
    AutoField,
    BlobField,
    BooleanField,
    ForeignKeyField,
    IntegerField,
    Model,
    ModelSelect,
    SqliteDatabase,
    TextField,
)

from playhouse.migrate import SqliteMigrator, migrate

from config import settings

# Peewee no abre el archivo hasta la primera consulta: los repositorios abren y cierran la conexión en cada operación.
rag_db = SqliteDatabase(str(settings.db_path))

# foreign_keys=1: SQLite no aplica las claves ajenas (ni el borrado en cascada) si no se activa.
app_db = SqliteDatabase(str(settings.app_db_path), pragmas={"foreign_keys": 1, "journal_mode": "wal"})


# --- BD del RAG ---------------------------------------------------------------
# Cuatro tablas: documentos, bloques de contexto ("padres"), fragmentos que se buscan ("hijos",
# con su vector) y metadatos del índice (modelo de embeddings y parámetros de troceado).


class _RagMeta:
    database = rag_db


class RagModel(Model):
    Meta = _RagMeta


class RagDocument(RagModel):
    """Un archivo indexado y sus metadatos (versiones, tipo, si es una edición sustituida)."""
    doc_id = TextField(primary_key=True)          # nombre del archivo: "HTM240-PRC-003_....pdf"
    code = TextField(null=True)                   # "HTM240-PRC-003"
    title = TextField()
    doc_type = TextField(null=True)               # "PRC", "DTC", "HIS"...
    source_type = TextField()                     # tipo de fuente del contrato de la API
    versions = TextField()                        # lista JSON: '["V1.1", "V2.0"]'
    version_notes = TextField(default="{}")       # JSON {versión: nota} (ediciones heredadas)
    superseded = BooleanField(default=False)
    pages = IntegerField(default=0)

    class Meta(_RagMeta):
        table_name = "rag_documents"


class RagParent(RagModel):
    """Bloque de contexto que recibe el LLM: una entrada, un apartado o un documento corto."""
    parent_id = TextField(primary_key=True)
    doc_id = TextField(index=True)
    section = TextField()
    page = IntegerField(null=True)
    text = TextField()
    versions = TextField(null=True)               # solo si difieren de las del documento (casos)

    class Meta(_RagMeta):
        table_name = "rag_parents"


class RagChunk(RagModel):
    """Fragmento que se busca: texto, vector normalizado (float32) y bloque al que pertenece."""
    chunk_id = TextField(primary_key=True)
    parent_id = TextField(index=True)
    doc_id = TextField(index=True)
    section = TextField()
    page = IntegerField(null=True)
    text = TextField()
    versions = TextField(null=True)
    embedding = BlobField()

    class Meta(_RagMeta):
        table_name = "rag_chunks"


class RagIndexMeta(RagModel):
    """Parámetros con los que se generó el índice; el backend los comprueba al arrancar."""
    key = TextField(primary_key=True)
    value = TextField()

    class Meta(_RagMeta):
        table_name = "rag_meta"


RAG_TABLES = [RagDocument, RagParent, RagChunk, RagIndexMeta]

# Versión del esquema de estas tablas: la guarda la ingesta y el backend la exige al responder.
RAG_SCHEMA_VERSION = "2"


# --- BD de la aplicación --------------------------------------------------------
# Las fechas se guardan como texto ISO 8601 en UTC ("2026-11-18T10:00:00.000Z"), el mismo
# formato que usa el frontend (`Date.toISOString()`): así se pueden ordenar y comparar como cadenas.


def ahora_iso() -> str:
    """La fecha actual en el formato que guarda la BD de la aplicación."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class _AppMeta:
    # Fuera de AppModel porque Peewee borra el `Meta` de cada modelo al crearlo, y las subclases
    # heredan de esta para que el editor no marque como error que cada modelo redefina su Meta.
    database = app_db


class AppModel(Model):
    Meta = _AppMeta


class User(AppModel):
    """Usuario y su sesión. Cada usuario tiene como mucho UNA sesión: iniciar sesión en otro
    navegador sustituye el token y cierra la anterior."""

    id = AutoField()
    username = TextField(unique=True)             # se guarda en minúsculas: el login no distingue mayúsculas
    password_hash = TextField()                   # pbkdf2_sha256$iteraciones$sal$hash (nunca la contraseña)
    created_at = TextField()
    # Sesión actual. Solo se guarda el hash del token: si se filtra la BD, el token no sirve.
    # None = sin sesión iniciada. Las sesiones no caducan.
    token_hash = TextField(null=True, unique=True)
    # Rol: "admin" gestiona las cuentas; "user" hace consultas. El registro siempre crea "user";
    # el primer admin se crea con un script, nunca desde la API pública.
    role = TextField(default="user")
    # Una cuenta desactivada por un admin no puede iniciar sesión, pero conserva sus conversaciones.
    active = BooleanField(default=True)

    class Meta(_AppMeta):
        table_name = "users"

  


class Conversation(AppModel):
    id = TextField(primary_key=True)              # UUID generado por el frontend al empezar el chat
    user = ForeignKeyField(User, backref="conversations", on_delete="CASCADE")
    title = TextField()
    favorite = BooleanField(default=False)
    engine_version = TextField(default="")
    profile = TextField(default="")               # mechanic | user
    created_at = TextField()
    updated_at = TextField(index=True)
    # Lo crea `backref="messages"` de Message.conversation; la anotación es solo para el editor.
    messages: "ModelSelect[Message]"

    class Meta(_AppMeta):
        table_name = "conversations"


class Message(AppModel):
    seq = AutoField()                             # orden de los mensajes dentro de la conversación
    id = TextField(unique=True)                   # UUID público del mensaje
    conversation = ForeignKeyField(Conversation, backref="messages", on_delete="CASCADE")
    role = TextField()                            # user | assistant
    content = TextField()
    # Versión y perfil con los que se hizo la pregunta: se pueden cambiar a mitad de un chat,
    # así que cada mensaje guarda los suyos (la conversación solo guarda los últimos usados).
    engine_version = TextField(default="")
    profile = TextField(default="")
    response = TextField(null=True)               # JSON con evidencia y fuentes (solo mensajes del asistente)
    created_at = TextField()

    class Meta(_AppMeta):
        table_name = "messages"


APP_TABLES = [User, Conversation, Message]


def init_app_db() -> None:
    """Crea las tablas de la aplicación si no existen (no toca las que ya hay)."""
    settings.app_db_path.parent.mkdir(parents=True, exist_ok=True)
    with app_db.connection_context():
        # Antes de create_tables: este crea el índice único de users.token_hash y, si la columna aún
        # no existe, SQLite tomaría "token_hash" como un texto fijo (índice inútil o error de UNIQUE).
        if User._meta.table_name in app_db.get_tables():
            _move_sessions_to_users()
        app_db.create_tables(APP_TABLES, safe=True)
        _add_message_selection_columns()
        _add_user_role_columns()

def _add_user_role_columns() -> None:
    """BD creadas antes de los roles: añade `role` y `active` a `users`.
    Los usuarios que ya existían quedan como "user" y activos; el admin se asigna con el script."""
    existing = {column.name for column in app_db.get_columns(User._meta.table_name)}
    missing = [name for name in ("role", "active") if name not in existing]
    if not missing:
        return

    migrator = SqliteMigrator(app_db)
    with app_db.atomic():
        migrate(*(migrator.add_column(User._meta.table_name, name, getattr(User, name)) for name in missing))


def _add_message_selection_columns() -> None:
    """BD creadas antes de guardar la versión por mensaje: añade las columnas y las rellena
    con la última versión y perfil de su conversación (lo único que se sabía de ellas)."""
    existing = {column.name for column in app_db.get_columns(Message._meta.table_name)}
    missing = [name for name in ("engine_version", "profile") if name not in existing]
    if not missing:
        return

    migrator = SqliteMigrator(app_db)
    with app_db.atomic():
        migrate(*(migrator.add_column(Message._meta.table_name, name, getattr(Message, name)) for name in missing))
        for name in missing:
            app_db.execute_sql(
                f"UPDATE messages SET {name} = "
                f"(SELECT {name} FROM conversations WHERE conversations.id = messages.conversation_id)"
            )


def _move_sessions_to_users() -> None:
    """BD creadas cuando las sesiones tenían su propia tabla (`sessions`): añade la columna del
    token a `users` y borra la tabla vieja. Las sesiones abiertas se pierden: hay que volver a entrar.
    (En BD de cuando las sesiones caducaban queda una columna `token_expires` que ya no se usa.)"""
    existing = {column.name for column in app_db.get_columns(User._meta.table_name)}
    with app_db.atomic():
        if "token_hash" not in existing:
            migrator = SqliteMigrator(app_db)
            # Columna sin índice: el índice único de token_hash lo crea create_tables justo después
            # (así hay uno solo, con el mismo nombre que en una BD nueva).
            migrate(migrator.add_column(User._meta.table_name, "token_hash", TextField(null=True)))
        app_db.execute_sql("DROP TABLE IF EXISTS sessions")
