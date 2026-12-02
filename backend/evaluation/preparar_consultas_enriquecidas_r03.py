"""Precalcula una sola vez el enriquecimiento real del benchmark R03.

Ejecutar desde la raíz del repositorio:
    py -3 backend/evaluation/preparar_consultas_enriquecidas_r03.py

Este paso usa services.llm.traducir_consulta(), por lo que puede realizar
llamadas a Groq cuando una consulta tenga términos aplicables en el glosario.
El resultado se guarda en JSON para que las comparaciones posteriores no
vuelvan a llamar al LLM y utilicen exactamente las mismas consultas.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services.llm import traducir_consulta  # noqa: E402

BENCHMARK_DEFAULT = Path(__file__).with_name("benchmark_rag_v2_1.json")
CACHE_DEFAULT = Path(__file__).with_name("consultas_enriquecidas_r03_v2_1.json")


def sha256_bytes(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def normalizar_comparacion(texto: str) -> str:
    return " ".join(texto.split()).casefold()


def cargar_casos(ruta: Path) -> tuple[dict[str, Any], list[dict[str, Any]], str]:
    contenido = ruta.read_bytes()
    benchmark = json.loads(contenido.decode("utf-8-sig"))
    casos = benchmark.get("casos")
    if not isinstance(casos, list) or not casos:
        raise ValueError("El benchmark no contiene una lista 'casos' válida.")

    ids: set[str] = set()
    for caso in casos:
        caso_id = str(caso.get("id") or "").strip()
        consulta = caso.get("consulta")
        if not caso_id or not isinstance(consulta, str) or not consulta.strip():
            raise ValueError(f"Caso no válido en el benchmark: {caso!r}")
        if caso_id in ids:
            raise ValueError(f"ID duplicado en el benchmark: {caso_id}")
        ids.add(caso_id)

    return benchmark, casos, sha256_bytes(contenido)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Precalcula las consultas técnicas reales del benchmark R03."
    )
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK_DEFAULT)
    parser.add_argument("--salida", type=Path, default=CACHE_DEFAULT)
    parser.add_argument(
        "--sobrescribir",
        action="store_true",
        help="Permite regenerar una caché que ya exista.",
    )
    args = parser.parse_args()

    if not args.benchmark.is_file():
        parser.error(f"No se encuentra el benchmark: {args.benchmark}")
    if args.salida.exists() and not args.sobrescribir:
        parser.error(
            f"Ya existe {args.salida}. No se sobrescribe automáticamente; "
            "usa --sobrescribir si deseas regenerarla."
        )

    benchmark, casos, huella_benchmark = cargar_casos(args.benchmark)
    enriquecidos: list[dict[str, str]] = []
    cambios = 0

    print("=" * 84)
    print("PREPARACIÓN DE CONSULTAS ENRIQUECIDAS — R03")
    print("=" * 84)
    print(f"Benchmark: {args.benchmark}")
    print(f"Casos: {len(casos)}")
    print("Método: services.llm.traducir_consulta()")
    print("Aviso: pueden realizarse llamadas a Groq; no se modifica la BD.")

    for indice, caso in enumerate(casos, start=1):
        consulta_original = caso["consulta"]
        consulta_tecnica = traducir_consulta(consulta_original)
        if not isinstance(consulta_tecnica, str) or not consulta_tecnica.strip():
            consulta_tecnica = consulta_original

        cambio = normalizar_comparacion(consulta_tecnica) != normalizar_comparacion(
            consulta_original
        )
        cambios += int(cambio)
        enriquecidos.append(
            {
                "id": str(caso["id"]),
                "consulta": consulta_original,
                "consulta_tecnica": consulta_tecnica,
                "enriquecida": cambio,
            }
        )
        estado = "ENRIQUECIDA" if cambio else "SIN CAMBIOS"
        print(f"{indice:02d}/{len(casos)} {caso['id']}: {estado}")

    payload = {
        "schema_version": 1,
        "benchmark_file": args.benchmark.name,
        "benchmark_sha256": huella_benchmark,
        "generado_utc": datetime.now(timezone.utc).isoformat(),
        "generador": "services.llm.traducir_consulta",
        "casos": enriquecidos,
    }

    args.salida.parent.mkdir(parents=True, exist_ok=True)
    temporal = args.salida.with_suffix(args.salida.suffix + ".tmp")
    temporal.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporal.replace(args.salida)

    print("-" * 84)
    print(f"Consultas realmente enriquecidas: {cambios}/{len(casos)}")
    print(f"Sin cambios/enriquecimiento: {len(casos) - cambios}/{len(casos)}")
    print(f"Caché guardada: {args.salida}")
    print("Las evaluaciones posteriores podrán ejecutarse sin llamadas a Groq.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
