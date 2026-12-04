"""Metadatos de los documentos que no se pueden deducir del texto de cada fragmento.

Es el único sitio donde se declara a qué versiones aplica cada documento y qué hacer con
los documentos sustituidos. La fuente es el propio documento ("Versiones afectadas" en los
boletines, "Aplicabilidad" en los procedimientos); la ingesta compara estos valores con el
encabezado de cada PDF y avisa si no coinciden.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from config import ENGINE_VERSIONS

# Recopilatorio con todos los documentos juntos: duplicaría los fragmentos.
ARCHIVOS_EXCLUIDOS = {"HTM240_Documentacion_Completa_Alumnos.pdf"}
CARPETA_SUSTITUIDOS = "00_Documentos_sustituidos"
FORMATOS_SOPORTADOS = (".pdf", ".txt", ".md")

# Documentos que NO aplican a todas las versiones.
VERSIONES_POR_DOCUMENTO: dict[str, list[str]] = {
    "HTM240-BOL-001": ["V1.0"],           # "V1.0 (no aplica a V1.1 ni V2.0)"
    "HTM240-BOL-002": ["V1.1", "V2.0"],   # "V1.1 y posteriores (V2.0 incluido)"
    "HTM240-BOL-004": ["V1.0", "V1.1"],   # "V1.0 y V1.1 con relé CMP-25 de lote anterior a 2025-05"
    "HTM240-BOL-005": ["V2.0"],           # "V2.0 (referencia ST-B200)"
    "HTM240-BOL-007": ["V2.0"],           # "Únicamente V2.0 (PTC de 5 kW)"
    "HTM240-PRC-003": ["V1.1", "V2.0"],   # edición 2.0 vigente: "V1.1 y V2.0"
}

# Documentos sustituidos que SE INDEXAN porque siguen siendo la referencia para alguna versión.
# El resto de sustituidos (p. ej. MNT-001 v1.0) es obsoleto para todas y se ignora.
SUSTITUIDOS_INDEXADOS: dict[str, list[str]] = {
    "HTM240-PRC-003": ["V1.0"],           # "Aplicable únicamente, con carácter histórico, a V1.0"
}

# Una edición vigente que también vale para otra versión porque así lo declara la edición
# sustituida. La nota viaja con el contexto que recibe el LLM para esa versión.
EXTENSIONES_VERSION: dict[str, dict[str, str]] = {
    "HTM240-PRC-003": {
        "V1.0": (
            "La edición 1.0 sustituida (única aplicable a V1.0) indica que sus pasos coinciden con "
            "esta edición salvo la corriente nominal, que para V1.0 es 3-5 A a 12 V."
        ),
    },
}

# Tipo de documento (3 letras del código) -> tipo de fuente del contrato de la API.
TIPOS_FUENTE = {
    "DTC": "dtc_catalog",
    "DIC": "glossary",
    "HIS": "historical_case",
    "SEG": "safety_manual",
    "DIA": "decision_tree",
}

PATRON_CODIGO_DOC = re.compile(r"^(HTM240-([A-Z]{3})-\d{3})")


@dataclass(frozen=True)
class FichaDocumento:
    """Metadatos de un archivo antes de leerlo."""

    archivo: str
    codigo: str | None
    tipo: str | None             # "PRC", "DTC", "HIS"...
    sustituido: bool
    versiones: list[str]
    notas_version: dict[str, str]

    @property
    def tipo_fuente(self) -> str:
        return TIPOS_FUENTE.get(self.tipo or "", "manual")


def ficha(archivo: str, sustituido: bool) -> FichaDocumento | None:
    """Metadatos de un archivo, o None si es un sustituido sin vigencia para ninguna versión."""
    coincidencia = PATRON_CODIGO_DOC.match(archivo)
    codigo = coincidencia.group(1) if coincidencia else None
    tipo = coincidencia.group(2) if coincidencia else None

    if sustituido:
        versiones = SUSTITUIDOS_INDEXADOS.get(codigo or "")
        if not versiones:
            return None
        return FichaDocumento(archivo, codigo, tipo, True, list(versiones), {})

    notas = dict(EXTENSIONES_VERSION.get(codigo or "", {}))
    versiones = list(VERSIONES_POR_DOCUMENTO.get(codigo or "", ENGINE_VERSIONS))
    versiones += [v for v in notas if v not in versiones]
    return FichaDocumento(
        archivo, codigo, tipo, False,
        [v for v in ENGINE_VERSIONS if v in versiones],
        notas,
    )
