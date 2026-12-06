"""Preguntas ambiguas: "la bomba", "el radiador", "el sensor de temperatura"...

En lugar de una lista de casos escritos a mano, los grupos de componentes se deducen del
catálogo (HTM240-CAT-001) que ya está indexado:

1. Cada componente tiene un nombre ("Bomba electrica auxiliar A (circuito bateria)") y un
   circuito. La primera palabra del nombre es su "familia" (bomba, radiador, sensor...).
2. Si la pregunta nombra en singular una familia con varios componentes y no da un código
   CMP, se descartan los componentes que no encajan con el resto de palabras de la pregunta
   ("radiador del motor" -> solo CMP-05; "sensor de temperatura" -> CMP-14/15/16/20).
3. Si siguen quedando varios, se pide aclaración listando las opciones del catálogo.

No es ambigua si la pregunta usa el plural o pide comparar o recorrer todos ("las bombas",
"compara", "cada", "todos"), si habla de la familia en general ("un sensor", "una bomba"),
si da cualquier código técnico, o si nombra un componente único.

La respuesta a una aclaración se resuelve igual: se pasa el detector por la pregunta
original + la respuesta del usuario ("la bomba" + "la del circuito de batería").
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from rag.retrieval import store
from rag.texto import codigos, normalizar, singular, tokens

PATRON_COMPONENTE = re.compile(r"^(CMP-\d{2}) — (.+?) •")
PATRON_CIRCUITO = re.compile(r"Circuito / ubicación funcional: (.+?) •")
# "Bomba electrica auxiliar A": variante de una letra después de una palabra.
PATRON_VARIANTE = re.compile(r"\b(\w+) ([A-Z])\b")
MARCAS_CONJUNTO = {
    "todo", "toda", "todos", "todas", "cada", "compara", "comparar", "comparacion",
    "diferencia", "diferencias", "ambos", "ambas", "cuales", "cuantos", "cuantas", "lista", "listar",
}
# Palabras que no distinguen componentes: en ThermoDrive todos los circuitos son térmicos y
# llevan refrigerante, así que "salto térmico del radiador" no apunta a ningún radiador concreto.
PALABRAS_NEUTRAS = {
    "circuito", "componente", "sistema", "htm", "240", "thermodrive",
    "termico", "termica", "refrigerante", "refrigeracion",
}
# "un sensor", "una bomba", "cualquier radiador": pregunta general sobre la familia.
ARTICULOS_GENERALES = {"un", "una", "cualquier", "algun", "alguna"}


@dataclass(frozen=True)
class Componente:
    codigo: str
    nombre: str
    circuito: str
    familia: str
    palabras: frozenset[str]          # nombre + circuito, normalizadas
    variante: tuple[str, str] | None  # ("auxiliar", "a")

    @property
    def etiqueta(self) -> str:
        """Nombre y, si el nombre no lo dice ya, el circuito."""
        if "(" in self.nombre or not self.circuito:
            return self.nombre
        return f"{self.nombre} ({self.circuito.lower()})"


@dataclass(frozen=True)
class Ambiguedad:
    familia: str
    opciones: tuple[Componente, ...]

    @property
    def mensaje(self) -> str:
        lineas = "\n".join(f"- **{c.codigo}**: {c.nombre} ({c.circuito.lower()})" for c in self.opciones)
        return (
            f"La documentación describe {len(self.opciones)} componentes que encajan con «{self.familia}». "
            f"¿A cuál te refieres?\n\n{lineas}\n\n"
            "Puedes responder con el código (por ejemplo, "
            f"{self.opciones[0].codigo}) o con el nombre del componente."
        )

    @property
    def motivo(self) -> str:
        return f"«{self.familia}» puede ser {', '.join(c.codigo for c in self.opciones)}"


@lru_cache(maxsize=4)
def _componentes(textos: tuple[str, ...]) -> tuple[Componente, ...]:
    """Interpreta las entradas del catálogo; mientras el catálogo no cambie se reutiliza."""
    componentes = []
    for texto in textos:
        entrada = PATRON_COMPONENTE.match(texto)
        if not entrada:
            continue
        codigo, nombre = entrada.groups()
        circuito_match = PATRON_CIRCUITO.search(texto)
        circuito = circuito_match.group(1).strip() if circuito_match else ""
        palabras = tokens(f"{nombre} {circuito}")
        if not palabras:
            continue
        variante = PATRON_VARIANTE.search(nombre)
        componentes.append(Componente(
            codigo, nombre, circuito, palabras[0], frozenset(palabras),
            (singular(normalizar(variante.group(1))), variante.group(2).lower()) if variante else None,
        ))
    return tuple(componentes)


@dataclass(frozen=True)
class AnalisisComponentes:
    ambiguedad: Ambiguedad | None = None
    resuelto: Componente | None = None   # familia con varios miembros reducida a uno


def analizar_componentes(pregunta: str) -> AnalisisComponentes:
    """Busca en la pregunta una familia de componentes y si queda ambigua o resuelta."""
    if codigos(pregunta):
        return AnalisisComponentes()
    # Una consulta a la BD; la interpretación se reutiliza mientras el catálogo no cambie.
    componentes = _componentes(tuple(bloque.text for _, bloque in store.entradas_de_tipo("CAT")))
    texto = normalizar(pregunta)
    palabras_brutas = re.findall(r"[a-z0-9]+", texto)
    if MARCAS_CONJUNTO & set(palabras_brutas):
        return AnalisisComponentes()
    palabras = set(tokens(pregunta)) - PALABRAS_NEUTRAS

    familias = {c.familia for c in componentes}
    for palabra in palabras_brutas:
        familia = singular(palabra)
        if familia not in familias:
            continue
        if palabra != familia:          # plural: pregunta por todos los de la familia
            return AnalisisComponentes()
        posicion = palabras_brutas.index(palabra)
        if posicion and palabras_brutas[posicion - 1] in ARTICULOS_GENERALES:
            return AnalisisComponentes()
        grupo = [c for c in componentes if c.familia == familia]
        if len(grupo) < 2:
            return AnalisisComponentes()
        candidatos = _filtrar(grupo, palabras - {familia}, texto)
        if len(candidatos) > 1:
            return AnalisisComponentes(ambiguedad=Ambiguedad(familia, tuple(candidatos)))
        return AnalisisComponentes(resuelto=candidatos[0])
    return AnalisisComponentes()


def _filtrar(grupo: list[Componente], palabras: set[str], texto: str) -> list[Componente]:
    """Los componentes del grupo que mejor encajan con las palabras de la pregunta.

    Solo cuentan las palabras que distinguen a unos componentes de otros (las que no
    aparecen en todos). Una variante de letra ("auxiliar A") cuenta doble.
    """
    comunes = frozenset.intersection(*(c.palabras for c in grupo))
    puntos: dict[str, int] = {}
    for componente in grupo:
        distintivas = componente.palabras - comunes
        total = len(palabras & distintivas)
        if componente.variante and re.search(rf"\b{componente.variante[0]}\w* {componente.variante[1]}\b", texto):
            total += 2
        puntos[componente.codigo] = total
    mejor = max(puntos.values())
    if mejor == 0:
        return grupo
    return [c for c in grupo if puntos[c.codigo] == mejor]


def pregunta_tras_aclaracion(mensaje: str, historial: list[dict]) -> str | None:
    """Si el usuario responde a una aclaración técnica, devuelve la pregunta completa.

    Une la pregunta que originó la aclaración con la respuesta ("¿Qué caudal da la bomba?"
    + "la del circuito de batería"). Si el mensaje es una pregunta nueva, devuelve None.
    """
    if not historial or historial[-1].get("role") != "assistant":
        return None
    if historial[-1].get("clarification_kind") != "technical" or len(historial) < 2:
        return None
    original = historial[-2]
    if original.get("role") != "user":
        return None
    texto = mensaje.strip()
    # Una pregunta larga con signo de interrogación es una consulta nueva, no una respuesta.
    if ("?" in texto or "¿" in texto) and len(texto.split()) > 6:
        return None
    return f"{original['content'].strip()} ({texto})"
