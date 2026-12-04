"""Versión del motor: la del selector manda; la escrita en la pregunta no la cambia en silencio.

- Versión vacía o desconocida en el selector -> aclaración `engine_version`.
- La pregunta menciona otra versión -> aclaración `version_mismatch`.
- La pregunta menciona varias versiones y ninguna es la seleccionada -> aclaración
  `version_comparison` (el RAG consulta una sola versión por turno). Si una de ellas es la
  seleccionada, se responde con la documentación de esa versión (los boletines explican los cambios).

No llama al LLM ni a los embeddings: se resuelve antes de buscar.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from config import ENGINE_VERSIONS

TipoAclaracionVersion = Literal["engine_version", "version_mismatch", "version_comparison"]


@dataclass(frozen=True)
class AclaracionVersion:
    tipo: TipoAclaracionVersion
    mensaje: str
    motivo: str   # resumen corto para el paso de comprobaciones


# Exige un prefijo explícito (V1.0, v.2 o "versión 1.0") para no confundir
# decimales, tolerancias o valores técnicos con versiones del sistema.
_PATRON_VERSION = re.compile(
    r"(?<![A-Z0-9])(?:"
    # Completa con prefijo V: "V1.0", "v 1,0", "v.2.0".
    r"V(?:\.|\s*)(?P<major_v>\d{1,2})\s*[.,]\s*(?P<minor_v>\d{1,2})(?!\d)"
    r"|"
    # Completa con la palabra versión: "versión 2.0", "versión del motor v1.1".
    r"VERSI[ÓO]N(?:\s+DEL\s+(?:MOTOR|SISTEMA|VEH[IÍ]CULO))?\s+"
    r"(?:V\.?\s*)?(?P<major_text>\d{1,2})\s*[.,]\s*(?P<minor_text>\d{1,2})(?!\d)"
    r"|"
    # Solo la versión mayor, pegada a la V: "v2", "V.2". Sin espacio entre la V y el
    # número para no tomar "12 V 3 veces" como una versión.
    r"V\.?(?P<major_corta>\d{1,2})(?![0-9A-ZÁÉÍÓÚÑ])(?!\s*[.,]\s*\d)"
    r"|"
    # Solo la versión mayor con la palabra versión: "versión 2", "versión del motor 1".
    r"VERSI[ÓO]N(?:\s+DEL\s+(?:MOTOR|SISTEMA|VEH[IÍ]CULO))?\s+"
    r"(?:V\.?\s*)?(?P<major_texto_corta>\d{1,2})(?![0-9A-ZÁÉÍÓÚÑ])(?!\s*[.,]\s*\d)"
    r")",
    re.IGNORECASE,
)

# Sufijo de una versión mayor que corresponde a varias versiones documentadas
# (por ejemplo "v1" puede ser V1.0 o V1.1): "V1.x".
_SUFIJO_FAMILIA = ".x"


def _resolver_version_mayor(major: int) -> str:
    """"v2" -> "V2.0" si es la única 2.x documentada; "v1" -> "V1.x" si hay varias."""
    candidatas = [v for v in ENGINE_VERSIONS if v.upper().startswith(f"V{major}.")]
    if len(candidatas) == 1:
        return candidatas[0]
    if candidatas:
        return f"V{major}{_SUFIJO_FAMILIA}"
    return f"V{major}"


def _candidatas_familia(version: str) -> list[str]:
    """Versiones documentadas a las que puede referirse "V1.x"."""
    prefijo = version[: -len(_SUFIJO_FAMILIA)] + "."
    return [v for v in ENGINE_VERSIONS if v.upper().startswith(prefijo)]


def extraer_versiones_mencionadas(texto: str) -> list[str]:
    """Devuelve versiones explícitas y únicas, conservando el orden de aparición.

    Acepta, por ejemplo, "V1.0", "v 1,0", "versión 2.0", "v2", "v.2" y
    "versión 2". Una versión mayor sola se resuelve con las documentadas:
    "v2" -> "V2.0"; "v1" -> "V1.x" (puede ser V1.0 o V1.1). No interpreta
    números decimales sin prefijo como versiones.
    """
    encontradas: list[str] = []
    for coincidencia in _PATRON_VERSION.finditer(texto or ""):
        major = coincidencia.group("major_v") or coincidencia.group("major_text")
        minor = coincidencia.group("minor_v") or coincidencia.group("minor_text")
        if major is not None:
            version = f"V{int(major)}.{int(minor)}"
        else:
            major = coincidencia.group("major_corta") or coincidencia.group("major_texto_corta")
            version = _resolver_version_mayor(int(major))
        if version not in encontradas:
            encontradas.append(version)
    return encontradas


def validar_version_seleccionada(version: str) -> AclaracionVersion | None:
    """La versión del selector debe ser una de las documentadas."""
    version = (version or "").strip()
    opciones = ", ".join(ENGINE_VERSIONS)
    if version in ENGINE_VERSIONS:
        return None
    if version:
        return AclaracionVersion(
            "engine_version",
            f"No reconozco la versión «{version}». ¿Me dices cuál tienes? Elige una de estas: {opciones}.",
            f"Versión «{version}» no documentada",
        )
    return AclaracionVersion(
        "engine_version",
        f"Antes de responderte necesito saber qué versión del motor tienes ({opciones}). "
        "Elígela en el selector de motor.",
        "Falta la versión del motor",
    )


def comprobar_coherencia(mensaje: str, version_seleccionada: str) -> AclaracionVersion | None:
    """Detecta si la pregunta contradice la versión del selector o compara varias versiones."""
    seleccionada = (version_seleccionada or "").strip().upper()
    versiones: list[str] = []
    for version in extraer_versiones_mencionadas(mensaje):
        # "v1" con V1.1 seleccionada es coherente: se refiere a la seleccionada.
        if version.endswith(_SUFIJO_FAMILIA) and seleccionada in _candidatas_familia(version):
            version = seleccionada
        if version not in versiones:
            versiones.append(version)
    if not versiones:
        return None

    if len(versiones) > 1:
        # Si una de ellas es la seleccionada se responde con la documentación de esa versión,
        # que incluye los boletines que explican los cambios entre versiones.
        if seleccionada in versiones:
            return None
        lista = ", ".join(versiones)
        return AclaracionVersion(
            "version_comparison",
            f"Tu pregunta menciona varias versiones ({lista}) y ninguna es la seleccionada ({seleccionada}). "
            "ThermoDrive responde con la documentación de una sola versión por turno. Selecciona en el "
            f"selector la versión que quieres consultar ({', '.join(ENGINE_VERSIONS)}) y vuelve a preguntar.",
            f"La pregunta menciona {lista} y el selector indica {seleccionada}",
        )

    mencionada = versiones[0]
    if mencionada == seleccionada:
        return None
    if mencionada.endswith(_SUFIJO_FAMILIA):
        mencionada = " o ".join(_candidatas_familia(mencionada))
    if mencionada not in ENGINE_VERSIONS and " o " not in mencionada:
        detalle = (
            f"La versión mencionada ({mencionada}) no está entre las versiones documentadas "
            f"({', '.join(ENGINE_VERSIONS)})."
        )
    else:
        detalle = f"Has seleccionado {seleccionada} en el selector, pero tu pregunta hace referencia a {mencionada}."
    return AclaracionVersion(
        "version_mismatch",
        f"{detalle} Para no mezclar procedimientos o valores de versiones distintas, cambia el selector "
        f"a {mencionada} si esa es la versión que quieres consultar, o reformula la pregunta para {seleccionada}.",
        f"La pregunta menciona {mencionada} y el selector indica {seleccionada}",
    )
