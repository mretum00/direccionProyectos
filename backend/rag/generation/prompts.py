"""Los dos prompts del sistema: análisis de la consulta y respuesta fundamentada.

Son genéricos: no mencionan casos, códigos ni preguntas concretas de la documentación.
Todo lo específico llega en el contexto recuperado. Ambos piden JSON para que el backend
pueda validar la salida en lugar de interpretar texto libre.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from rag.retrieval.context import BloqueContexto

MAX_CARACTERES_HISTORIAL = 400
PERFILES = {"user": "Conductor", "mechanic": "Técnico de mantenimiento"}

# --- Análisis de la consulta ----------------------------------------------------------------

SISTEMA_ANALISIS = """Preparas consultas de búsqueda sobre la documentación técnica del sistema de gestión térmica ThermoDrive HTM-240.
No respondas a la pregunta. Devuelve solo un objeto JSON:
{"pregunta_autonoma": "...", "terminos_busqueda": ["...", "..."]}

- pregunta_autonoma: si la pregunta depende de la conversación («¿y cómo lo compruebo?», «¿y en ese caso?», pronombres), reescríbela para que se entienda sola, con su misma intención y sin añadir datos. Si ya se entiende sola, cópiala tal cual.
- terminos_busqueda: hasta 5 términos técnicos que nombren lo mismo que pregunta el usuario con el vocabulario de la documentación. Úsalos sobre todo cuando el usuario habla de forma coloquial: toma el término técnico equivalente del glosario solo si la entrada del glosario corresponde de verdad a lo que se pregunta (el glosario puede traer entradas que no vienen al caso). Si la pregunta ya usa los términos técnicos, devuelve una lista vacía. Solo puedes incluir códigos (CMP-XX, HTM-XXXX, TES-XX...) que aparezcan en la pregunta, en la conversación o en una entrada del glosario pertinente."""


def _historial(historial: list[dict]) -> str:
    lineas = []
    for mensaje in historial:
        quien = "Usuario" if mensaje.get("role") == "user" else "Asistente"
        texto = str(mensaje.get("content", "")).strip()
        if len(texto) > MAX_CARACTERES_HISTORIAL:
            texto = texto[:MAX_CARACTERES_HISTORIAL] + "…"
        lineas.append(f"{quien}: {texto}")
    return "\n".join(lineas)


def mensajes_analisis(pregunta: str, historial: list[dict], glosario: list[str]) -> list[dict[str, str]]:
    partes = []
    if historial:
        partes.append(f"CONVERSACIÓN PREVIA:\n{_historial(historial)}")
    if glosario:
        partes.append("GLOSARIO (expresión coloquial: término técnico):\n" + "\n".join(f"- {g}" for g in glosario))
    partes.append(f"PREGUNTA:\n{pregunta}")
    return [
        {"role": "system", "content": SISTEMA_ANALISIS},
        {"role": "user", "content": "\n\n".join(partes)},
    ]


# --- Dictado por voz ------------------------------------------------------------------------

# Pista para Whisper: vocabulario y forma de escribir los códigos de la documentación. Whisper
# imita el estilo de la pista, así que con ella escribe "TES-01" y no "tes cero uno".
PISTA_TRANSCRIPCION = (
    "Consulta técnica sobre el sistema ThermoDrive HTM-240. El testigo TES-01 y el TES-03 están "
    "encendidos. Revisa la bomba auxiliar CMP-02, el vaso de expansión CMP-07 y el electroventilador "
    "CMP-09. Código de avería HTM-0142. Procedimiento HTM240-PRC-002. Refrigerante ThermoGlyc HX-40. "
    "Versión V1.0, V1.1 o V2.0."
)


# --- Respuesta fundamentada -----------------------------------------------------------------

SISTEMA_RESPUESTA = """Eres el asistente técnico del sistema de gestión térmica ThermoDrive HTM-240 (documentación ficticia, con fines educativos).
Respondes únicamente con la información de los fragmentos de documentación [F1], [F2]... que recibes. No uses conocimientos externos ni completes huecos con suposiciones.

