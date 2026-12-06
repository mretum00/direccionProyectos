"""Flujo completo de una consulta: de la pregunta del usuario a la respuesta con fuentes.

    1. Avisos de seguridad (deterministas; nunca bloquean). El nivel de riesgo (bajo, medio o
       alto, también con reglas fijas) se calcula en cada salida con lo que se sepa hasta ahí.
    2. Comprobaciones previas sin coste: versión del selector, coherencia con la versión
       escrita en la pregunta y, si el mensaje responde a una aclaración, unión con la
       pregunta original.
    3. Análisis de la consulta (1 llamada al LLM): pregunta autónoma + términos técnicos.
    4. Ambigüedad de componente según el catálogo -> aclaración.
    5. Búsqueda en la BD (similitud de vectores + códigos exactos + referencias cruzadas).
    6. Contexto: bloques padre completos, con nota de versión.
    7. Respuesta fundamentada (1 llamada al LLM) y validación determinista de las citas.
    8. Respuesta del contrato + traza para el registro de consultas.

`responder` devuelve el diccionario de la respuesta con una clave extra `trace` que el
router quita antes de enviarla y guarda en el registro.
"""

from __future__ import annotations

import logging
from time import perf_counter
from typing import Any

from config import settings
from rag.generation.grounding import generar_respuesta, suficiencia_evidencia, verificacion_afirmaciones
from rag.query.ambiguity import analizar_componentes, pregunta_tras_aclaracion
from rag.query.analyzer import AnalisisConsulta, analizar_consulta
from rag.query.version import comprobar_coherencia, validar_version_seleccionada
from rag.retrieval.context import construir_contexto
from rag.retrieval.search import buscar
from rag.retrieval.context import BloqueContexto
from rag.retrieval.store import comprobar_base
from rag.riesgo import evaluar_riesgo
from rag.safety import evaluar_alertas_seguridad

from . import responses as r

logger = logging.getLogger(__name__)


class _Cronometro:
    def __init__(self) -> None:
        self.inicio = perf_counter()
        self.marcas: dict[str, int] = {}
        self._ultimo = self.inicio

    def marcar(self, etapa: str) -> None:
        ahora = perf_counter()
        self.marcas[etapa] = round((ahora - self._ultimo) * 1000)
        self._ultimo = ahora


