"""Audita qué entradas del glosario alimentan el enriquecimiento R03.

Ejecutar desde la raíz del repositorio:
    py -3 backend/evaluation/auditar_glosario_enriquecimiento_r03.py

Reutiliza la caché R03 y el recuperador real del glosario. No llama a Groq,
no cambia el código de producción y no escribe en la base de datos. Guarda
un informe UTF-8 para evitar problemas de codificación en PowerShell.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import settings  # noqa: E402
from services.embeddings import embedding_normalizado  # noqa: E402
from services.retrieval import cargar_fragmentos  # noqa: E402

CACHE_DEFAULT = Path(__file__).with_name("consultas_enriquecidas_r03_v2_1.json")
OUTPUT_DEFAULT = Path(__file__).with_name("auditoria_glosario_r03.json")
IDS_DEFAULT = (
    "BOL-002-CORRIENTE-BOMBA",
    "PRC-001-NIVEL",
    "PRC-003-FLUJO-BAJO",
    "PRC-004-VALIDACION-CIR02",
    "PRC-005-ELECTROVENTILADOR",
)


def load_cache(path: Path) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    if not path.is_file():
        raise FileNotFoundError(f"No se encuentra la caché: {path}")
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    cases = payload.get("casos")
    if not isinstance(cases, list):
        raise ValueError("La caché no contiene una lista 'casos'.")
    indexed = {str(case.get("id")): case for case in cases if case.get("id")}
    return payload, indexed


def audit_case(
    case: dict[str, Any],
    dictionary_chunks: list[dict[str, Any]],
    threshold: float,
    top_k: int,
) -> dict[str, Any]:
    original = str(case.get("consulta") or "")
    technical = str(case.get("consulta_tecnica") or original)
    vector = embedding_normalizado(original)

    scored: list[dict[str, Any]] = []
    for chunk in dictionary_chunks:
        chunk_vector = chunk.get("vector")
        if chunk_vector is None:
            continue
        try:
            score = float(np.dot(chunk_vector, vector))
        except (TypeError, ValueError):
            continue
        scored.append(
            {
                "chunk_id": str(chunk.get("chunk_id") or ""),
                "seccion": chunk.get("seccion"),
                "score": score,
                "texto": str(chunk.get("texto") or ""),
                "seleccionado_por_umbral": score >= threshold,
            }
        )

    scored.sort(key=lambda item: item["score"], reverse=True)
    eligible = [item for item in scored if item["score"] >= threshold]
    selected = eligible[:top_k]
    return {
        "id": str(case.get("id") or ""),
        "enriquecida": bool(case.get("enriquecida")),
        "consulta": original,
        "consulta_tecnica": technical,
        "umbral": threshold,
        "top_k_glosario": top_k,
        "candidatos_superan_umbral": len(eligible),
        "entradas_enviadas_a_groq": selected,
        "vecinos_mas_cercanos": scored[: min(5, len(scored))],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Muestra las entradas del glosario seleccionadas antes de llamar a Groq."
    )
    parser.add_argument("--cache", type=Path, default=CACHE_DEFAULT)
    parser.add_argument("--salida", type=Path, default=OUTPUT_DEFAULT)
    parser.add_argument("--ids", nargs="+", default=list(IDS_DEFAULT))
    args = parser.parse_args()

    _, cases = load_cache(args.cache)
    missing = [case_id for case_id in args.ids if case_id not in cases]
    if missing:
        parser.error("IDs ausentes de la caché: " + ", ".join(missing))

    print("=" * 88)
    print("AUDITORÍA DEL GLOSARIO ANTES DEL ENRIQUECIMIENTO R03")
    print(f"Caché: {args.cache}")
    print(f"Base de datos: {settings.db_path}")
    print(f"Umbral: {settings.rag_dictionary_min_score}")
    print(f"Máximo de entradas enviadas a Groq: {settings.rag_dictionary_top_k}")
    print("Sin llamadas a Groq; sin escrituras en la BD.")
    print("=" * 88)

    fragments = cargar_fragmentos()
    dictionary_chunks = [f for f in fragments if f.get("categoria") == "Dictionary"]
    print(f"Fragmentos Dictionary: {len(dictionary_chunks)}")

    report_cases = []
    for case_id in args.ids:
        report = audit_case(
            cases[case_id],
            dictionary_chunks,
            float(settings.rag_dictionary_min_score),
            int(settings.rag_dictionary_top_k),
        )
        report_cases.append(report)
        print(f"\n--- {case_id} ---")
        print(f"Enriquecida: {report['enriquecida']}")
        print(f"Pregunta: {report['consulta']}")
        print(f"Salida del traductor: {report['consulta_tecnica']}")
        print(f"Candidatos por encima del umbral: {report['candidatos_superan_umbral']}")
        if not report["entradas_enviadas_a_groq"]:
            print("No se habría enviado ninguna entrada del glosario a Groq.")
        else:
            print("Entradas exactas enviadas a Groq (ordenadas por similitud):")
            for index, item in enumerate(report["entradas_enviadas_a_groq"], start=1):
                print(
                    f"  {index}. score={item['score']:.4f} | {item['chunk_id']} | "
                    f"{item['seccion'] or '(sin sección)'}"
                )
                print(f"     {item['texto']}")
        print("Vecinos más cercanos (incluye los que quedan bajo el umbral):")
        for index, item in enumerate(report["vecinos_mas_cercanos"], start=1):
            estado = "ENTRA" if item["seleccionado_por_umbral"] else "FUERA"
            print(f"  {index}. [{estado}] score={item['score']:.4f} | {item['chunk_id']}")
            print(f"     {item['texto']}")

    payload = {
        "cache": args.cache.name,
        "umbral": float(settings.rag_dictionary_min_score),
        "top_k": int(settings.rag_dictionary_top_k),
        "fragmentos_dictionary": len(dictionary_chunks),
        "casos": report_cases,
    }
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("\n" + "=" * 88)
    print(f"Informe UTF-8 guardado: {args.salida}")
    print("Auditoría terminada; no se ha modificado la BD ni el código de producción.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
