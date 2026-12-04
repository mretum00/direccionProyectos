"""Respuestas del asistente en el formato del contrato de la API (ChatResponse sin `conversation`).

Todas salen de `nueva_respuesta`, así que siempre tienen los mismos campos. Tres tipos:

- aclaración: falta un dato (versión, componente...). No se busca ni se llama al LLM.
- sin evidencia: la documentación no permite responder con fiabilidad.
- respuesta fundamentada: texto del LLM con fuentes cuyas citas se han validado.

Aquí se construyen también los "pasos" que el chat muestra: qué se ha comprobado, cómo se
ha preparado la consulta, qué fragmentos se han recuperado y cuáles se han citado.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Literal

from config import settings
from rag.generation.grounding import RespuestaFundamentada
from rag.query.analyzer import AnalisisConsulta
from rag.retrieval.context import BloqueContexto

TipoAclaracion = Literal["engine_version", "technical", "version_mismatch", "version_comparison"]
PERFILES = {"user": "Conductor", "mechanic": "Técnico de mantenimiento"}

def verificacion_no_ejecutada() -> dict[str, Any]:
    return {"status": "not_run", "claims_total": 0, "claims_supported": 0, "claims": [], "answer_restricted": False}


def suficiencia_no_ejecutada() -> dict[str, Any]:
    return {"status": "not_run", "requested_items": [], "missing_information": []}


def nueva_respuesta(
    contenido: str,
    *,
    evidencia: str = "insufficient",
    aclaracion: TipoAclaracion | None = None,
    fuentes: list[dict] | None = None,
    documentos: int = 0,
    alertas: list[dict] | None = None,
    verificacion: dict | None = None,
    suficiencia: dict | None = None,
    pasos: list[dict] | None = None,
    riesgo: dict | None = None,
) -> dict[str, Any]:
    respuesta: dict[str, Any] = {
        "message": {"id": str(uuid.uuid4()), "role": "assistant", "content": contenido},
        "evidence_status": evidencia,
        "needs_clarification": aclaracion is not None,
        "sources": fuentes or [],
        "documents_consulted": documentos,
        "safety_alerts": alertas or [],
        "claim_verification": verificacion or verificacion_no_ejecutada(),
        "evidence_sufficiency": suficiencia or suficiencia_no_ejecutada(),
        "steps": pasos or [],
    }
    if riesgo is not None:
        respuesta["risk_assessment"] = riesgo
    if aclaracion is not None:
        respuesta["clarification_kind"] = aclaracion
    return respuesta


# --- Pasos ----------------------------------------------------------------------------------

def comprobacion(texto: str, estado: Literal["ok", "stop", "skipped"]) -> dict[str, Any]:
    return {"text": texto, "status": estado}


def paso_comprobaciones(puntos: list[dict[str, Any]]) -> dict[str, Any]:
    detenida = any(p["status"] == "stop" for p in puntos)
    return {
        "kind": "checks",
        "title": "Comprobaciones previas: falta un dato" if detenida else "Comprobaciones previas superadas",
        "detail": (
            "La consulta se detuvo antes de buscar en la documentación para pedirte una aclaración."
            if detenida else "Antes de buscar se comprueba que la consulta es coherente y concreta."
        ),
        "points": puntos,
    }


def paso_consulta(
    version: str,
    perfil: str,
    pregunta_original: str,
    analisis: AnalisisConsulta,
    aclaracion: str | None,
    fecha: datetime | None = None,
) -> dict[str, Any]:
    """Cómo se ha preparado la consulta: pregunta original, aclaración, reformulación y términos.

    Si el mensaje respondía a una aclaración, `pregunta_original` es la pregunta que la originó,
    `aclaracion` la respuesta del usuario y `analisis.original` la unión de ambas.
    """
    fecha = (fecha or datetime.now().astimezone()).astimezone()
    etapas: list[dict[str, Any]] = [{"label": "Pregunta original", "text": pregunta_original}]
    if aclaracion:
        etapas.append({"label": "Aclaración aplicada", "text": aclaracion,
                       "note": "Tu respuesta a la aclaración anterior."})
        etapas.append({"label": "Pregunta completa", "text": analisis.original,
                       "note": "La pregunta original con la opción elegida."})
    if analisis.pregunta != analisis.original:
        etapas.append({"label": "Reformulada con el historial", "text": analisis.pregunta,
                       "note": "Se han resuelto las referencias a mensajes anteriores para que la búsqueda sea autónoma."})
    if analisis.terminos:
        etapas.append({"label": "Consulta técnica para la búsqueda", "text": analisis.consulta_busqueda,
                       "terms": analisis.terminos,
                       "note": "Se usa para recuperar documentación; la respuesta se redacta para tu pregunta."})
    else:
        nota = "No se añadieron términos técnicos adicionales."
        if analisis.error:
            nota = "El análisis automático de la consulta no estaba disponible; se ha buscado con la pregunta tal cual."
        etapas.append({"label": "Consulta utilizada para la búsqueda", "text": analisis.consulta_busqueda, "note": nota})
    return {
        "kind": "query",
        "title": "Preparación de la consulta",
        "detail": (
            f"Versión {version} · Perfil {PERFILES.get(perfil, perfil).lower()} · "
            f"Consulta realizada el {fecha:%d/%m/%Y} a las {fecha:%H:%M:%S}"
        ),
        "stages": etapas,
    }


def paso_busqueda(version: str, contexto: list[BloqueContexto], usados: set[str] | None) -> dict[str, Any]:
    detalle = f"{len(contexto)} bloque(s) de documentación recuperado(s) para {version}"
    if usados is not None:
        detalle += f" · {len(usados)} citado(s) en la respuesta"
    return {
        "kind": "search",
        "title": f"Búsqueda documental de {version}",
        "detail": detalle,
        "fragments": [
            {
                "document": b.documento.code or b.documento.doc_id,
                "source_type": b.documento.source_type,
                "page": b.pagina,
                "section": b.seccion,
                "score": round(b.score, 3),
                "used": usados is not None and b.ref in usados,
                "note": b.nota_version,
            }
            for b in contexto
        ],
    }


def _codigo_documento(source_id: str, contexto: list[BloqueContexto]) -> str:
    bloque = next((b for b in contexto if b.id == source_id), None)
    return (bloque.documento.code or bloque.documento.doc_id) if bloque else source_id


def paso_cobertura(suficiencia: dict[str, Any], contexto: list[BloqueContexto]) -> dict[str, Any] | None:
    items = suficiencia.get("requested_items") or []
    if not items:
        return None
    titulos = {
        "sufficient": "Cobertura documental completa",
        "partial": "Cobertura documental parcial",
        "insufficient": "Datos solicitados no localizados",
    }
    puntos = []
    for item in items:
        if item["status"] == "supported":
            texto = f"Dato respaldado por una cita localizada: {item['item']}"
        else:
            texto = f"Dato no localizado: {item['item']}"
        refs = list(dict.fromkeys(_codigo_documento(s, contexto) for s in item["source_ids"]))
        puntos.append({"text": texto, "refs": refs or None})
    respaldados = sum(1 for i in items if i["status"] == "supported")
    return {
        "kind": "analysis",
        "title": titulos.get(suficiencia["status"], "Comprobación de cobertura documental"),
        "detail": f"{respaldados} dato(s) con una cita literal validada en la documentación; "
                  f"{len(items) - respaldados} no localizado(s).",
        "points": puntos,
    }


def paso_conclusion(evidencia: str, detalle: str) -> dict[str, Any]:
    titulos = {"high": "Evidencia alta", "medium": "Evidencia media", "insufficient": "Evidencia insuficiente"}
    return {"kind": "conclusion", "evidence": evidencia, "title": titulos[evidencia], "detail": detalle}


# --- Respuestas -----------------------------------------------------------------------------

def _extracto(texto: str, limite: int) -> str:
    """Recorte del bloque para la ficha de la fuente, empezando en una frase completa."""
    empieza_bien = texto[:1].isupper() or texto[:1] in "•–" or re.match(r"\d+(\.\d+)*[.)]?\s+[A-ZÁÉÍÓÚ]", texto)
    if texto and not empieza_bien:
        cortes = [p for p in (texto.find("• "), texto.find(". ")) if 0 <= p < 200]
        texto = texto[min(cortes):].lstrip(". ") if cortes else "…" + texto
    return texto[:limite] + "..." if len(texto) > limite else texto


def _extracto_con_cita(bloque: BloqueContexto, citas: list[str], limite: int) -> str:
    """Si hay una cita validada, el extracto se centra en ella (es lo que respalda la respuesta)."""
    if not citas or len(bloque.texto) <= limite:
        return _extracto(bloque.texto, limite)
    inicio = bloque.texto.find(citas[0][:40])
    if inicio <= 0:
        return _extracto(bloque.texto, limite)
    desde = max(bloque.texto.rfind("• ", 0, inicio), bloque.texto.rfind(". ", 0, inicio) + 2, 0)
    trozo = bloque.texto[desde:desde + limite]
    return "…" + trozo + ("..." if desde + limite < len(bloque.texto) else "")


def construir_fuentes(
    contexto: list[BloqueContexto], version: str, respuesta: RespuestaFundamentada
) -> list[dict[str, Any]]:
    verificadas = respuesta.refs_verificadas
    fuentes = []
    for bloque in contexto:
        if bloque.ref in verificadas:
            estado = "verified"
        elif bloque.ref in respuesta.marcadas:
            estado = "cited"
        else:
            estado = "retrieved"
        citas = [c.cita for c in respuesta.validas if c.ref == bloque.ref]
        seccion = " · ".join(p for p in (bloque.documento.code, bloque.seccion) if p)
        fuentes.append({
            "id": bloque.id,
            "document": bloque.documento.doc_id,
            "source_type": bloque.documento.source_type,
            "section": seccion or None,
            "page": bloque.pagina,
            "engine_version": ", ".join(bloque.documento.versions) or version,
            "excerpt": _extracto_con_cita(bloque, citas, settings.source_excerpt_chars),
            "citation_status": estado,
        })
    orden = {"verified": 0, "cited": 1, "retrieved": 2}
    return sorted(fuentes, key=lambda f: orden[f["citation_status"]])


def contar_documentos(contexto: list[BloqueContexto]) -> int:
    return len({b.documento.doc_id for b in contexto})


def texto_sin_evidencia(no_encontrados: Sequence[str] = ()) -> str:
    if not no_encontrados:
        return (
            "No hay información suficiente en la documentación para responder a esta consulta. "
            "Se recomienda escalar la incidencia al equipo de soporte."
        )
    lista = "\n".join(f"- {dato}" for dato in no_encontrados)
    return (
        "La documentación disponible no contiene la información necesaria para responder con fiabilidad.\n\n"
        f"Datos no localizados:\n{lista}\n\nSe recomienda escalar la incidencia al equipo de soporte."
    )
