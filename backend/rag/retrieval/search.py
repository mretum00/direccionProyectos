"""Búsqueda de fragmentos: similitud de vectores (e5) en la BD, códigos exactos y referencias.

1. Búsqueda vectorial en la BD de los fragmentos de la versión elegida (los documentos
   sustituidos solo aparecen en sus versiones), con margen para los pasos siguientes.
2. Códigos exactos: si la pregunta nombra un código (HTM-0142, CMP-02, HTM-CASO-012...), la
   entrada de ese código se pide a la BD y va primero; un fragmento que solo lo menciona sube
   un poco.
3. Referencias cruzadas: si esa entrada remite a un procedimiento o boletín ("Procedimiento
   recomendado: HTM240-PRC-005"), el mejor fragmento de ese documento va justo detrás. Así una
   pregunta de dos saltos (código -> procedimiento) recibe ambos.
4. Diversidad: como mucho N fragmentos por documento (salvo entradas exactas y referencias).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from config import settings
from rag.embeddings import codificar_consulta
from rag.texto import codigos

from . import store
from .store import Fragmento

PATRON_REFERENCIA = re.compile(r"HTM240-(?:PRC|BOL)-\d{3}")
MAX_REFERENCIAS = 2
# Candidatos que se piden a la BD por cada fragmento que se devuelve: dejan margen para el
# límite por documento sin traer la base entera.
CANDIDATOS_POR_RESULTADO = 4
# Lo que sube un fragmento que menciona un código de la pregunta sin ser su entrada.
BONUS_MENCION = 0.02


@dataclass(frozen=True)
class Resultado:
    fragmento: Fragmento
    score: float              # similitud coseno con la consulta (se muestra en la interfaz)
    exacto: bool              # el fragmento es la entrada del código que nombra la pregunta
    referencia: bool = False  # documento al que remite una entrada exacta
    mencion: bool = False     # el fragmento menciona un código de la pregunta

    @property
    def prioridad(self) -> float:
        return self.score + (BONUS_MENCION if self.mencion else 0.0)


def buscar(
    consulta: str,
    version: str,
    top_k: int,
    *,
    tipos: set[str] | None = None,
    excluir_tipos: set[str] | None = None,
) -> list[Resultado]:
    """Los `top_k` fragmentos más relevantes para la consulta en la versión indicada."""
    if top_k <= 0:
        return []
    vector = codificar_consulta(consulta)
    limite = max(top_k * CANDIDATOS_POR_RESULTADO, 20)
    candidatos = {
        fragmento.chunk_id: (fragmento, similitud)
        for fragmento, similitud in store.buscar_por_vector(vector, version, limite, tipos, excluir_tipos)
    }
    codigos_consulta = codigos(consulta)
    if codigos_consulta and tipos is None and not excluir_tipos:
        for fragmento, similitud in store.fragmentos_con_codigo(codigos_consulta, version, vector):
            candidatos[fragmento.chunk_id] = (fragmento, similitud)
    if not candidatos:
        return []

    resultados = [
        Resultado(
            fragmento, similitud,
            exacto=bool(codigos_consulta & codigos(fragmento.section)),
            mencion=bool(codigos_consulta & codigos(fragmento.text)),
        )
        for fragmento, similitud in candidatos.values()
    ]
    resultados.sort(key=lambda r: (r.exacto, r.prioridad), reverse=True)
    resultados = _subir_referencias(resultados, version, vector)

    seleccion: list[Resultado] = []
    por_documento: dict[str, int] = {}
    for resultado in resultados:
        doc = resultado.fragmento.doc_id
        prioritario = resultado.exacto or resultado.referencia
        if not prioritario and por_documento.get(doc, 0) >= settings.rag_max_chunks_per_document:
            continue
        seleccion.append(resultado)
        por_documento[doc] = por_documento.get(doc, 0) + 1
        if len(seleccion) >= top_k:
            break
    return seleccion


def _subir_referencias(resultados: list[Resultado], version: str, vector: np.ndarray) -> list[Resultado]:
    """Coloca tras las entradas exactas el mejor fragmento de cada documento al que remiten."""
    exactos = [r for r in resultados if r.exacto]
    codigos_referidos: list[str] = []
    for resultado in exactos:
        for codigo in PATRON_REFERENCIA.findall(resultado.fragmento.text):
            if codigo not in codigos_referidos:
                codigos_referidos.append(codigo)
    if not codigos_referidos:
        return resultados
    referidos = [
        Resultado(fragmento, similitud, exacto=False, referencia=True)
        for fragmento, similitud in store.mejor_fragmento_de_documentos(
            codigos_referidos[:MAX_REFERENCIAS], version, vector
        )
    ]
    ids_referidos = {r.fragmento.chunk_id for r in referidos}
    resto = [r for r in resultados if not r.exacto and r.fragmento.chunk_id not in ids_referidos]
    return exactos + referidos + resto
