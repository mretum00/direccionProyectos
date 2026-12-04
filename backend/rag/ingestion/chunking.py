"""Troceado según el tipo de documento, con fragmentos "hijo" para buscar y "padre" para el LLM.

- Catálogos (CAT, DTC), casos de servicio (HIS) y glosario (DIC): una entrada = un padre.
  Una entrada nunca se parte salvo que supere el máximo de caracteres del modelo.
- Documentos cortos (procedimientos, boletines...): el documento entero es el padre y los hijos
  agrupan apartados consecutivos. Así una pregunta que encuentra "Pasos" recibe también el
  perfil autorizado, los riesgos y las herramientas del mismo procedimiento.
- Manuales largos: cada apartado es un padre; si no cabe en un hijo se divide en ventanas
  con solapamiento, cortando en final de frase.

El texto que se convierte en vector lleva delante el título del documento y la sección, para
que un fragmento del medio de un apartado siga sabiendo de qué habla.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # el backend importa este módulo sin cargar el lector de PDF
    from .loader import DocumentoLeido

# Un fragmento más corto que esto no aporta nada a la búsqueda.
MIN_CARACTERES = 40
TIPOS_POR_ENTRADA = {"CAT", "DTC", "HIS"}


@dataclass
class Padre:
    """Bloque de contexto que recibe el LLM."""

    id: str
    seccion: str
    pagina: int
    texto: str
    versiones: list[str] | None = None


@dataclass
class Hijo:
    """Fragmento que se busca (por similitud de su vector)."""

    id: str
    padre_id: str
    seccion: str
    pagina: int
    texto: str
    versiones: list[str] | None = None


@dataclass
class Troceado:
    padres: list[Padre] = field(default_factory=list)
    hijos: list[Hijo] = field(default_factory=list)


def texto_para_vector(titulo: str, seccion: str, texto: str) -> str:
    """Lo que se convierte en embedding: título + sección + texto."""
    return f"{titulo}\nSección: {seccion}\n{texto}"


def _punto_de_corte(texto: str, inicio: int, fin: int, tamano: int) -> int:
    """Mejor al final de una frase o viñeta; si no, en un espacio."""
    minimo = inicio + int(tamano * 0.6)
    for separador in (". ", " • "):
        punto = texto.rfind(separador, minimo, fin)
        if punto != -1:
            return punto + 1
    espacio = texto.rfind(" ", inicio, fin)
    return espacio if espacio > inicio else fin


def ventanas(texto: str, desde: int, hasta: int, tamano: int, solape: int) -> list[tuple[int, str]]:
    """Trocea texto[desde:hasta] en ventanas de ~`tamano` caracteres: [(inicio, fragmento)]."""
    if tamano <= 0 or not 0 <= solape < tamano:
        raise ValueError("Se necesita tamano > 0 y 0 <= solape < tamano")
    resultado = []
    inicio = desde
    while inicio < hasta:
        fin = min(inicio + tamano, hasta)
        if fin < hasta:
            fin = _punto_de_corte(texto, inicio, fin, tamano)
        bruto = texto[inicio:fin]
        fragmento = bruto.strip()
        if len(fragmento) >= MIN_CARACTERES:
            resultado.append((inicio + len(bruto) - len(bruto.lstrip()), fragmento))
        if fin >= hasta:
            break
        nuevo = fin - solape
        espacio = texto.find(" ", nuevo, fin)
        if espacio != -1:
            nuevo = espacio + 1
        inicio = nuevo if nuevo > inicio else fin
    return resultado


def _tramos(documento: DocumentoLeido) -> list[tuple[int, int, str, list[str] | None]]:
    """(desde, hasta, sección, versiones) de lo anterior al primer apartado y de cada apartado."""
    limites = [a.inicio for a in documento.apartados] + [len(documento.texto)]
    tramos = []
    if not documento.apartados or documento.apartados[0].inicio > 0:
        tramos.append((0, limites[0], "Introducción", None))
    for i, apartado in enumerate(documento.apartados):
        tramos.append((apartado.inicio, limites[i + 1], apartado.etiqueta, apartado.versiones))
    return [t for t in tramos if documento.texto[t[0]:t[1]].strip()]


def _trocear_glosario(documento: DocumentoLeido) -> Troceado:
    """Un padre (y un hijo) por viñeta del diccionario."""
    resultado = Troceado()
    for indice, termino in enumerate(re.finditer(r"•\s*(.*?)(?=\s•|\Z)", documento.texto, re.DOTALL)):
        texto = re.sub(r"\s+", " ", termino.group(1)).strip()
        if len(texto) <= 10:
            continue
        etiqueta = texto.split(":", 1)[0].strip() or f"Término {indice + 1}"
        pagina = documento.pagina_de(termino.start())
        padre_id = f"{documento.ficha.archivo}#T{indice}"
        resultado.padres.append(Padre(padre_id, etiqueta, pagina, texto))
        resultado.hijos.append(Hijo(f"{padre_id}.0", padre_id, etiqueta, pagina, texto))
    return resultado


def trocear(documento: DocumentoLeido, max_hijo: int, solape: int, max_padre_documento: int) -> Troceado:
    """Padres e hijos de un documento según su tipo."""
    if documento.ficha.tipo == "DIC":
        return _trocear_glosario(documento)

    texto = documento.texto
    archivo = documento.ficha.archivo
    tramos = _tramos(documento)
    resultado = Troceado()

    documento_corto = (
        documento.ficha.tipo not in TIPOS_POR_ENTRADA and len(texto) <= max_padre_documento
    )
    if documento_corto:
        # El documento entero es el contexto; los hijos agrupan apartados consecutivos.
        padre_id = f"{archivo}#doc"
        resultado.padres.append(Padre(padre_id, "Documento completo", 1, texto.strip()))
        grupo: list[tuple[int, int, str]] = []

        def cerrar_grupo() -> None:
            if not grupo:
                return
            desde, hasta = grupo[0][0], grupo[-1][1]
            seccion = " / ".join(dict.fromkeys(g[2] for g in grupo))
            for inicio, fragmento in ventanas(texto, desde, hasta, max_hijo, solape):
                resultado.hijos.append(Hijo(
                    f"{padre_id}.{len(resultado.hijos)}", padre_id, seccion,
                    documento.pagina_de(inicio), fragmento,
                ))
            grupo.clear()

        for desde, hasta, seccion, _ in tramos:
            if grupo and hasta - grupo[0][0] > max_hijo:
                cerrar_grupo()
            grupo.append((desde, hasta, seccion))
        cerrar_grupo()
        return resultado

    for numero, (desde, hasta, seccion, versiones) in enumerate(tramos):
        padre_id = f"{archivo}#S{numero}"
        cuerpo = texto[desde:hasta].strip()
        if len(cuerpo) < MIN_CARACTERES:
            continue
        resultado.padres.append(Padre(padre_id, seccion, documento.pagina_de(desde), cuerpo, versiones))
        for orden, (inicio, fragmento) in enumerate(ventanas(texto, desde, hasta, max_hijo, solape)):
            resultado.hijos.append(Hijo(
                f"{padre_id}.{orden}", padre_id, seccion, documento.pagina_de(inicio), fragmento, versiones,
            ))
    return resultado
