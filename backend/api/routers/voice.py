from fastapi import APIRouter, Depends, HTTPException, UploadFile
from groq import APIError

from core.auth import usuario_actual
from rag.generation.llm_client import (
    LLMServiceError,
    _obtener_cliente,
    clasificar_error,
)

router = APIRouter(prefix="/api/voice", tags=["voice"])
MAX_AUDIO_BYTES = 8 * 1024 * 1024


@router.post("/transcribe", dependencies=[Depends(usuario_actual)])
def transcribir(file: UploadFile) -> dict[str, str]:
    audio = file.file.read(MAX_AUDIO_BYTES + 1)

    if not audio:
        raise HTTPException(400, "La grabación está vacía.")
    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(413, "La grabación supera los 8 MiB.")

    try:
        cliente = _obtener_cliente()
        resultado = cliente.audio.transcriptions.create(
            file=(file.filename or "grabacion.webm", audio),
            model="whisper-large-v3-turbo",
            language="es",
        )
    except LLMServiceError as error:
        raise HTTPException(error.http_status, error.user_message) from error
    except APIError as error:
        fallo = clasificar_error(error)
        raise HTTPException(fallo.http_status, fallo.user_message) from error

    texto = resultado.text.strip()
    if not texto:
        raise HTTPException(422, "No se ha reconocido voz en la grabación.")

    return {"text": texto}