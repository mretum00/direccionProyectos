"""Compara consulta original/enriquecida e intención original/enriquecida.

Ejecutar desde la raíz del repositorio:
    py -3 backend/evaluation/evaluar_intencion_enriquecida_r03.py

Requiere la caché creada por preparar_consultas_enriquecidas_r03.py.
No llama a Groq/LLM, no modifica archivos ni escribe en la base de datos.

Escenarios:
  CONTROL: original/original, COMBINADA desactivada.
  C:       original/original, COMBINADA activada con reglas actuales.
  A0:      enriquecida/enriquecida, COMBINADA activada con reglas anteriores.
  A1:      enriquecida/enriquecida, COMBINADA activada con reglas actuales.
  B:       enriquecida/original, COMBINADA activada con reglas actuales.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import services.retrieval as retrieval  # noqa: E402
import services.ranking_combinado as ranking_combinado  # noqa: E402
from db.repositories import RagChunkRepository  # noqa: E402
from services.ranking_operativo import codigos_componente  # noqa: E402
from experimento_reranking_r03 import (  # noqa: E402
    calcular_metricas,
    imprimir_metricas,
    validar_benchmark,
)

BENCHMARK_DEFAULT = Path(__file__).with_name("benchmark_rag_v2_1.json")
CACHE_DEFAULT = Path(__file__).with_name("consultas_enriquecidas_r03_v2_1.json")
_PATRON_CMP_SECCION = re.compile(r"^CMP[-‐‑‒–—−]?(\d{2})$", re.IGNORECASE)
_PATRON_ACCION_ANTERIOR = re.compile(
    r"\b(como|de que manera|pasos|procedimiento|prueba|comprobar|comprueba|"
    r"verificacion|verificar|verifica|realizar|realiza|ejecutar|ejecuta|"
    r"inspeccionar|inspeccion|sustituir|registrar|confirmar|medir|mide|"
    r"probar|revisar|ajustar|regular|purgar|instalar)\b"
)


def extraer_secciones_preferidas_anterior(consulta: str) -> list[str]:
    """Reproduce el detector de secciones que había antes del commit 8ba01c1."""
    texto = ranking_combinado.normalizar(consulta)
    preferidas: list[str] = []
    if re.search(
        r"\b(como|pasos|procedimiento|prueba|comprobar|comprueba|"
        r"verificacion|verificar|realizar|realiza|ejecutar|ejecuta|"
        r"inspeccionar|inspeccion|sustituir|registrar|confirmar)\b",
        texto,
    ):
        preferidas.append("Pasos")
    if re.search(
        r"\b(valor|valores|caudal|caudales|corriente|consumo|presion|"
        r"temperatura|tolerancia|caida|rango|rangos|medida|medidas|"
        r"medicion|mediciones|nominal|nominales)\b",
        texto,
    ):
        preferidas.append("Valores esperados")
    if re.search(
        r"\b(aceptacion|aceptable|aceptar|conforme|conformidad|"
        r"condicion|condiciones|criterio|criterios|cumple|cumplir)\b",
        texto,
    ):
        preferidas.append("Criterios de aceptación")
    return preferidas


def sha256_bytes(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def cargar_datos(benchmark_path: Path, cache_path: Path):
    benchmark_bytes = benchmark_path.read_bytes()
    benchmark = json.loads(benchmark_bytes.decode("utf-8-sig"))
    casos = benchmark.get("casos", [])
    if not isinstance(casos, list) or not casos:
        raise ValueError("El benchmark no contiene una lista 'casos' válida.")

    cache = json.loads(cache_path.read_text(encoding="utf-8-sig"))
    if cache.get("benchmark_sha256") != sha256_bytes(benchmark_bytes):
        raise ValueError(
            "La caché de enriquecimiento no corresponde exactamente a este "
            "benchmark (SHA-256 diferente). Regénérala antes de evaluar."
        )

    por_id = {str(item.get("id")): item for item in cache.get("casos", [])}
    ids_benchmark = [str(caso.get("id")) for caso in casos]
    if len(por_id) != len(cache.get("casos", [])):
        raise ValueError("La caché contiene IDs duplicados.")
    if set(por_id) != set(ids_benchmark):
        faltan = sorted(set(ids_benchmark) - set(por_id))
        sobran = sorted(set(por_id) - set(ids_benchmark))
        raise ValueError(f"IDs incompatibles. Faltan={faltan}; sobran={sobran}")

    consultas: dict[str, dict[str, str]] = {}
    for caso in casos:
        caso_id = str(caso["id"])
        fila = por_id[caso_id]
        original = str(caso["consulta"])
        if fila.get("consulta") != original:
            raise ValueError(
                f"La pregunta original de {caso_id} no coincide con la caché."
            )
        tecnica = fila.get("consulta_tecnica")
        if not isinstance(tecnica, str) or not tecnica.strip():
            raise ValueError(f"Consulta técnica vacía o inválida para {caso_id}.")
        consultas[caso_id] = {"original": original, "tecnica": tecnica}

    return benchmark, casos, consultas, cache


def recuperar_escenario(
    casos: list[dict[str, Any]],
    consultas: dict[str, dict[str, str]],
    *,
    nombre: str,
    tipo_tecnica: str,
    tipo_intencion: str,
    combinada: bool,
    top_k: int,
    reglas_anteriores: bool = False,
) -> tuple[dict[str, list[dict[str, Any]]], float]:
    configuracion_original = retrieval.settings
    extraer_original = ranking_combinado.extraer_secciones_preferidas
    patron_original = ranking_combinado._PATRON_ACCION_PROCEDIMENTAL
    retrieval.settings = replace(
        configuracion_original,
        rag_combined_reranking_enabled=combinada,
    )
    if reglas_anteriores:
        # Escenario histórico controlado: reproduce exactamente los dos
        # disparadores anteriores, sin cambiar el código del repositorio.
        ranking_combinado.extraer_secciones_preferidas = (
            extraer_secciones_preferidas_anterior
        )
        ranking_combinado._PATRON_ACCION_PROCEDIMENTAL = _PATRON_ACCION_ANTERIOR

    resultados_por_caso: dict[str, list[dict[str, Any]]] = {}
    tiempos: list[float] = []
    try:
        for indice, caso in enumerate(casos, start=1):
            caso_id = str(caso["id"])
            par = consultas[caso_id]
            consulta_tecnica = par[tipo_tecnica]
            consulta_intencion = par[tipo_intencion]

            inicio = time.perf_counter()
            resultados = retrieval.buscar_fragmentos(
                consulta_tecnica,
                caso["version"],
                top_k=top_k,
                consulta_intencion=consulta_intencion,
            )
            tiempos.append(time.perf_counter() - inicio)
            resultados_por_caso[caso_id] = resultados
            print(
                f"  {nombre}: {indice}/{len(casos)} {caso_id} "
                f"({len(resultados)} fragmentos)"
            )
    finally:
        retrieval.settings = configuracion_original
        ranking_combinado.extraer_secciones_preferidas = extraer_original
        ranking_combinado._PATRON_ACCION_PROCEDIMENTAL = patron_original

    media = sum(tiempos) / len(tiempos) if tiempos else 0.0
    return resultados_por_caso, media


def codigos_en_resultados(resultados: list[dict[str, Any]]) -> set[str]:
    encontrados: set[str] = set()
    for resultado in resultados:
        seccion = str(resultado.get("seccion") or "").strip()
        match = _PATRON_CMP_SECCION.fullmatch(seccion)
        if match:
            encontrados.add(f"CMP-{match.group(1)}")
    return encontrados


def imprimir_multi_cmp(
    casos: list[dict[str, Any]],
    resultados: dict[str, list[dict[str, Any]]],
    top_k: int,
    nombre: str,
) -> None:
    print(f"\nMULTI-CMP — {nombre}")
    total = completas = 0
    for caso in casos:
        exigidos = codigos_componente(caso.get("consulta", ""))
        if len(exigidos) < 2:
            continue
        total += 1
        recuperados = codigos_en_resultados(resultados.get(str(caso["id"]), [])[:top_k])
        correcta = exigidos.issubset(recuperados)
        completas += int(correcta)
        print(
            f"  {caso['id']}: {'COMPLETA' if correcta else 'INCOMPLETA'} | "
            f"exigidos={','.join(sorted(exigidos))} | "
            f"recuperados={','.join(sorted(recuperados)) or '(ninguno)'}"
        )
    print(f"  Total: {completas}/{total} consultas multi-CMP completas")


def imprimir_delta(
    titulo: str,
    antes: dict[str, Any],
    despues: dict[str, Any],
) -> None:
    print("\n" + "=" * 84)
    print(titulo)
    print("=" * 84)
    total = despues["total"]
    for k in (1, 3, 5):
        delta_doc = 100 * (despues["documento"][k] - antes["documento"][k]) / total
        delta_sec = 100 * (despues["seccion"][k] - antes["seccion"][k]) / total
        print(f"Documento@{k}: {delta_doc:+.1f} puntos porcentuales")
        print(f"Sección@{k}:   {delta_sec:+.1f} puntos porcentuales")
    print(f"MRR sección@5: {despues['mrr'] - antes['mrr']:+.3f}")
    print(
        "Cobertura de secciones: "
        f"{antes['secciones_encontradas']}/{antes['secciones_objetivo']} -> "
        f"{despues['secciones_encontradas']}/{despues['secciones_objetivo']}"
    )
    print(
        "Consultas con cobertura completa: "
        f"{antes['casos_cobertura_completa']}/{total} -> "
        f"{despues['casos_cobertura_completa']}/{total}"
    )
    print(
        "CMP explícitos cubiertos: "
        f"{antes['componentes_encontrados']}/{antes['componentes_exigidos']} -> "
        f"{despues['componentes_encontrados']}/{despues['componentes_exigidos']}"
    )
    print(
        "Consultas sin resultados: "
        f"{antes['sin_resultados']} -> {despues['sin_resultados']}"
    )
    print(f"Fugas de versión: {antes['fugas_version']} -> {despues['fugas_version']}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Evalúa por separado enriquecimiento e intención de R03."
    )
    parser.add_argument("--benchmark", type=Path, default=BENCHMARK_DEFAULT)
    parser.add_argument("--cache", type=Path, default=CACHE_DEFAULT)
    parser.add_argument("--top-k", type=int, default=5)
    args = parser.parse_args()

    if args.top_k < 5:
        parser.error("--top-k debe ser al menos 5 para calcular métricas hasta @5")
    if not args.benchmark.is_file():
        parser.error(f"No se encuentra el benchmark: {args.benchmark}")
    if not args.cache.is_file():
        parser.error(
            f"No se encuentra la caché: {args.cache}. Ejecuta primero "
            "preparar_consultas_enriquecidas_r03.py."
        )

    benchmark, casos, consultas, cache = cargar_datos(args.benchmark, args.cache)
    validar_benchmark(casos)
    fragmentos_bd = RagChunkRepository().list_all()

    enriquecidas = sum(
        item["tecnica"].strip() != item["original"].strip()
        for item in consultas.values()
    )

    escenarios = [
        ("CONTROL — ORIGINAL / ORIGINAL — COMBINADA OFF", "original", "original", False, False),
        ("C — ORIGINAL / ORIGINAL — COMBINADA ON — REGLAS ACTUALES", "original", "original", True, False),
        ("A0 — ENRIQUECIDA / ENRIQUECIDA — REGLAS ANTERIORES", "tecnica", "tecnica", True, True),
        ("A1 — ENRIQUECIDA / ENRIQUECIDA — REGLAS ACTUALES", "tecnica", "tecnica", True, False),
        ("B — ENRIQUECIDA / ORIGINAL — REGLAS ACTUALES", "tecnica", "original", True, False),
    ]

    print("=" * 84)
    print("EVALUACIÓN EXPERIMENTAL R03 — ENRIQUECIMIENTO E INTENCIÓN")
    print("=" * 84)
    print(f"Benchmark: {args.benchmark} | consultas: {len(casos)} | top_k: {args.top_k}")
    print(f"Caché: {args.cache}")
    print(f"Generador de caché: {cache.get('generador', 'desconocido')}")
    print(f"Consultas enriquecidas: {enriquecidas}/{len(casos)}")
    print(f"Base de datos: {retrieval.settings.db_path}")
    print(f"Fragmentos en BD: {len(fragmentos_bd)}")
    print(f"BM25 + RRF: {retrieval.settings.rag_hybrid_retrieval_enabled}")
    print(f"Anclaje operativo: {retrieval.settings.rag_component_anchor_enabled}")
    print("No se llama a Groq/LLM durante esta evaluación.")
    print("No se modifica ningún archivo ni la base de datos.")

    resultados_escenarios: dict[str, dict[str, list[dict[str, Any]]]] = {}
    metricas_escenarios: dict[str, dict[str, Any]] = {}
    tiempos: dict[str, float] = {}

    claves = ["CONTROL", "C", "A0", "A1", "B"]
    for clave, escenario in zip(claves, escenarios):
        nombre, tipo_tecnica, tipo_intencion, combinada, reglas_anteriores = escenario
        print(f"\n--- {nombre} ---")
        resultados, tiempo = recuperar_escenario(
            casos,
            consultas,
            nombre=clave,
            tipo_tecnica=tipo_tecnica,
            tipo_intencion=tipo_intencion,
            combinada=combinada,
            top_k=args.top_k,
            reglas_anteriores=reglas_anteriores,
        )
        metricas = calcular_metricas(casos, resultados, args.top_k)
        resultados_escenarios[clave] = resultados
        metricas_escenarios[clave] = metricas
        tiempos[clave] = tiempo
        imprimir_metricas(nombre, metricas)

    imprimir_delta(
        "EFECTO DE COMBINADA: CONTROL OFF -> C ON",
        metricas_escenarios["CONTROL"],
        metricas_escenarios["C"],
    )
    imprimir_delta(
        "EFECTO DEL CAMBIO DE REGLA: A0 REGLAS ANTERIORES -> A1 ACTUALES",
        metricas_escenarios["A0"],
        metricas_escenarios["A1"],
    )
    imprimir_delta(
        "EFECTO DE SEPARAR INTENCIÓN: A1 ENRIQUECIDA/ENRIQUECIDA -> B ENRIQUECIDA/ORIGINAL",
        metricas_escenarios["A1"],
        metricas_escenarios["B"],
    )
    imprimir_delta(
        "EFECTO TOTAL DE LA CORRECCIÓN: A0 ANTERIOR -> B ACTUAL",
        metricas_escenarios["A0"],
        metricas_escenarios["B"],
    )
    imprimir_delta(
        "EFECTO DEL ENRIQUECIMIENTO EN RECUPERACIÓN: C ORIGINAL -> B ENRIQUECIDA",
        metricas_escenarios["C"],
        metricas_escenarios["B"],
    )

    for clave in ("A0", "A1", "B", "C"):
        imprimir_multi_cmp(
            casos, resultados_escenarios[clave], args.top_k, escenarios[claves.index(clave)][0]
        )

    print("\n" + "=" * 84)
    print("TIEMPO MEDIO POR CONSULTA")
    for clave in claves:
        print(f"{clave}: {tiempos[clave]:.3f} s/consulta")
    print("Evaluación terminada. La configuración original se ha restaurado.")
    print("=" * 84)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
