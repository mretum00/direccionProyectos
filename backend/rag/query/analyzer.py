"""Análisis de la consulta con una llamada al LLM: pregunta autónoma + términos de búsqueda.

- Resuelve las preguntas de seguimiento ("¿y cómo lo compruebo?") con el historial.
- Traduce el lenguaje coloquial a términos técnicos con ayuda del glosario indexado: se
  buscan las entradas del glosario más parecidas a la pregunta y se le pasan al modelo.
- Los códigos que proponga el modelo se descartan si no aparecen en la pregunta, el
  historial o el glosario (no puede introducir códigos inventados en la búsqueda).

Si el análisis está desactivado o falla, se busca con la pregunta original: el sistema
sigue funcionando, solo que sin esta ayuda.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from config import settings
from rag.generation.llm_client import LLMServiceError, Uso, completar_json
from rag.generation.prompts import mensajes_analisis
from rag.retrieval.search import buscar
from rag.texto import codigos

logger = logging.getLogger(__name__)

ENTRADAS_GLOSARIO = 4
MAX_TERMINOS = 5
MAX_TOKENS_ANALISIS = 700


@dataclass
class AnalisisConsulta:
    original: str
    pregunta: str                       # autónoma (igual a la original si no hacía falta cambiarla)
    terminos: list[str] = field(default_factory=list)
    ejecutado: bool = False
    error: str | None = None
    uso: Uso = field(default_factory=Uso)

    @property
    def consulta_busqueda(self) -> str:
        """Texto con el que se busca: la pregunta autónoma más los términos técnicos."""
        extra = [t for t in self.terminos if t.lower() not in self.pregunta.lower()]
        return f"{self.pregunta} {' '.join(extra)}".strip()


def analizar_consulta(pregunta: str, version: str, historial: list[dict]) -> AnalisisConsulta:
    if not settings.rag_query_analysis_enabled:
        return AnalisisConsulta(pregunta, pregunta)

    # Las entradas del glosario más parecidas ayudan al LLM a reconocer los términos técnicos.
    glosario = [r.fragmento.text for r in buscar(pregunta, version, ENTRADAS_GLOSARIO, tipos={"DIC"})]
    try:
        datos, uso = completar_json(
            mensajes_analisis(pregunta, historial, glosario),
            max_tokens=MAX_TOKENS_ANALISIS, esfuerzo="low", temperatura=0.0,
        )
    except LLMServiceError as exc:
        logger.warning("Análisis de la consulta no disponible (%s); se busca con la pregunta original", exc.code)
        return AnalisisConsulta(pregunta, pregunta, error=exc.code)

    autonoma = datos.get("pregunta_autonoma")
    autonoma = autonoma.strip() if isinstance(autonoma, str) and autonoma.strip() else pregunta
    # Sin historial no hay nada que resolver: la pregunta del usuario se conserva literal.
    if not historial:
        autonoma = pregunta

    permitidos = codigos(" ".join([pregunta, *(str(m.get("content", "")) for m in historial), *glosario]))
    terminos: list[str] = []
    for termino in datos.get("terminos_busqueda") or []:
        if not isinstance(termino, str) or not termino.strip():
            continue
        termino = termino.strip()
        if codigos(termino) - permitidos:
            continue
        if termino.lower() not in (t.lower() for t in terminos):
            terminos.append(termino)
    return AnalisisConsulta(pregunta, autonoma, terminos[:MAX_TERMINOS], ejecutado=True, uso=uso)
