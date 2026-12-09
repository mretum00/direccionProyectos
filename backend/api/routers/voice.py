"""Dictado por voz: POST /api/voice/transcribe pasa a texto una grabación con Whisper en Groq.

El audio no se guarda. Hace falta sesión: así nadie gasta la cuota de Groq sin cuenta.
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from groq import APIError

from config import settings
from core.auth import usuario_actual
from rag.generation.llm_client import (
    LLMServiceError,
    _obtener_cliente,
    clasificar_error,
)

router = APIRouter(prefix="/api/voice", tags=["voice"])
MAX_AUDIO_BYTES = 8 * 1024 * 1024

# Formatos que graban los navegadores y que Whisper sabe leer, con la extensión por la que Groq los reconoce.
FORMATOS_AUDIO = {
    "audio/webm": "webm",
    "audio/mp4": "mp4",
    "audio/ogg": "ogg",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
}


@router.post("/transcribe", dependencies=[Depends(usuario_actual)])
def transcribir(file: UploadFile) -> dict[str, str]:
    # "audio/webm;codecs=opus" -> "audio/webm". Lo que no es audio no llega a Groq.
    tipo = (file.content_type or "").split(";")[0].strip().lower()
    extension = FORMATOS_AUDIO.get(tipo)
    if extension is None:
        raise HTTPException(415, "Formato de audio no admitido.")

    audio = file.file.read(MAX_AUDIO_BYTES + 1)

    if not audio:
        raise HTTPException(400, "La grabación está vacía.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "La grabación supera los 8 MiB.")

    try:
        cliente = _obtener_cliente()
        resultado = cliente.audio.transcriptions.create(
            # Groq reconoce el formato por la extensión: se usa la del tipo comprobado, no el nombre que mande el navegador.
            file=(f"grabacion.{extension}", audio),
            model=settings.stt_model,
            language="es",
        )
    except LLMServiceError as error:
        raise HTTPException(error.http_status, error.user_message) from error
    except APIError as error:
        if getattr(error, "status_code", None) == 400:
            # Groq no ha podido leer el audio (cortado o dañado): no es una caída del servicio de IA.
            raise HTTPException(422, "No se ha podido procesar la grabación. Vuelve a grabarla.") from error
        fallo = clasificar_error(error)
        raise HTTPException(fallo.http_status, fallo.user_message) from error

    texto = resultado.text.strip()
    if not texto:
        raise HTTPException(422, "No se ha reconocido voz en la grabación.")

    return {"text": texto}
