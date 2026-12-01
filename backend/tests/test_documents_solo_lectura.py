"""A-274: la documentación web es de solo lectura."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from routers import documents


def test_documentos_son_solo_lectura():
    app = FastAPI()
    app.include_router(documents.router)
    client = TestClient(app)

    # No se puede subir
    assert client.post("/api/documents", files={"file": ("x.pdf", b"%PDF")}).status_code == 405
    # No se puede eliminar
    assert client.delete("/api/documents/manual.pdf").status_code in (404, 405)