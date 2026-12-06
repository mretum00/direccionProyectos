"""Mide las reglas del nivel de riesgo (rag/riesgo.py) frente a datasets/riesgo.json.

Usa las 74 preguntas de datasets/benchmark.json con su nivel esperado, los casos adicionales
de datasets/riesgo.json (conductores, situaciones en curso, alta tensión) y sus casos de control:
escritos después de ajustar las reglas, se informan aparte como estimación honesta. Solo evalúa las reglas
de la pregunta: no llama al LLM ni busca en la documentación, así que no gasta tokens. Necesita la
BD del RAG, porque las reglas leen de ella la severidad de los DTC, los perfiles de los
procedimientos y los componentes de alta tensión.

    python -m evaluation.evaluar_riesgo

Lo más importante es la fila de los "alto" de la matriz: un caso alto clasificado como bajo es el
error que no debe darse. Sobrestimar (bajo -> medio) es preferible a quedarse corto.
Los resultados se guardan en evaluation/resultados/riesgo_<fecha>.json.
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from rag.riesgo import NOMBRES, evaluar_riesgo  # noqa: E402
from rag.safety import evaluar_alertas_seguridad  # noqa: E402

CARPETA = Path(__file__).resolve().parent
RESULTADOS = CARPETA / "resultados"


def cargar_casos() -> list[dict]:
    riesgo = json.loads((CARPETA / "datasets" / "riesgo.json").read_text(encoding="utf-8"))
    benchmark = json.loads((CARPETA / "datasets" / "benchmark.json").read_text(encoding="utf-8"))["casos"]
    casos = [
        {"id": c["id"], "perfil": c["perfil"], "consulta": c["consulta"],
         "esperado": riesgo["etiquetas_benchmark"][c["id"]], "origen": "benchmark"}
        for c in benchmark
    ]
    for origen, clave in (("adicional", "casos_adicionales"), ("control", "casos_control")):
        casos += [
            {"id": c["id"], "perfil": c["perfil"], "consulta": c["consulta"],
             "esperado": c["riesgo_esperado"], "origen": origen}
            for c in riesgo.get(clave, [])
        ]
    return casos


def evaluar(casos: list[dict]) -> dict:
    """Métricas de todos los casos y, aparte, de los de control (no usados para ajustar las reglas)."""
    filas = [_clasificar(caso) for caso in casos]
    informe = _metricas(filas)
    control = [f for f in filas if f["origen"] == "control"]
    informe["control"] = {k: v for k, v in _metricas(control).items() if k != "casos"} if control else None
    return {"fecha": datetime.now().isoformat(timespec="seconds"), **informe}


def _clasificar(caso: dict) -> dict:
    alertas = evaluar_alertas_seguridad(caso["consulta"])
    resultado = evaluar_riesgo([caso["consulta"]], caso["perfil"], alertas)
    return {**caso, "obtenido": resultado.nombre, "motivos": resultado.como_dict()["reasons"]}


def _metricas(filas: list[dict]) -> dict:
    matriz = {e: {o: 0 for o in NOMBRES} for e in NOMBRES}
    for fila in filas:
        matriz[fila["esperado"]][fila["obtenido"]] += 1

    total = len(filas)
    aciertos = sum(f["esperado"] == f["obtenido"] for f in filas)
    altos = [f for f in filas if f["esperado"] == "alto"]
    orden = {n: i for i, n in enumerate(NOMBRES)}
    return {
        "total": total,
        "aciertos": aciertos,
        "exactitud": round(aciertos / total, 3) if total else 0.0,
        "recall_alto": round(sum(f["obtenido"] == "alto" for f in altos) / len(altos), 3) if altos else None,
        "alto_como_bajo": sum(f["obtenido"] == "bajo" for f in altos),
        "sobrestimados": sum(orden[f["obtenido"]] > orden[f["esperado"]] for f in filas),
        "subestimados": sum(orden[f["obtenido"]] < orden[f["esperado"]] for f in filas),
        "matriz": matriz,
        "casos": filas,
    }


def main() -> int:
    informe = evaluar(cargar_casos())
    print(f"Casos: {informe['total']}  ·  exactitud {informe['exactitud']:.1%}  "
          f"({informe['aciertos']}/{informe['total']})")
    print(f"Recall de 'alto': {informe['recall_alto']:.1%}  ·  altos clasificados como bajo: "
          f"{informe['alto_como_bajo']}")
    print(f"Sobrestimados: {informe['sobrestimados']}  ·  subestimados: {informe['subestimados']}\n")
    print("esperado \\ obtenido   " + "  ".join(f"{n:>5}" for n in NOMBRES))
    for esperado, fila in informe["matriz"].items():
        print(f"{esperado:>20}   " + "  ".join(f"{fila[n]:>5}" for n in NOMBRES))
    if control := informe["control"]:
        print(f"\nControl (casos nuevos, no usados para ajustar): exactitud {control['exactitud']:.1%} "
              f"({control['aciertos']}/{control['total']})  ·  altos como bajo: {control['alto_como_bajo']}")
    fallos = [c for c in informe["casos"] if c["esperado"] != c["obtenido"]]
    if fallos:
        print("\nDiferencias:")
        for c in fallos:
            print(f"  {c['id']:<36} [{c['origen'][:3]}] esperado {c['esperado']:<5} obtenido {c['obtenido']:<5} {c['consulta'][:70]}")
    RESULTADOS.mkdir(exist_ok=True)
    destino = RESULTADOS / f"riesgo_{datetime.now():%Y%m%d_%H%M%S}.json"
    destino.write_text(json.dumps(informe, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nGuardado en {destino.relative_to(CARPETA.parent)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
