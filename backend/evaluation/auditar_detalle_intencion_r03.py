"""Audita a nivel de consulta los escenarios del experimento R03.

Ejecutar desde la raíz del repositorio:
    py -3 backend/evaluation/auditar_detalle_intencion_r03.py

Reutiliza la caché ya generada. No llama a Groq, no modifica la BD ni los
archivos de evaluación. Muestra los primeros resultados relevantes por caso,
los cambios de rango entre variantes y las secciones Pasos fuera de las
etiquetas objetivo del benchmark.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
EVALUATION_DIR = ROOT / "backend" / "evaluation"
for path in (BACKEND_DIR, EVALUATION_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from evaluar_intencion_enriquecida_r03 import (  # noqa: E402
    BENCHMARK_DEFAULT,
    CACHE_DEFAULT,
    cargar_datos,
    recuperar_escenario,
)
from experimento_reranking_r03 import (  # noqa: E402
    coincide_seccion,
    documento_de,
    normalizar_seccion,
    validar_benchmark,
)


def rango_seccion(caso: dict[str, Any], resultados: list[dict[str, Any]]) -> int | None:
    for posicion, resultado in enumerate(resultados, start=1):
        if coincide_seccion(resultado, caso.get("relevantes", [])):
            return posicion
    return None


def mostrar_top(caso: dict[str, Any], resultados: list[dict[str, Any]], nombre: str) -> None:
    print(f"\n  {nombre}: primer acierto de sección = {rango_seccion(caso, resultados)}")
    for posicion, resultado in enumerate(resultados[:5], start=1):
        documento = documento_de(str(resultado.get("chunk_id") or ""))
        seccion = str(resultado.get("seccion") or "(sin sección)")
        marca = "OBJETIVO" if coincide_seccion(resultado, caso.get("relevantes", [])) else "NO ANOTADO"
        print(f"    {posicion}. [{marca}] {documento} | {seccion}")


def pasos_no_anotados(casos: list[dict[str, Any]], resultados_por_caso: dict[str, list[dict[str, Any]]]) -> list[str]:
    encontrados: list[str] = []
    for caso in casos:
        for resultado in resultados_por_caso.get(str(caso["id"]), [])[:5]:
            if normalizar_seccion(resultado.get("seccion")) == "pasos" and not coincide_seccion(resultado, caso.get("relevantes", [])):
                encontrados.append(str(caso["id"]))
                break
    return encontrados


def main() -> int:
    parser = argparse.ArgumentParser(description="Audita diferencias por consulta de R03.")
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK_DEFAULT)
    parser.add_argument("--cache", type=Path, default=CACHE_DEFAULT)
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--caso", default="BOL-002-CORRIENTE-BOMBA", help="ID que se detalla siempre.")
    args = parser.parse_args()

    if args.top_k < 5:
        parser.error("--top-k debe ser al menos 5")
    benchmark, casos, consultas, cache = cargar_datos(args.benchmark, args.cache)
    validar_benchmark(casos)
    caso_objetivo = next((c for c in casos if str(c["id"]) == args.caso), None)
    if caso_objetivo is None:
        parser.error(f"No existe el caso {args.caso!r} en el benchmark")

    escenarios = {
        "A0": ("tecnica", "tecnica", True, True),
        "A1": ("tecnica", "tecnica", True, False),
        "B": ("tecnica", "original", True, False),
        "C": ("original", "original", True, False),
    }
    resultados: dict[str, dict[str, list[dict[str, Any]]]] = {}

    print("=" * 88)
    print("AUDITORÍA POR CONSULTA — R03")
    print(f"Benchmark: {args.benchmark.name} | casos: {len(casos)} | top_k: {args.top_k}")
    print(f"Caché: {args.cache.name} | generador: {cache.get('generador', 'desconocido')}")
    print("Sin llamadas a Groq; sin escrituras en BD.")
    print("=" * 88)

    for nombre, (tipo_tecnica, tipo_intencion, combinada, reglas_anteriores) in escenarios.items():
        print(f"\nEjecutando {nombre}...")
        salida, _ = recuperar_escenario(
            casos,
            consultas,
            nombre=nombre,
            tipo_tecnica=tipo_tecnica,
            tipo_intencion=tipo_intencion,
            combinada=combinada,
            top_k=args.top_k,
            reglas_anteriores=reglas_anteriores,
        )
        resultados[nombre] = salida

    print("\n" + "=" * 88)
    print(f"CASO OBJETIVO: {args.caso}")
    print(f"Consulta: {caso_objetivo['consulta']}")
    fila_cache = next(x for x in cache["casos"] if str(x["id"]) == args.caso)
    print(f"Enriquecida: {fila_cache.get('enriquecida')}")
    print(f"Consulta técnica: {fila_cache.get('consulta_tecnica')}")
    print("Secciones objetivo:")
    for objetivo in caso_objetivo.get("relevantes", []):
        print(f"  {objetivo['documento']}: {', '.join(objetivo.get('secciones', []))}")
    for nombre in escenarios:
        mostrar_top(caso_objetivo, resultados[nombre].get(args.caso, []), nombre)

    print("\n" + "=" * 88)
    print("CASOS CUYO PRIMER ACIERTO DE SECCIÓN CAMBIA ENTRE ESCENARIOS")
    print("ID | A0 | A1 | B | C")
    diferencias = 0
    for caso in casos:
        rangos = {
            nombre: rango_seccion(caso, resultados[nombre].get(str(caso["id"]), []))
            for nombre in escenarios
        }
        if len(set(rangos.values())) > 1:
            diferencias += 1
            print(
                f"{caso['id']} | "
                + " | ".join(str(rangos[n]) if rangos[n] is not None else "—" for n in escenarios)
            )
    print(f"Total de casos con cambio de rango: {diferencias}/{len(casos)}")

    print("\n" + "=" * 88)
    print("PASOS DENTRO DEL TOP-K QUE NO COINCIDEN CON LAS ETIQUETAS OBJETIVO")
    print("(No implica por sí solo que sean irrelevantes; indica que no están anotados como objetivo.)")
    for nombre in escenarios:
        ids = pasos_no_anotados(casos, resultados[nombre])
        print(f"{nombre}: {len(ids)} casos — {', '.join(ids) if ids else '(ninguno)'}")

    print("\nAuditoría terminada. La configuración original del recuperador se ha restaurado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
