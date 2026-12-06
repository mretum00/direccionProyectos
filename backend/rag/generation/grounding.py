"""Generación fundamentada y validación determinista de las citas.

El modelo devuelve su respuesta junto con citas literales de los fragmentos. El backend
comprueba cada cita contra el texto real del fragmento al que dice pertenecer:

- cita encontrada  -> afirmación respaldada ("supported"); la fuente queda "verified".
- cita no encontrada o fragmento inexistente -> afirmación sin respaldo ("not_found").

Con eso se decide, sin una segunda llamada al LLM:

- ninguna cita válida, o el modelo dice "sin_informacion" -> no se responde (R07);
- menos de la mitad de las citas válidas -> se muestra solo lo respaldado;
- el resto -> se muestra la respuesta, con las afirmaciones no respaldadas señaladas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Literal

from config import settings
from rag.retrieval.context import BloqueContexto
from rag.texto import cita_en_texto, limpiar_salida_llm

from .llm_client import Uso, completar_json
from .prompts import mensajes_respuesta

MAX_CITAS = 8
PROPORCION_MINIMA = 0.5
PATRON_REF = re.compile(r"\[?F(\d+)\]?", re.IGNORECASE)
PATRON_MARCA = re.compile(r"[\[(]F\d+(?:\s*,\s*F?\d+)*[\])]", re.IGNORECASE)

Estado = Literal["respondida", "parcial", "sin_informacion"]


@dataclass(frozen=True)
class Cita:
    afirmacion: str
    ref: str | None          # "F2" si existe en el contexto
    cita: str
    valida: bool


@dataclass
class RespuestaFundamentada:
    estado: Estado
    texto: str
    citas: list[Cita]
    no_encontrados: list[str]
    marcadas: set[str] = field(default_factory=set)   # refs [F#] escritas en el texto
    restringida: bool = False
    uso: Uso = field(default_factory=Uso)

    @property
    def validas(self) -> list[Cita]:
        return [c for c in self.citas if c.valida]

    @property
    def refs_verificadas(self) -> set[str]:
        return {c.ref for c in self.validas if c.ref}

    @property
    def respondida(self) -> bool:
        return self.estado != "sin_informacion" and bool(self.validas)


def generar_respuesta(
    pregunta: str,
    version: str,
    perfil: str,
    contexto: list[BloqueContexto],
    historial: list[dict],
) -> RespuestaFundamentada:
    """Llama al modelo con el contexto y valida su salida."""
    datos, uso = completar_json(
        mensajes_respuesta(pregunta, version, perfil, contexto, historial),
        max_tokens=settings.llm_max_tokens,
    )
    respuesta = validar_salida(datos, contexto)
    respuesta.uso = uso
    return respuesta


def _ref(valor: Any, refs: set[str]) -> str | None:
    coincidencia = PATRON_REF.fullmatch(str(valor or "").strip())
    if not coincidencia:
        return None
    ref = f"F{int(coincidencia.group(1))}"
    return ref if ref in refs else None


def validar_salida(datos: dict[str, Any], contexto: list[BloqueContexto]) -> RespuestaFundamentada:
    """Interpreta el JSON del modelo y comprueba cada cita contra su fragmento."""
    bloques = {b.ref: b for b in contexto}
    estado = datos.get("estado")
    if estado not in ("respondida", "parcial", "sin_informacion"):
        estado = "parcial"
    texto = limpiar_salida_llm(str(datos.get("respuesta") or "")).strip()

    citas: list[Cita] = []
    for item in (datos.get("citas") or [])[:MAX_CITAS]:
        if not isinstance(item, dict):
            continue
        cita = limpiar_salida_llm(str(item.get("cita") or "")).strip()
        afirmacion = limpiar_salida_llm(str(item.get("afirmacion") or "")).strip() or cita
        if not cita:
            continue
        ref = _ref(item.get("ref"), set(bloques))
        valida = ref is not None and cita_en_texto(cita, bloques[ref].texto)
        if not valida:
            # El modelo a veces se equivoca de número: se acepta si la cita está en otro fragmento.
            ref_correcta = next((r for r, b in bloques.items() if cita_en_texto(cita, b.texto)), None)
            if ref_correcta:
                ref, valida = ref_correcta, True
        citas.append(Cita(afirmacion, ref, cita, valida))

    no_encontrados = [
        limpiar_salida_llm(str(d)).strip() for d in (datos.get("datos_no_encontrados") or []) if str(d).strip()
    ]
    marcadas = {
        f"F{int(numero)}" for marca in PATRON_MARCA.finditer(texto) for numero in re.findall(r"\d+", marca.group(0))
    } & set(bloques)

    respuesta = RespuestaFundamentada(estado, texto, citas, no_encontrados, marcadas)
    if not texto:
        respuesta.estado = "sin_informacion"
    elif respuesta.respondida and len(respuesta.validas) / len(citas) < PROPORCION_MINIMA:
        respuesta.texto = _texto_restringido(respuesta.validas, len(citas) - len(respuesta.validas))
        respuesta.restringida = True
    return respuesta


def _texto_restringido(validas: list[Cita], omitidas: int) -> str:
    lineas = [
        "La revisión automática no ha podido respaldar con una cita literal buena parte de la respuesta "
        "generada. Se muestran solo los datos cuya cita se ha encontrado en la documentación:",
        "",
    ]
    for cita in validas:
        lineas.append(f"- {cita.afirmacion} [{cita.ref}]")
        lineas.append(f"  > «{cita.cita}»")
    if omitidas:
        lineas += ["", f"Se han omitido {omitidas} dato(s) sin respaldo literal. Consulta la documentación original."]
    return "\n".join(lineas)


# --- Estructuras del contrato de la API ------------------------------------------------------

def verificacion_afirmaciones(respuesta: RespuestaFundamentada, contexto: list[BloqueContexto]) -> dict[str, Any]:
    """`claim_verification` del contrato: una entrada por cita devuelta por el modelo."""
    ids = {b.ref: b.id for b in contexto}
    afirmaciones = [
        {
            "claim": c.afirmacion,
            "status": "supported" if c.valida else "not_found",
            "source_ids": [ids[c.ref]] if c.ref in ids else [],
            "evidence_excerpt": c.cita if c.valida else None,
        }
        for c in respuesta.citas
    ]
    respaldadas = sum(1 for c in respuesta.citas if c.valida)
    if not afirmaciones:
        estado = "no_claims"
    elif respaldadas == len(afirmaciones):
        estado = "reviewed"
    else:
        estado = "needs_review"
    return {
        "status": estado,
        "claims_total": len(afirmaciones),
        "claims_supported": respaldadas,
        "claims": afirmaciones,
        "answer_restricted": respuesta.restringida,
    }


def suficiencia_evidencia(respuesta: RespuestaFundamentada, contexto: list[BloqueContexto]) -> dict[str, Any]:
    """`evidence_sufficiency` del contrato: datos respaldados y datos no encontrados."""
    ids = {b.ref: b.id for b in contexto}
    items = [
        {"item": c.afirmacion, "status": "supported", "source_ids": [ids[c.ref]], "evidence_excerpt": c.cita}
        for c in respuesta.validas if c.ref in ids
    ]
    items += [{"item": dato, "status": "not_found", "source_ids": [], "evidence_excerpt": None}
              for dato in respuesta.no_encontrados]
    if not respuesta.respondida:
        estado = "insufficient"
    elif respuesta.no_encontrados or respuesta.estado == "parcial":
        estado = "partial"
    else:
        estado = "sufficient"
    return {"status": estado, "requested_items": items, "missing_information": list(respuesta.no_encontrados)}
