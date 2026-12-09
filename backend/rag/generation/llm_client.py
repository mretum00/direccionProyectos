"""Cliente del LLM (Groq) con salida JSON, reintentos acotados y errores tipados.

- Todas las llamadas piden JSON (`response_format=json_object`): el backend nunca tiene
  que adivinar la estructura de la salida.
- Si Groq responde 429 indicando una espera corta (≤ 10 s), se espera y se reintenta,
  como máximo dos veces. Con esperas largas (límite diario) se falla enseguida.
- Los errores del proveedor se convierten en `LLMServiceError`, cuyo `user_message` es
  lo único que llega al cliente: nunca se expone el mensaje original del proveedor.
- Cada llamada devuelve también el consumo de tokens, que se guarda en el registro.
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Any

from config import settings
from rag.texto import limpiar_salida_llm

logger = logging.getLogger(__name__)

ESPERA_MAXIMA_REINTENTO = 10.0
MAX_REINTENTOS = 2


class LLMServiceError(RuntimeError):
    """Fallo conocido del servicio de lenguaje (`code` para el registro, `user_message` para el usuario)."""

    def __init__(self, code: str, user_message: str, *, http_status: int = 503) -> None:
        super().__init__(code)
        self.code = code
        self.user_message = user_message
        self.http_status = http_status


@dataclass(frozen=True)
class Uso:
    """Tokens consumidos por una llamada."""

    prompt: int = 0
    completion: int = 0

    @property
    def total(self) -> int:
        return self.prompt + self.completion

    def como_dict(self) -> dict[str, int]:
        return {"prompt_tokens": self.prompt, "completion_tokens": self.completion, "total_tokens": self.total}


def clasificar_error(error: Exception) -> LLMServiceError:
    """Convierte las excepciones habituales de Groq en errores controlados."""
    nombre = type(error).__name__
    estado = getattr(error, "status_code", None)
    if nombre == "RateLimitError" or estado == 429:
        return LLMServiceError(
            "rate_limit",
            "El servicio de IA está recibiendo demasiadas solicitudes. Espera un momento e inténtalo de nuevo.",
            http_status=429,
        )
    if nombre in {"APITimeoutError", "TimeoutError"} or estado == 408:
        return LLMServiceError(
            "provider_timeout", "El servicio de IA ha tardado demasiado en responder. Inténtalo de nuevo.",
        )
    if nombre in {"APIConnectionError", "ConnectError", "ConnectionError"}:
        return LLMServiceError(
            "provider_connection",
            "No se ha podido conectar con el servicio de IA. Comprueba la conexión e inténtalo de nuevo.",
        )
    if nombre in {"AuthenticationError", "PermissionDeniedError"} or estado in {401, 403}:
        return LLMServiceError(
            "provider_authentication",
            "El servicio de IA no está disponible por un problema de configuración. Contacta con el administrador.",
        )
    if nombre in {"InternalServerError", "ServiceUnavailableError"} or (isinstance(estado, int) and estado >= 500):
        return LLMServiceError(
            "provider_unavailable", "El servicio de IA no está disponible temporalmente. Inténtalo de nuevo más tarde.",
        )
    return LLMServiceError(
        "provider_error", "No se ha podido completar la consulta con el servicio de IA. Inténtalo de nuevo.",
        http_status=502,
    )


def segundos_de_espera(error: Exception) -> float | None:
    """Espera que sugiere un 429 ("try again in 1.5s", "in 850ms", "in 2m3.5s")."""
    texto = str(error)
    coincidencia = re.search(r"try again in\s+(?:(\d+)m)?\s*([\d.]+)\s*(ms|s)\b", texto, re.IGNORECASE)
    if not coincidencia:
        return None
    minutos = int(coincidencia.group(1) or 0)
    valor = float(coincidencia.group(2))
    return minutos * 60 + (valor / 1000 if coincidencia.group(3).lower() == "ms" else valor)


_cliente = None
_candado = threading.Lock()


def _obtener_cliente():
    global _cliente
    with _candado:
        if _cliente is None:
            if not settings.groq_api_key:
                raise LLMServiceError(
                    "missing_api_key", "El servicio de IA no está configurado. Contacta con el administrador."
                )
            from groq import Groq

            _cliente = Groq(api_key=settings.groq_api_key, timeout=45, max_retries=0)
        return _cliente


def completar_json(
    mensajes: list[dict[str, str]],
    *,
    max_tokens: int | None = None,
    esfuerzo: str | None = None,
    temperatura: float | None = None,
) -> tuple[dict[str, Any], Uso]:
    """Llama al modelo y devuelve su salida JSON ya interpretada y el consumo de tokens."""
    cliente = _obtener_cliente()
    from groq import omit

    esfuerzo = esfuerzo or settings.llm_reasoning_effort or None
    for intento in range(MAX_REINTENTOS + 1):
        try:
            respuesta = cliente.chat.completions.create(
                model=settings.llm_model,
                messages=mensajes,
                temperature=settings.llm_temperature if temperatura is None else temperatura,
                max_completion_tokens=max_tokens or settings.llm_max_tokens,
                reasoning_effort=esfuerzo if esfuerzo else omit,
                response_format={"type": "json_object"},
            )
            break
        except Exception as exc:  # noqa: BLE001 - se clasifica abajo
            error = clasificar_error(exc)
            espera = segundos_de_espera(exc) if error.code == "rate_limit" else None
            if espera is not None and espera <= ESPERA_MAXIMA_REINTENTO and intento < MAX_REINTENTOS:
                logger.info("Groq 429: se reintenta en %.1f s", espera)
                time.sleep(espera + 0.25)
                continue
            logger.warning("Fallo al llamar a Groq (%s): %s", error.code, type(exc).__name__)
            raise error from exc

    uso_bruto = getattr(respuesta, "usage", None)
    uso = Uso(
        int(getattr(uso_bruto, "prompt_tokens", 0) or 0),
        int(getattr(uso_bruto, "completion_tokens", 0) or 0),
    )
    opciones = getattr(respuesta, "choices", None) or []
    contenido = getattr(getattr(opciones[0], "message", None), "content", None) if opciones else None
    if not isinstance(contenido, str) or not contenido.strip():
        raise LLMServiceError("empty_output", "El servicio de IA no ha devuelto ninguna respuesta. Inténtalo de nuevo.",
                              http_status=502)
    try:
        datos = json.loads(limpiar_salida_llm(contenido))
    except json.JSONDecodeError:
        datos = None
    if not isinstance(datos, dict):
        raise LLMServiceError("invalid_output", "El servicio de IA ha devuelto una respuesta no válida. Inténtalo de nuevo.",
                              http_status=502)
    return datos, uso


def transcribir_audio(audio: bytes, nombre_archivo: str, *, pista: str = "") -> str:
    """Pasa a texto una grabación en español con Whisper (Groq).

    `nombre_archivo` lleva la extensión del formato ("pregunta.webm"): Groq la usa para leer el audio.
    `pista` es vocabulario que ayuda a Whisper a escribir bien los códigos técnicos.
    """
    cliente = _obtener_cliente()
    from groq import omit

    try:
        resultado = cliente.audio.transcriptions.create(
            model=settings.stt_model,
            file=(nombre_archivo, audio),
            language="es",
            prompt=pista or omit,
            response_format="json",
            temperature=0.0,
        )
    except Exception as exc:  # noqa: BLE001 - se clasifica abajo
        if getattr(exc, "status_code", None) == 400:
            # Groq rechaza el archivo (vacío, cortado o en un formato que no entiende).
            logger.warning("Groq no ha podido leer la grabación: %s", type(exc).__name__)
            raise LLMServiceError(
                "invalid_audio", "No se ha podido procesar la grabación. Vuelve a grabar la pregunta.", http_status=422,
            ) from exc
        error = clasificar_error(exc)
        logger.warning("Fallo al transcribir con Groq (%s): %s", error.code, type(exc).__name__)
        raise error from exc
    return limpiar_salida_llm(str(getattr(resultado, "text", "") or "")).strip()
