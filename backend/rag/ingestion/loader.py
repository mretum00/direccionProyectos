"""Lectura y limpieza de los manuales, y detección de su estructura.

1. Lee cada página, quita la cabecera repetida, el número de página, el aviso "uso educativo"
   y los guiones de fin de línea (respetando códigos partidos como "HTM-\\n0142").
2. Une las páginas en un único texto y recuerda dónde empieza cada página y cada apartado
   (apartados numerados, entradas "CMP-01 — ...", "HTM-0142 — ...", casos de servicio y
   encabezados fijos de procedimientos y boletines).
"""

from __future__ import annotations

import bisect
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass, field

import pymupdf

from config import ENGINE_VERSIONS

from .catalog import ARCHIVOS_EXCLUIDOS, CARPETA_SUSTITUIDOS, FORMATOS_SOPORTADOS, FichaDocumento

CABECERA_PAGINA = "ThermoDrive HTM-240 — Documentacion sintetica para uso educativo"
PATRON_AVISO = re.compile(
    r"DOCUMENTACI[OÓ]N SINT[EÉ]TICA PARA USO EDUCATIVO\..*?veh[ií]culos\s+reales\.",
    re.DOTALL,
)

# Prefijos de código: "HTM-\n0142" es un código partido, no una palabra.
PREFIJOS_CODIGO = {
    "HTM", "CMP", "TES", "CIR", "ST", "TOOL",
    "PRC", "BOL", "DIA", "DTC", "CAT", "SEG", "MAN", "OPE", "MNT", "ADV", "ESQ", "HIS", "DIC",
    "POST",
}
PATRON_GUION_FIN_LINEA = re.compile(r"(\w+)-[ \t]*\n[ \t]*(\S)")

PATRON_ENTRADA = re.compile(r"^(CMP-\d{2}|HTM-\d{4}) — ")
PATRON_CASO = re.compile(r"^(HTM-CASO-\d{3}) — [^()]*\((V\d\.\d)")
# Máx. 70 caracteres y sin punto: así no se confunden con los pasos numerados de un procedimiento.
PATRON_APARTADO = re.compile(r"^\d+(?:\.\d+)*\.?\s+[A-ZÁÉÍÓÚ][^.]{2,70}$")
SECCIONES_PRC = {
    "Objetivo", "Aplicabilidad", "Perfil autorizado", "Riesgos", "Equipos de protección individual",
    "Herramientas necesarias", "Condiciones previas", "Pasos", "Valores esperados",
    "Criterios de aceptación", "Acción si el resultado no es correcto", "Verificación final",
    "Documentos relacionados",
}
SECCIONES_BOL = {"Contenido", "Referencias"}

PATRON_TITULO = re.compile(r"^(?:DOCUMENTO SUSTITUIDO — )?(HTM240-[A-Z]{3}-\d{3}) — (.+)$")
PATRON_APLICABLE = re.compile(r"Aplicable a:\s*(?:HTM-240\s*)?(V\d\.\d(?:\s*,\s*V\d\.\d)*)")
PATRON_APLICABILIDAD = re.compile(r"Aplicabilidad\s+(Todas las versiones|V\d\.\d(?:\s*(?:,|y)\s*V\d\.\d)*)")
PATRON_TOTAL = re.compile(r"Total de (?:componentes|códigos|casos|términos):\s*(\d+)")


@dataclass
class Apartado:
    inicio: int
    etiqueta: str
    versiones: list[str] | None = None   # solo los casos de servicio declaran su propia versión


@dataclass
class DocumentoLeido:
    """Un archivo leído, limpio y con su estructura detectada."""

    ficha: FichaDocumento
    titulo: str
    texto: str
    inicios_pagina: list[int]
    apartados: list[Apartado]
    avisos: list[str] = field(default_factory=list)

    @property
    def paginas(self) -> int:
        return len(self.inicios_pagina)

    def pagina_de(self, posicion: int) -> int:
        """Número de página (desde 1) en la que cae una posición del texto."""
        return max(1, bisect.bisect_right(self.inicios_pagina, posicion))


def listar_archivos(base: str) -> Iterator[tuple[str, str, bool]]:
    """Archivos indexables en orden estable: (ruta, nombre, sustituido)."""
    for raiz, carpetas, archivos in os.walk(base):
        carpetas.sort()
        sustituido = CARPETA_SUSTITUIDOS in os.path.relpath(raiz, base).split(os.sep)
        for archivo in sorted(archivos):
            if archivo.lower().endswith(FORMATOS_SOPORTADOS) and archivo not in ARCHIVOS_EXCLUIDOS:
                yield os.path.join(raiz, archivo), archivo, sustituido