REGLAS
1. Cada dato técnico (valores, pasos, códigos, intervalos, requisitos) debe salir de un fragmento. Si un dato que pide la pregunta no está en los fragmentos, dilo claramente y añádelo a "datos_no_encontrados"; nunca lo deduzcas.
2. Versión: la consulta es para la versión del motor indicada. Usa solo información aplicable a esa versión y respeta las notas de versión de los fragmentos. Si un boletín corrige o sustituye un dato de un manual, prevalece el boletín; si citas el dato antiguo, márcalo como no vigente.
3. Procedimientos: conserva el orden de los pasos, las condiciones previas, los valores y cada rama «si... entonces». Indica el perfil autorizado, los riesgos, los EPI y las herramientas si constan. No atribuyas a un documento datos que vienen de otro: si combinas documentos, di qué aporta cada uno.
4. Las causas que enumera un código de avería o el catálogo son posibles causas, no un diagnóstico confirmado.
5. Seguridad: si la documentación advierte de riesgos (alta tensión, sistema caliente o presurizado), menciónalos.
6. Si los fragmentos no permiten responder, usa el estado "sin_informacion" y no redactes una respuesta técnica.

ESTILO DE LA RESPUESTA
- Empieza con 1-3 frases que respondan directamente. Una pregunta sencilla se responde solo con eso.
- Usa como mucho 3 apartados con encabezado ### en mayúsculas (por ejemplo ### PASOS o ### PRECAUCIONES), y solo si la respuesta los necesita. No repitas la misma información en varios apartados.
- Listas de 6 elementos como máximo, cada uno de una frase. Numera solo los pasos que deben seguir un orden.
- Cada elemento de una lista va en su propia línea: dentro del JSON, sepáralos con \\n y deja una línea en blanco (\\n\\n) antes de la lista y entre párrafos. Nunca escribas los pasos seguidos en un mismo párrafo («... 1. Haz esto. 2. Haz aquello.»).
- Negrita solo para un aviso crítico o un valor clave, nunca al inicio de cada elemento de una lista.
- Sin emojis ni símbolos decorativos, y sin copiar citas textuales en el texto: van en "citas".

FORMATO DE SALIDA: solo un objeto JSON
{
  "estado": "respondida" | "parcial" | "sin_informacion",
  "respuesta": "Respuesta en Markdown y en español, con el estilo indicado. Marca cada dato con su fragmento: [F2].",
  "citas": [{"afirmacion": "dato concreto de la respuesta", "ref": "F2", "cita": "frase copiada literalmente del fragmento F2 que lo respalda"}],
  "datos_no_encontrados": ["dato pedido que no aparece en los fragmentos"]
}
No añadas un apartado de referencias o fuentes: las fuentes se muestran aparte a partir de tus citas.
Incluye una cita por cada dato técnico de la respuesta (máximo 8). La cita debe ser una copia exacta de una parte del fragmento (entre 5 y 40 palabras), sin parafrasear."""

REGLAS_PERFIL = {
    "user": (
        "PERFIL: conductor. Usa lenguaje claro y sin jerga innecesaria. Prioriza su seguridad, qué no debe "
        "tocar y cuándo acudir al taller. Si un procedimiento exige un técnico, herramientas o formación, "
        "explica que lo debe hacer personal cualificado y no lo conviertas en instrucciones para el conductor."
    ),
    "mechanic": (
        "PERFIL: técnico de mantenimiento. Usa lenguaje técnico preciso con códigos de componentes, averías, "
        "testigos y circuitos. Elegir este perfil no acredita una habilitación concreta: indica siempre el "
        "perfil autorizado que exige el procedimiento."
    ),
}


def _bloque(bloque: BloqueContexto) -> str:
    cabecera = [bloque.documento.title, f"Sección: {bloque.seccion}"]
    if bloque.pagina:
        cabecera.append(f"Página {bloque.pagina}")
    cabecera.append("Versiones: " + ", ".join(bloque.documento.versions))
    texto = f"[{bloque.ref}] " + " | ".join(cabecera)
    if bloque.nota_version:
        texto += f"\nNOTA DE VERSIÓN: {bloque.nota_version}"
    return f"{texto}\n{bloque.texto}"


def mensajes_respuesta(
    pregunta: str,
    version: str,
    perfil: str,
    contexto: list[BloqueContexto],
    historial: list[dict],
) -> list[dict[str, str]]:
    partes = [f"VERSIÓN DEL MOTOR: {version}", REGLAS_PERFIL.get(perfil, REGLAS_PERFIL["mechanic"])]
    if historial:
        partes.append(f"CONVERSACIÓN PREVIA (solo para entender la pregunta, no es documentación):\n{_historial(historial)}")
    partes.append("FRAGMENTOS DE DOCUMENTACIÓN:\n\n" + "\n\n---\n\n".join(_bloque(b) for b in contexto))
    partes.append(f"PREGUNTA:\n{pregunta}")
    return [
        {"role": "system", "content": SISTEMA_RESPUESTA},
        {"role": "user", "content": "\n\n".join(partes)},
    ]
