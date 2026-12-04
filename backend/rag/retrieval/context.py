"""Del ranking de fragmentos al contexto que recibe el LLM.

Cada fragmento encontrado se sustituye por su bloque "padre" (la entrada completa, el
apartado o el procedimiento entero), sin repetir bloques y respetando un presupuesto de
caracteres. Si un bloque no cabe, se usa solo el fragmento. Cada bloque recibe una
referencia corta [F1], [F2]... que es la que el modelo debe citar.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from . import store
from .search import Resultado
from .store import Documento


@dataclass(frozen=True)
class BloqueContexto:
    ref: str                      # "F1"
    id: str                       # id del bloque (o del fragmento si el bloque no cabía)
    documento: Documento
    seccion: str
    pagina: int | None
    texto: str
    score: float                  # mejor similitud coseno de sus fragmentos
    nota_version: str | None      # p. ej. edición vigente que hereda otra versión


def construir_contexto(
    resultados: list[Resultado],
    version: str,
    presupuesto: int,
) -> list[BloqueContexto]:
    # Dos consultas a la BD: los bloques padre y los documentos de los fragmentos encontrados.
    padres = store.bloques(list(dict.fromkeys(r.fragmento.parent_id for r in resultados)))
    documentos = store.documentos(list(dict.fromkeys(r.fragmento.doc_id for r in resultados)))
    elegidos: dict[str, BloqueContexto] = {}
    usados = 0
    for resultado in resultados:
        fragmento = resultado.fragmento
        clave = fragmento.parent_id
        if clave in elegidos:
            previo = elegidos[clave]
            elegidos[clave] = replace(previo, score=max(previo.score, resultado.score))
            continue
        bloque = padres.get(clave)
        if bloque is not None and usados + len(bloque.text) <= presupuesto:
            texto, id_, seccion, pagina = bloque.text, bloque.parent_id, bloque.section, bloque.page
            if seccion == "Documento completo":
                seccion = fragmento.section
        elif fragmento.chunk_id not in elegidos and (usados + len(fragmento.text) <= presupuesto or not elegidos):
            texto, id_, seccion, pagina = fragmento.text, fragmento.chunk_id, fragmento.section, fragmento.page
            clave = fragmento.chunk_id
        else:
            continue
        documento = documentos[fragmento.doc_id]
        elegidos[clave] = BloqueContexto(
            "", id_, documento, seccion, pagina, texto, resultado.score, documento.version_notes.get(version)
        )
        usados += len(texto)
    # Las referencias se numeran al final, en el orden del ranking.
    return [replace(bloque, ref=f"F{numero}") for numero, bloque in enumerate(elegidos.values(), start=1)]