def _unir_guion(coincidencia: re.Match[str]) -> str:
    palabra, siguiente = coincidencia.group(1), coincidencia.group(2)
    if siguiente.isdigit() or palabra.upper() in PREFIJOS_CODIGO or any(c.isdigit() for c in palabra):
        return f"{palabra}-{siguiente}"
    return f"{palabra}{siguiente}"


def limpiar_pagina(texto: str) -> list[str]:
    """Líneas limpias de una página."""
    lineas = texto.strip().split("\n")
    if lineas and lineas[0].strip() == CABECERA_PAGINA:
        lineas = lineas[1:]
    if lineas and lineas[-1].strip().isdigit():
        lineas = lineas[:-1]
    texto = PATRON_GUION_FIN_LINEA.sub(_unir_guion, "\n".join(lineas))
    texto = PATRON_AVISO.sub("", texto)
    return [re.sub(r"\s+", " ", linea).strip() for linea in texto.split("\n") if linea.strip()]


def _leer_paginas(ruta: str) -> list[list[str]]:
    if ruta.lower().endswith(".pdf"):
        with pymupdf.open(ruta) as documento:
            return [limpiar_pagina(pagina.get_text("text")) for pagina in documento]
    with open(ruta, encoding="utf-8") as archivo:
        return [limpiar_pagina(archivo.read())]


def _detectar_apartado(linea: str, tipo: str | None) -> Apartado | None:
    """Si la línea abre un apartado, lo devuelve (con inicio provisional 0)."""
    if tipo in ("CAT", "DTC"):
        coincidencia = PATRON_ENTRADA.match(linea)
        return Apartado(0, coincidencia.group(1)) if coincidencia else None
    if tipo == "HIS":
        coincidencia = PATRON_CASO.match(linea)
        return Apartado(0, coincidencia.group(1), [coincidencia.group(2)]) if coincidencia else None
    if tipo == "PRC":
        return Apartado(0, linea) if linea in SECCIONES_PRC else None
    if tipo == "BOL":
        return Apartado(0, linea) if linea in SECCIONES_BOL else None
    if tipo in (None, "DIC"):
        return None
    return Apartado(0, linea[:90]) if PATRON_APARTADO.match(linea) else None


def _versiones_declaradas(cabecera: str) -> set[str] | None:
    coincidencia = PATRON_APLICABLE.search(cabecera) or PATRON_APLICABILIDAD.search(cabecera)
    if not coincidencia:
        return None
    declarado = coincidencia.group(1)
    if declarado.startswith("Todas"):
        return set(ENGINE_VERSIONS)
    return set(re.findall(r"V\d\.\d", declarado))


def leer_documento(ruta: str, ficha: FichaDocumento) -> DocumentoLeido:
    """Lee y limpia un archivo y detecta sus apartados."""
    partes: list[str] = []
    inicios_pagina: list[int] = []
    apartados: list[Apartado] = []
    posicion = 0
    inicio_subsistema: int | None = None

    for lineas in _leer_paginas(ruta):
        inicios_pagina.append(posicion)
        for linea in lineas:
            # En el catálogo DTC, "Subsistema: ..." describe las entradas de DESPUÉS.
            if ficha.tipo == "DTC" and linea.startswith("Subsistema:"):
                inicio_subsistema = posicion
            apartado = _detectar_apartado(linea, ficha.tipo)
            if apartado:
                apartado.inicio = posicion if inicio_subsistema is None else inicio_subsistema
                apartados.append(apartado)
                inicio_subsistema = None
            partes.append(linea)
            posicion += len(linea) + 1   # +1 por el espacio que las separa

    texto = " ".join(partes)
    # El título puede ocupar varias líneas y le sigue "Documento: ... | Versión: ...".
    cabecera = re.split(
        r"\s+(?:Documento:|Código:|Fecha de entrada en vigor|Total de|Estado:)", texto[:400]
    )[0].strip()
    titulo_match = PATRON_TITULO.match(cabecera)
    titulo = f"{titulo_match.group(1)} — {titulo_match.group(2)}" if titulo_match else (ficha.codigo or ficha.archivo)
    if ficha.sustituido:
        titulo += " (edición sustituida)"

    documento = DocumentoLeido(ficha, titulo, texto, inicios_pagina, apartados)

    declaradas = _versiones_declaradas(texto[:900])
    asignadas = set(ficha.versiones) - set(ficha.notas_version)
    if declaradas is not None and not ficha.sustituido and declaradas != asignadas:
        documento.avisos.append(
            f"el encabezado declara {sorted(declaradas)} pero el catálogo asigna {sorted(asignadas)}"
        )
    return documento


def total_declarado(documento: DocumentoLeido) -> int | None:
    """Número de entradas que declara el propio documento ("Total de códigos: 36")."""
    coincidencia = PATRON_TOTAL.search(documento.texto[:900])
    return int(coincidencia.group(1)) if coincidencia else None
