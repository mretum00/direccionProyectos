"""
ThermoDrive HTM-240 — Backend (FastAPI).

- api/      endpoints (un router por tema) y modelos Pydantic del contrato.
- core/     autenticación y registro de consultas.
- rag/      ingesta, recuperación, análisis de la consulta, generación fundamentada.
- db/       modelos Peewee y repositorios de las dos BD (RAG y aplicación).

Toda la configuración procede de variables de entorno (ver config.py y .env.example).

Ejecutar desde esta carpeta (respeta API_HOST / API_PORT del .env):
  pip install -r ../requirements.txt
  python -m rag.ingestion.build_index     # solo la primera vez o al cambiar los manuales
  python main.py

Con recarga automática en desarrollo:
  uvicorn main:app --reload --port <API_PORT>
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routers import admin, auth, chat, conversations, documents, voice
from config import settings
from db.models import init_app_db

logging.basicConfig(level=settings.log_level, format="%(asctime)s - %(levelname)s - %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("ThermoDrive")


def preparar_rag() -> None:
    """Comprueba que la BD del RAG es compatible y carga el modelo de embeddings.

    La documentación no se carga en memoria: cada consulta la lee de la BD. Si la BD falta o se
    generó con otro modelo, el servidor arranca igualmente (login, conversaciones y documentos
    siguen funcionando) y el chat responde 503 con un aviso claro.
    """
    from rag.embeddings import codificar_consulta
    from rag.retrieval.store import BaseDocumentalNoDisponible, comprobar_base

    try:
        meta = comprobar_base()
    except BaseDocumentalNoDisponible as exc:
        logger.error("Base documental no disponible: %s", exc)
        return
    codificar_consulta("calentamiento")
    logger.info("Base documental lista (modelo %s, generada el %s)", meta.get("embedding_model"), meta.get("created_at"))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Usuarios, sesiones y chats: crea las tablas la primera vez (no borra nada).
    init_app_db()
    if settings.rag_preload_model:
        preparar_rag()
    yield


app = FastAPI(title="ARSOFT AI Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(conversations.router)
app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(admin.router)
app.include_router(voice.router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=settings.api_host, port=settings.api_port)
