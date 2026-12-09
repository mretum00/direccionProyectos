"""Dictado por voz: POST /api/transcribe convierte una grabación en el texto de la pregunta.

El navegador graba con el micrófono y envía el audio tal cual, como cuerpo de la petición con su
Content-Type (audio/webm en Chrome y Edge, audio/ogg en Firefox, audio/mp4 en Safari). El backend
lo transcribe con Whisper en Groq y devuelve el texto, que el usuario revisa antes de enviarlo al chat.

El audio no se guarda ni se registra. Hace falta sesión: así nadie consume la cuota de Groq sin cuenta.
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool

from api.schemas import TranscriptionResponse
from core.auth import usuario_actual
from rag.generation.llm_client import LLMServiceError, transcribir_audio
from rag.generation.prompts import PISTA_TRANSCRIPCION

router = APIRouter(prefix="/api", tags=["voice"])

# Formatos que graban los navegadores y que Whisper sabe leer, con la extensión que espera Groq.
FORMATOS_AUDIO = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "mp4",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
}

# El frontend corta la grabación al minuto (unos 500 KB en Opus): 5 MB deja margen de sobra.
MAX_BYTES = 5 * 1024 * 1024


@router.post("/transcribe", response_model=TranscriptionResponse, dependencies=[Depends(usuario_actual)])
async def transcribe(request: Request):
    # "audio/webm;codecs=opus" -> "audio/webm"
    tipo = request.headers.get("content-type", "").split(";")[0].strip().lower()
    extension = FORMATOS_AUDIO.get(tipo)
    if extension is None:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail="Formato de audio no admitido")

    # Se lee por partes para cortar en cuanto se pase del límite, sin cargar en memoria un archivo enorme.
    audio = bytearray()
    async for parte in request.stream():
        audio += parte
        if len(audio) > MAX_BYTES:
            # 413 en número: Starlette cambió el nombre de la constante y así vale para cualquier versión.
            raise HTTPException(
                status_code=413,
                detail="La grabación es demasiado larga. Haz la pregunta en menos de un minuto.",
            )
    if not audio:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La grabación está vacía")

    try:
        # La llamada a Groq es bloqueante: se hace en un hilo aparte para no frenar otras peticiones.
        texto = await run_in_threadpool(
            transcribir_audio, bytes(audio), f"pregunta.{extension}", pista=PISTA_TRANSCRIPCION
        )
    except LLMServiceError as exc:
        raise HTTPException(status_code=exc.http_status, detail=exc.user_message) from exc
    return TranscriptionResponse(text=texto)
