"""Normalización de texto compartida por todo el RAG.

Una sola implementación para comparar texto en español (búsqueda léxica, ambigüedad,
seguridad) y para comprobar citas literales. Antes había seis variantes repartidas
por los módulos.
"""

from __future__ import annotations

import re
import unicodedata

# Todas las variantes de guion y signo menos que salen de los PDF o del LLM.
_GUIONES = re.compile(r"[‐-―−﹘﹣－]")
_COMILLAS_DOBLES = re.compile(r"[“”„«»]")
_COMILLAS_SIMPLES = re.compile(r"[‘’‚]")
_ESPACIOS_ESPECIALES = re.compile(r"[   ]")
_ELIPSIS = re.compile(r"\s*(?:\.\.\.|…|\[\s*\.\.\.\s*\]|\(\s*\.\.\.\s*\))\s*")
_TOKEN = re.compile(r"[a-z0-9]+")

# Palabras vacías para la búsqueda léxica y la detección de términos.
PALABRAS_VACIAS = frozenset("""
a al algo algun alguna algunas algunos ante antes como con contra cual cuales cuando de del desde
donde durante e el ella ellas ellos en entre era es esa esas ese eso esos esta estaba estado este
esto estos fue ha hay hasta la las le les lo los mas me mi mis mucho muy no nos o os otra otro
para pero poco por porque que quien se sea ser si sin sobre son su sus te tiene tienen todo tu
tus un una unas uno unos y ya cada cuanto cuanta debe deberia puede pueden qué cómo cuál
""".split())


def unificar_guiones(texto: str) -> str:
    """"HTM‑0142" (guion no separable) -> "HTM-0142"."""
    return _GUIONES.sub("-", texto or "")


def sin_acentos(texto: str) -> str:
    """Minúsculas y sin diacríticos: "Válvula" -> "valvula"."""
    descompuesto = unicodedata.normalize("NFKD", (texto or "").casefold())
    return "".join(c for c in descompuesto if not unicodedata.combining(c))


def normalizar(texto: str) -> str:
    """Forma canónica para comparar: sin acentos, guiones unificados y espacios simples."""
    return " ".join(sin_acentos(unificar_guiones(texto)).split())


def palabras(texto: str) -> str:
    """Solo letras y números, normalizados y separados por un espacio: "¿Sobre-presión?" -> "sobre presion"."""
    return " ".join(_TOKEN.findall(normalizar(texto)))


def tokens(texto: str, *, quitar_vacias: bool = True) -> list[str]:
    """Tokens alfanuméricos normalizados, con plural simple reducido a singular."""
    resultado = []
    for token in _TOKEN.findall(normalizar(texto)):
        if quitar_vacias and token in PALABRAS_VACIAS:
            continue
        resultado.append(singular(token))
    return resultado


def singular(token: str) -> str:
    """Reducción muy simple de plurales: "radiadores" -> "radiador", "bombas" -> "bomba"."""
    if len(token) > 5 and token.endswith("es") and token[-3] not in "aeiou":
        return token[:-2]
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def limpiar_salida_llm(texto: str) -> str:
    """Sustituye guiones y espacios tipográficos del modelo por los normales ("CMP‑02" -> "CMP-02")."""
    texto = re.sub(r"[‐‑]", "-", texto or "")
    return _ESPACIOS_ESPECIALES.sub(" ", texto)


def normalizar_cita(texto: str) -> str:
    """Forma canónica para comparar una cita con el texto de un fragmento."""
    texto = unicodedata.normalize("NFKC", texto or "")
    texto = unificar_guiones(texto)
    texto = _COMILLAS_DOBLES.sub('"', texto)
    texto = _COMILLAS_SIMPLES.sub("'", texto)
    texto = " ".join(sin_acentos(texto).split())
    return texto.strip(" \"'.…")


def cita_en_texto(cita: str, texto: str, *, minimo: int = 12) -> bool:
    """¿Aparece la cita, literalmente (tras normalizar), en el texto?

    Si el modelo abrevia con puntos suspensivos, cada trozo debe aparecer y en orden.
    Las citas demasiado cortas no cuentan como evidencia.
    """
    texto_normalizado = normalizar_cita(texto)
    trozos = [normalizar_cita(trozo) for trozo in _ELIPSIS.split(cita or "")]
    trozos = [trozo for trozo in trozos if trozo]
    if not trozos or sum(len(trozo) for trozo in trozos) < minimo:
        return False
    posicion = 0
    for trozo in trozos:
        encontrado = texto_normalizado.find(trozo, posicion)
        if encontrado < 0:
            return False
        posicion = encontrado + len(trozo)
    return True


# Identificadores técnicos del corpus: componentes, testigos, circuitos, DTC, casos y documentos.
PATRON_CODIGO = re.compile(
    r"(?<![A-Z0-9])(?:HTM240-[A-Z]{3}-\d{3}|HTM-CASO-\d{3}|HTM-TOOL-\d{2}|HTM-\d{4}|CMP-\d{2}|TES-\d{2}|CIR-\d{2})(?![0-9])"
)


def codigos(texto: str) -> set[str]:
    """Códigos técnicos presentes en el texto, normalizados a mayúsculas y guion simple."""
    return set(PATRON_CODIGO.findall(unificar_guiones(texto or "").upper()))
