"""Evaluación del asistente con la batería de evaluation/datasets/benchmark.json.

Dos modos (ejecutar desde backend/):

    python -m evaluation.run_benchmark --modo recuperacion
        Sin LLM ni coste. Para cada caso "answer" mide si los bloques que recibiría el modelo
        contienen las secciones relevantes (recall de secciones y de documentos). Para los casos
        "clarify" comprueba las aclaraciones deterministas (versión y componente).

    python -m evaluation.run_benchmark --modo completo [--ids A,B] [--categorias ambigua,...] [--pausa 40]
        Pipeline completo con Groq. Comprueba la acción (responder, aclarar o abstenerse), la
        recuperación, las citas validadas, los datos esperados en la respuesta y el consumo de
        tokens. Respeta el límite por minuto de Groq con una pausa entre casos y se detiene si
        se agota el límite diario.

Los resultados se guardan en evaluation/resultados/<modo>_<fecha>.json.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import settings  # noqa: E402
from rag.generation.llm_client import LLMServiceError  # noqa: E402
from rag.query.ambiguity import analizar_componentes  # noqa: E402
from rag.query.version import comprobar_coherencia, validar_version_seleccionada  # noqa: E402
from rag.retrieval.context import BloqueContexto, construir_contexto  # noqa: E402
from rag.retrieval import store  # noqa: E402
from rag.retrieval.search import buscar  # noqa: E402
from rag.texto import normalizar  # noqa: E402

DATASET = Path(__file__).resolve().parent / "datasets" / "benchmark.json"
RESULTADOS = Path(__file__).resolve().parent / "resultados"


def cargar_casos(ids: set[str] | None, categorias: set[str] | None) -> list[dict[str, Any]]:
    casos = json.loads(DATASET.read_text(encoding="utf-8"))["casos"]
    return [
        c for c in casos
        if (not ids or c["id"] in ids) and (not categorias or c["categoria"] in categorias)
    ]


# --- Recuperación -----------------------------------------------------------------------------

def _seccion_cubierta(bloque: BloqueContexto, seccion: str) -> bool:
    """¿El bloque contiene esa sección? Los documentos enteros (#doc) contienen todas."""
    if bloque.id.endswith("#doc"):
        return True
    etiqueta = normalizar(seccion)
    return etiqueta in normalizar(bloque.seccion) or normalizar(bloque.texto).startswith(etiqueta)


def evaluar_recuperacion(caso: dict[str, Any], contexto: list[BloqueContexto]) -> dict[str, Any]:
    esperadas = [(r["documento"], s) for r in caso.get("relevantes", []) for s in (r["secciones"] or [""])]
    documentos = {r["documento"] for r in caso.get("relevantes", [])}
    cubiertas = [
        (doc, s) for doc, s in esperadas
        if any(b.documento.code == doc and (not s or _seccion_cubierta(b, s)) for b in contexto)
    ]
    docs_encontrados = {b.documento.code for b in contexto} & documentos
    return {
        "recall_secciones": round(len(cubiertas) / len(esperadas), 3) if esperadas else None,
        "recall_documentos": round(len(docs_encontrados) / len(documentos), 3) if documentos else None,
        "secciones_no_recuperadas": [f"{d} · {s}" for d, s in esperadas if (d, s) not in cubiertas],
        "contexto": [f"{b.ref} {b.documento.code} · {b.seccion}" for b in contexto],
        "caracteres_contexto": sum(len(b.texto) for b in contexto),
    }


def accion_determinista(caso: dict[str, Any]) -> str | None:
    """La aclaración que el sistema pediría sin llamar al LLM (o None si seguiría adelante)."""
    if aclaracion := validar_version_seleccionada(caso["version"]):
        return aclaracion.tipo
    if aclaracion := comprobar_coherencia(caso["consulta"], caso["version"]):
        return aclaracion.tipo
    if not caso.get("historial") and analizar_componentes(caso["consulta"]).ambiguedad:
        return "technical"
    return None


def modo_recuperacion(casos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    filas = []
    for caso in casos:
        fila: dict[str, Any] = {"id": caso["id"], "categoria": caso["categoria"], "esperado": caso["accion_esperada"]}
        aclaracion = accion_determinista(caso)
        fila["aclaracion_determinista"] = aclaracion
        if caso["accion_esperada"] == "clarify":
            fila["acierto"] = aclaracion is not None
        elif caso["accion_esperada"] == "answer":
            pregunta = caso["consulta"]
            if caso.get("historial"):   # sin el análisis del LLM se busca con la última pregunta del usuario
                pregunta = f"{caso['historial'][-2]['content']} {pregunta}"
            contexto = construir_contexto(
                buscar(pregunta, caso["version"], settings.rag_top_k), caso["version"], settings.rag_context_max_chars
            )
            fila.update(evaluar_recuperacion(caso, contexto))
            fila["acierto"] = aclaracion is None and fila["recall_secciones"] == 1.0
        else:
            fila["acierto"] = None   # abstenerse depende del LLM
        filas.append(fila)
    return filas


# --- Completo ---------------------------------------------------------------------------------

def _accion(respuesta: dict[str, Any]) -> str:
    if respuesta.get("needs_clarification"):
        return "clarify"
    if respuesta.get("evidence_status") == "insufficient" and not respuesta.get("sources"):
        return "abstain"
    return "answer"


def _contexto_de_traza(traza: dict[str, Any], version: str) -> list[BloqueContexto]:
    ids = [item["id"] for item in traza.get("context", [])]
    padres, fragmentos = store.bloques(ids), store.fragmentos(ids)
    origenes = {i: padres.get(i) or fragmentos.get(i) for i in ids}
    documentos = store.documentos([o.doc_id for o in origenes.values() if o is not None])
    bloques = []
    for item in traza.get("context", []):
        origen = origenes.get(item["id"])
        if origen is None:
            continue
        documento = documentos[origen.doc_id]
        bloques.append(BloqueContexto(item["ref"], item["id"], documento, origen.section, origen.page,
                                      origen.text, 0.0, documento.version_notes.get(version)))
    return bloques


def modo_completo(casos: list[dict[str, Any]], pausa: float) -> list[dict[str, Any]]:
    from rag import pipeline

    filas = []
    for numero, caso in enumerate(casos, start=1):
        if numero > 1 and pausa:
            time.sleep(pausa)
        fila: dict[str, Any] = {"id": caso["id"], "categoria": caso["categoria"], "esperado": caso["accion_esperada"]}
        inicio = time.perf_counter()
        try:
            respuesta = pipeline.responder(caso["consulta"], caso["version"], caso["perfil"], caso.get("historial", []))
        except LLMServiceError as exc:
            fila.update(error=exc.code, acierto=False, segundos=round(time.perf_counter() - inicio, 1))
            filas.append(fila)
            print(f"[{numero}/{len(casos)}] {caso['id']}: ERROR {exc.code}", flush=True)
            if exc.code == "rate_limit":
                print("Límite de Groq agotado: se detiene la evaluación.", flush=True)
                break
            continue
        traza = respuesta.pop("trace", {})
        accion = _accion(respuesta)
        tokens = sum(t.get("total_tokens", 0) for t in traza.get("tokens", {}).values())
        fila.update(
            obtenido=accion,
            segundos=round(time.perf_counter() - inicio, 1),
            tokens=tokens,
            evidencia=respuesta.get("evidence_status"),
            aclaracion=respuesta.get("clarification_kind"),
            citas=f"{respuesta['claim_verification']['claims_supported']}/{respuesta['claim_verification']['claims_total']}",
            cobertura=respuesta["evidence_sufficiency"]["status"],
            fuentes_verificadas=sorted({s["id"] for s in respuesta["sources"] if s["citation_status"] == "verified"}),
            alertas=[a["code"] for a in respuesta.get("safety_alerts", [])],
            respuesta=respuesta["message"]["content"],
        )
        acierto = accion == caso["accion_esperada"]
        if caso["accion_esperada"] == "answer" and accion == "answer":
            fila.update(evaluar_recuperacion(caso, _contexto_de_traza(traza, caso["version"])))
            if caso.get("contiene_alguno"):
                texto = normalizar(respuesta["message"]["content"])
                fila["contiene_dato"] = any(normalizar(x) in texto for x in caso["contiene_alguno"])
                acierto = acierto and fila["contiene_dato"]
            if caso.get("cobertura_esperada"):
                acierto = acierto and fila["cobertura"] == caso["cobertura_esperada"]
        fila["acierto"] = acierto
        filas.append(fila)
        print(f"[{numero}/{len(casos)}] {caso['id']}: {accion} (esperado {caso['accion_esperada']}) "
              f"{'OK' if acierto else 'FALLO'} · {tokens} tokens · {fila['segundos']} s", flush=True)
    return filas


# --- Resumen ----------------------------------------------------------------------------------

def resumen(filas: list[dict[str, Any]]) -> dict[str, Any]:
    por_categoria: dict[str, list[dict]] = defaultdict(list)
    for fila in filas:
        por_categoria[fila["categoria"]].append(fila)

    def bloque(grupo: list[dict]) -> dict[str, Any]:
        evaluados = [f for f in grupo if f.get("acierto") is not None]
        recalls = [f["recall_secciones"] for f in grupo if f.get("recall_secciones") is not None]
        tokens = [f["tokens"] for f in grupo if f.get("tokens")]
        return {
            "casos": len(grupo),
            "aciertos": sum(1 for f in evaluados if f["acierto"]),
            "evaluados": len(evaluados),
            "recall_secciones_medio": round(sum(recalls) / len(recalls), 3) if recalls else None,
            "tokens_medios": round(sum(tokens) / len(tokens)) if tokens else None,
        }

    return {"total": bloque(filas), "por_categoria": {c: bloque(g) for c, g in sorted(por_categoria.items())}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--modo", choices=["recuperacion", "completo"], default="recuperacion")
    parser.add_argument("--ids", help="Ids separados por comas")
    parser.add_argument("--categorias", help="Categorías separadas por comas")
    parser.add_argument("--pausa", type=float, default=40.0, help="Segundos entre casos en modo completo")
    args = parser.parse_args()

    casos = cargar_casos(
        set(args.ids.split(",")) if args.ids else None,
        set(args.categorias.split(",")) if args.categorias else None,
    )
    filas = modo_recuperacion(casos) if args.modo == "recuperacion" else modo_completo(casos, args.pausa)
    datos = {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "modo": args.modo,
        "configuracion": {
            "embedding_model": settings.embedding_model, "llm_model": settings.llm_model,
            "top_k": settings.rag_top_k, "context_max_chars": settings.rag_context_max_chars,
            "query_analysis": settings.rag_query_analysis_enabled,
        },
        "resumen": resumen(filas),
        "casos": filas,
    }
    RESULTADOS.mkdir(exist_ok=True)
    destino = RESULTADOS / f"{args.modo}_{datetime.now():%Y%m%d_%H%M%S}.json"
    destino.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nResultados en {destino}")
    print(f"{'categoría':<15}{'casos':>6}{'aciertos':>10}{'recall':>9}{'tokens':>8}")
    for categoria, valores in [("TOTAL", datos["resumen"]["total"]), *datos["resumen"]["por_categoria"].items()]:
        recall = valores["recall_secciones_medio"]
        print(f"{categoria:<15}{valores['casos']:>6}{valores['aciertos']:>5}/{valores['evaluados']:<4}"
              f"{recall if recall is not None else '-':>9}{valores['tokens_medios'] or '-':>8}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