def responder(mensaje: str, version: str, perfil: str, historial: list[dict] | None = None) -> dict[str, Any]:
    historial = historial or []
    version = (version or "").strip()
    # La BD debe existir y haberse generado con el modelo de embeddings actual (si no, 503).
    comprobar_base()
    reloj = _Cronometro()
    traza: dict[str, Any] = {"pipeline": "rag-v2", "tokens": {}}
    alertas = evaluar_alertas_seguridad(mensaje, historial)
    traza["safety_alerts"] = [a["code"] for a in alertas]
    puntos: list[dict[str, Any]] = []
    # El mensaje y sus reformulaciones (tras una aclaración y tras el análisis), para el riesgo.
    preguntas: list[str] = [mensaje]

    def riesgo(citados: list[BloqueContexto] | None = None) -> dict[str, Any]:
        evaluacion = evaluar_riesgo(preguntas, perfil, alertas, citados or []).como_dict()
        traza["risk"] = evaluacion
        return evaluacion

    def aclarar(tipo: r.TipoAclaracion, contenido: str, motivo: str) -> dict[str, Any]:
        puntos.append(r.comprobacion(motivo, "stop"))
        traza.update(outcome="clarification", clarification_kind=tipo, timings_ms=reloj.marcas)
        pasos = [r.paso_comprobaciones(puntos)]
        respuesta = r.nueva_respuesta(contenido, aclaracion=tipo, alertas=alertas, pasos=pasos, riesgo=riesgo())
        return {**respuesta, "trace": traza}

    # 2. Comprobaciones previas -------------------------------------------------------------
    if aclaracion := validar_version_seleccionada(version):
        return aclarar(aclaracion.tipo, aclaracion.mensaje, aclaracion.motivo)
    puntos.append(r.comprobacion(f"Versión del motor seleccionada: {version}", "ok"))

    if aclaracion := comprobar_coherencia(mensaje, version):
        return aclarar(aclaracion.tipo, aclaracion.mensaje, aclaracion.motivo)
    puntos.append(r.comprobacion("La pregunta no contradice la versión seleccionada", "ok"))

    pregunta_completa = pregunta_tras_aclaracion(mensaje, historial)
    respuesta_a_aclaracion = pregunta_completa is not None
    pregunta = pregunta_completa or mensaje
    preguntas.append(pregunta)
    pregunta_original = historial[-2]["content"] if respuesta_a_aclaracion else mensaje
    # Tras una aclaración, la pregunta ya es autónoma: el historial no aporta nada más.
    historial_util = [] if respuesta_a_aclaracion else historial

    # 3-4. Análisis y ambigüedad ------------------------------------------------------------
    deteccion = settings.rag_ambiguity_detection_enabled
    if deteccion and not historial_util:
        # Sin historial se comprueba antes de gastar la llamada de análisis.
        componentes = analizar_componentes(pregunta)
        if componentes.ambiguedad:
            return aclarar("technical", componentes.ambiguedad.mensaje, componentes.ambiguedad.motivo)
    analisis: AnalisisConsulta = analizar_consulta(pregunta, version, historial_util)
    reloj.marcar("analysis")
    traza["tokens"]["analysis"] = analisis.uso.como_dict()
    preguntas.append(analisis.pregunta)
    traza["analysis"] = {"executed": analisis.ejecutado, "error": analisis.error,
                         "standalone_question": analisis.pregunta, "terms": analisis.terminos}

    componentes = analizar_componentes(analisis.pregunta) if deteccion else None
    if componentes and componentes.ambiguedad:
        return aclarar("technical", componentes.ambiguedad.mensaje, componentes.ambiguedad.motivo)
    if not deteccion:
        puntos.append(r.comprobacion("Detección de ambigüedad desactivada", "skipped"))
    elif componentes and componentes.resuelto:
        codigo = componentes.resuelto.codigo
        if codigo not in analisis.terminos:
            analisis.terminos.insert(0, codigo)
        puntos.append(r.comprobacion(f"Componente identificado: {componentes.resuelto.codigo} "
                                     f"({componentes.resuelto.nombre})", "ok"))
    else:
        puntos.append(r.comprobacion("La consulta no presenta ambigüedad de componente", "ok"))

    pasos = [r.paso_comprobaciones(puntos),
             r.paso_consulta(version, perfil, pregunta_original, analisis, mensaje if respuesta_a_aclaracion else None)]

    # 5-6. Búsqueda y contexto --------------------------------------------------------------
    resultados = buscar(analisis.consulta_busqueda, version, settings.rag_top_k)
    contexto = construir_contexto(resultados, version, settings.rag_context_max_chars)
    reloj.marcar("retrieval")
    traza["query"] = analisis.consulta_busqueda
    traza["retrieved"] = [
        {"id": x.fragmento.chunk_id, "score": round(x.score, 4), "exact": x.exacto,
         "reference": x.referencia, "mention": x.mencion}
        for x in resultados
    ]
    traza["context"] = [{"ref": b.ref, "id": b.id, "chars": len(b.texto)} for b in contexto]

    if not contexto:
        pasos.append(r.paso_busqueda(version, contexto, None))
        pasos.append(r.paso_conclusion("insufficient", "No se ha recuperado ningún fragmento de documentación."))
        traza.update(outcome="no_evidence", timings_ms=reloj.marcas)
        return {
            **r.nueva_respuesta(r.texto_sin_evidencia(), alertas=alertas, pasos=pasos, riesgo=riesgo()),
            "trace": traza,
        }

    # 7. Respuesta fundamentada -------------------------------------------------------------
    fundamentada = generar_respuesta(analisis.pregunta, version, perfil, contexto, historial_util)
    reloj.marcar("generation")
    traza["tokens"]["generation"] = fundamentada.uso.como_dict()
    verificacion = verificacion_afirmaciones(fundamentada, contexto)
    suficiencia = suficiencia_evidencia(fundamentada, contexto)
    traza["grounding"] = {
        "model_status": fundamentada.estado,
        "citations": len(fundamentada.citas),
        "valid_citations": len(fundamentada.validas),
        "missing": fundamentada.no_encontrados,
        "restricted": fundamentada.restringida,
    }

    usados = fundamentada.refs_verificadas
    pasos.append(r.paso_busqueda(version, contexto, usados))
    if (cobertura := r.paso_cobertura(suficiencia, contexto)) is not None:
        pasos.append(cobertura)

    # 8. Respuesta ----------------------------------------------------------------------------
    if not fundamentada.respondida:
        motivo = (
            "El modelo indica que los fragmentos recuperados no contienen la información pedida."
            if fundamentada.estado == "sin_informacion"
            else "Ninguna afirmación de la respuesta generada tiene una cita literal en la documentación."
        )
        pasos.append(r.paso_conclusion("insufficient", motivo))
        traza.update(outcome="no_evidence", timings_ms=reloj.marcas)
        return {
            **r.nueva_respuesta(
                r.texto_sin_evidencia(fundamentada.no_encontrados),
                alertas=alertas, verificacion=verificacion, suficiencia=suficiencia,
                documentos=r.contar_documentos(contexto), pasos=pasos, riesgo=riesgo(),
            ),
            "trace": traza,
        }

    completa = (
        not fundamentada.restringida
        and not fundamentada.no_encontrados
        and fundamentada.estado == "respondida"
        and len(fundamentada.validas) == len(fundamentada.citas)
    )
    evidencia = "high" if completa else "medium"
    documentos_citados = len({b.documento.doc_id for b in contexto if b.ref in usados})
    detalle = (
        f"{len(fundamentada.validas)} de {len(fundamentada.citas)} afirmaciones con cita literal validada, "
        f"de {documentos_citados} documento(s)."
    )
    if fundamentada.no_encontrados:
        detalle += f" {len(fundamentada.no_encontrados)} dato(s) pedidos no constan en la documentación."
    pasos.append(r.paso_conclusion(evidencia, detalle))
    traza.update(outcome="answered", evidence=evidencia, timings_ms=reloj.marcas)
    return {
        **r.nueva_respuesta(
            fundamentada.texto,
            evidencia=evidencia,
            fuentes=r.construir_fuentes(contexto, version, fundamentada),
            documentos=r.contar_documentos(contexto),
            alertas=alertas,
            verificacion=verificacion,
            suficiencia=suficiencia,
            pasos=pasos,
            riesgo=riesgo([b for b in contexto if b.ref in usados]),
        ),
        "trace": traza,
    }
