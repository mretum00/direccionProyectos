"""Nivel de riesgo de cada consulta (bajo, medio o alto) con reglas fijas, sin el LLM.

El nivel es el máximo de varias señales, y cada señal deja un motivo legible para que la
clasificación se pueda revisar:

1. Avisos de seguridad (`rag.safety`): uno crítico (humo, alta tensión, sobretemperatura...)
   es riesgo alto; el de vehículo real, medio.
2. Testigos, según la guía de testigos (HTM240-ADV-001): un testigo rojo o tres o más testigos a
   la vez -> alto (la guía manda detener el vehículo).
3. Códigos que nombra la pregunta, con los datos de la propia documentación:
   - DTC: la "Severidad" del catálogo (Muy alta / Alta -> alto, Media -> medio, Baja -> bajo).
   - Procedimiento: el "Perfil autorizado" (nivel 2 o formación en alta tensión -> medio; alta
     tensión y además se pide llevarlo a cabo -> alto).
   - Boletín: "Prioridad: Alta" -> medio.
4. Intervenciones y comprobaciones de taller:
   - desmontar, desconectar, purgar, recargar... o preguntar cómo hacer una comprobación -> medio;
   - sobre alta tensión (CIR-02, CIR-03, componentes que el catálogo marca de alta tensión) -> alto;
   - abrir o soltar algo con el sistema caliente o presurizado -> alto.
   Preguntar solo cada cuánto se hace algo (intervalos) es informativo. No cuentan las acciones
   negadas ("sin abrir el vaso") ni las que describen el componente ("empieza a abrir").
5. Documentos en los que se apoya la respuesta sin que la pregunta los nombre: como mucho medio,
   porque la búsqueda por similitud a veces trae documentos graves que no vienen al caso.
6. Perfil: un conductor que pregunta por una intervención o recibe un procedimiento de taller -> medio.
7. Situación o síntoma en curso ("me sale", "se ha encendido", "ha perdido potencia"...): una
   consulta sin otras señales pasa a medio; si ya era medio por la gravedad de un código o un
   aviso, pasa a alto.

Las reglas son conservadoras: ante la duda el nivel sube. No bloquean nada: solo informan.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from rag.retrieval import store
from rag.retrieval.context import BloqueContexto
from rag.texto import codigos, normalizar

BAJO, MEDIO, ALTO = 0, 1, 2
NIVELES = ("low", "medium", "high")
NOMBRES = ("bajo", "medio", "alto")

# Circuitos que discurren junto a alta tensión (batería y electrónica de potencia).
CIRCUITOS_ALTA_TENSION = frozenset({"CIR-02", "CIR-03"})

_PATRON_DTC = re.compile(r"HTM-\d{4}")
_SEVERIDAD = re.compile(r"Severidad:\s*(Muy alta|Alta|Media|Baja|N/A)", re.IGNORECASE)
_PERFIL = re.compile(r"Perfil autorizado:?\s*(.+?)\.\s+Riesgos", re.IGNORECASE | re.DOTALL)
_PRIORIDAD = re.compile(r"Prioridad:\s*(Alta|Media|Baja)", re.IGNORECASE)
_NIVEL_SEVERIDAD = {"muy alta": ALTO, "alta": ALTO, "media": MEDIO, "baja": BAJO, "n/a": BAJO}

# Todos sobre texto normalizado (minúsculas, sin tildes).
_INTERVENCION = re.compile(
    r"\b(desmont\w*|montar|sustituir|reemplaz\w*|cambiar|cambio (?:el|la|los|las|yo)|purg\w*"
    r"|desconect\w*|abrir|abro|vaciar|rellen\w*|recarg\w*|repar\w*|manipul\w*|soltar|aflojar|apretar"
    r"|instalar|intervenir|intervencion)\b"
)
_COMPROBACION = re.compile(
    r"\b(compr(?:ob|ue)\w*|medir|mido|medicion|revis\w*|probar|toc\w*|verific\w*|calibr\w*|localiz\w*"
    r"|diagnostic\w*)\b"
)
# Antes de la acción: la niega o describe lo que hace el componente ("empieza a abrir").
_NO_ES_ACCION = re.compile(r"(?:\bsin|\bno|\bempieza a|\bcomienza a|\bdeja de)\s+$")
# Pide cómo hacer algo: "¿cómo se comprueba...?", "¿qué prueba...?", "pasos", "qué debo revisar".
_COMO = re.compile(r"\bcomo\b")
_COMO_HACER = re.compile(
    r"\b(como (?:se )?(?:hace|realiza|ejecuta|lleva a cabo|aplica)|pasos|realizar|ejecutar"
    r"|como (?:se |puedo |debo )?(?:sustitu|cambi|reemplaz|desmont|purg|rellen|recarg|vaci)\w*"
    r"|que (?:comprobacion|prueba)|se siguen? para|que (?:deberia|debo|tengo que) revisar)\b"
)
_INTERVALO = re.compile(r"\b(cada cuanto\w*|intervalo|periodicidad|cuando (?:hay que|se debe|toca))\b")
# El circuito de la batería (CIR-02) y el de electrónica de potencia (CIR-03) van junto a alta tensión.
_ALTA_TENSION = re.compile(
    r"alta tension|alto voltaje|bateria de traccion|circuito (?:termico )?de (?:la )?bateria|electronica de potencia"
)
_CALIENTE = re.compile(r"\b(caliente|en caliente|hirviendo|presion residual|presurizad\w*)\b")
_SOBRECALENTAMIENTO = re.compile(
    r"\b(?:motor|refrigerante|sistema) (?:esta |se pone |va )?(?:muy|demasiado) caliente|se calienta (?:mucho|demasiado)"
)
_TESTIGO_ROJO = re.compile(
    r"\b(testigo|luz|aviso|indicador|aguja)\b[^.?!]{0,40}\b(?:en |de color )?rojo\b|\b(testigo|luz|aviso) rojo\b"
)
_VARIOS_TESTIGOS = re.compile(
    r"\b(?:varios|tres o mas|3 o mas|muchos) testigos\b|\btestigos\b[^.?!]{0,40}\b(?:a la vez|al mismo tiempo|simultane\w*)"
)
_EN_CURSO = re.compile(
    r"\b(me (?:sale|salen|aparece|aparecen|ha salido|han salido|ha aparecido|marca)"
    r"|se (?:me )?(?:ha|han) (?:encendido|activado)|se (?:me )?enciende|esta encendid[oa]|ahora mismo"
    r"|en este momento|conduciendo|mientras conduzco|circulando|mientras circulo|acaba de|ha perdido"
    r"|ha dejado de|no (?:parece )?responde\w*|no se enciende|hay una (?:perdida|fuga)|fuera de rango"
    r"|esta en rojo|se pone|parpadea\w*|noto|huele a|gotea|debo detenerme|tengo que parar|puedo seguir)\b"
)


def _accion(patron: re.Pattern[str], texto: str) -> re.Match[str] | None:
    """Primera acción del patrón que no esté negada ni describa al componente."""
    for m in patron.finditer(texto):
        if not _NO_ES_ACCION.search(texto[max(0, m.start() - 14):m.start()]):
            return m
    return None


@dataclass
class Riesgo:
    nivel: int = BAJO
    motivos: list[tuple[int, str]] = field(default_factory=list)
    # El nivel medio viene de la gravedad de un código o un aviso (no solo de pedir un procedimiento).
    gravedad: bool = False

    def subir(self, nivel: int, motivo: str, *, gravedad: bool = False) -> None:
        if all(m != motivo for _, m in self.motivos):
            self.motivos.append((nivel, motivo))
        self.nivel = max(self.nivel, nivel)
        self.gravedad = self.gravedad or (gravedad and nivel >= MEDIO)

    @property
    def nombre(self) -> str:
        return NOMBRES[self.nivel]

    def como_dict(self) -> dict:
        motivos = [m for _, m in sorted(self.motivos, key=lambda x: -x[0])]
        return {
            "level": NIVELES[self.nivel],
            "reasons": motivos or ["Consulta informativa: no se han detectado señales de riesgo."],
        }


def evaluar_riesgo(
    preguntas: Iterable[str | None],
    perfil: str,
    alertas: list[dict] | None = None,
    citados: Iterable[BloqueContexto] = (),
) -> Riesgo:
    """Nivel de riesgo de la consulta.

    `preguntas`: el mensaje y sus reformulaciones (tras una aclaración o el análisis).
    `perfil`: "user" (conductor) o "mechanic".
    `citados`: bloques de contexto en los que se apoya la respuesta (vacío si no hay respuesta).
    """
    textos = [p for p in preguntas if p]
    texto = normalizar(" ".join(textos))
    cods: set[str] = set().union(*(codigos(t) for t in textos)) if textos else set()
    riesgo = Riesgo()

    # 1. Avisos de seguridad.
    for alerta in alertas or []:
        nivel = ALTO if alerta.get("severity") == "critical" else MEDIO
        riesgo.subir(nivel, f"Aviso de seguridad: {alerta.get('title', alerta.get('code'))}.", gravedad=True)

    # 2. Testigos (guía HTM240-ADV-001: rojo o tres o más a la vez -> detener el vehículo).
    if m := _TESTIGO_ROJO.search(texto):
        riesgo.subir(ALTO, f"Menciona un testigo en rojo («{m.group(0)}»): la guía de testigos manda detenerse.")
    if m := _VARIOS_TESTIGOS.search(texto):
        riesgo.subir(ALTO, f"Varios testigos a la vez («{m.group(0)}»): la guía de testigos manda detenerse.")
    if m := _SOBRECALENTAMIENTO.search(texto):
        riesgo.subir(ALTO, f"Describe un posible sobrecalentamiento («{m.group(0)}»).", gravedad=True)

    # 3. Códigos que nombra la pregunta.
    if dtc := {c for c in cods if _PATRON_DTC.fullmatch(c)}:
        for codigo, (nivel, severidad) in sorted(_severidades_dtc(dtc).items()):
            riesgo.subir(nivel, f"Nombra el código {codigo}: severidad {severidad} en el catálogo DTC.", gravedad=True)

    intervencion = _accion(_INTERVENCION, texto)
    comprobacion = _accion(_COMPROBACION, texto)
    como_hacer = bool(_COMO_HACER.search(texto) or (_COMO.search(texto) and (intervencion or comprobacion)))
    if _INTERVALO.search(texto) and not como_hacer:
        # "¿Cada cuánto se sustituye...?" pregunta un dato, no cómo hacerlo.
        intervencion = comprobacion = None

    if prc := {c for c in cods if c.startswith("HTM240-PRC-")}:
        # Preguntar por un procedimiento de alta tensión es medio; pedir cómo llevarlo a cabo, alto.
        ejecutar = bool(intervencion or como_hacer)
        for codigo, (nivel, perfil_doc) in sorted(_perfiles_procedimiento(prc).items()):
            nivel = nivel if ejecutar else min(nivel, MEDIO)
            riesgo.subir(nivel, f"Nombra el procedimiento {codigo}; perfil autorizado: {perfil_doc}.")
    if bol := {c for c in cods if c.startswith("HTM240-BOL-")}:
        for codigo, prioridad in sorted(_prioridades_boletin(bol).items()):
            if prioridad == "alta":
                riesgo.subir(MEDIO, f"Nombra el boletín {codigo}, de prioridad Alta.", gravedad=True)

    # 4. Intervenciones y comprobaciones; más graves en alta tensión o con el sistema caliente.
    mencion_at = _ALTA_TENSION.search(texto)
    alta_tension = sorted(_codigos_alta_tension(cods)) or ([mencion_at.group(0)] if mencion_at else [])
    accion = intervencion or comprobacion
    if alta_tension and accion:
        riesgo.subir(ALTO, f"Pide intervenir o comprobar («{accion.group(0)}») en alta tensión ({', '.join(alta_tension)}).")
    if intervencion and (caliente := _CALIENTE.search(texto)):
        riesgo.subir(ALTO, f"Pide intervenir («{intervencion.group(0)}») con el sistema {caliente.group(0)}.")
    if intervencion:
        riesgo.subir(MEDIO, f"Pide una intervención en el sistema («{intervencion.group(0)}»).")
    elif comprobacion and como_hacer:
        riesgo.subir(MEDIO, f"Pide cómo hacer una comprobación de taller («{comprobacion.group(0)}»).")
    elif como_hacer and _COMO_HACER.search(texto):
        riesgo.subir(MEDIO, f"Pide cómo llevar a cabo un procedimiento («{_COMO_HACER.search(texto).group(0)}»).")
    if intervencion and perfil == "user":
        riesgo.subir(MEDIO, "Un conductor pregunta por una intervención reservada al taller.")

    # 5-6. Documentos en los que se apoya la respuesta (como mucho medio).
    for bloque in citados:
        _riesgo_de_bloque(riesgo, bloque, cods, perfil)

    # 7. Situación o síntoma en curso.
    if en_curso := _EN_CURSO.search(texto):
        motivo = f"Describe una situación o síntoma en curso («{en_curso.group(0)}»)"
        if riesgo.nivel == BAJO:
            riesgo.subir(MEDIO, motivo + ".")
        elif riesgo.nivel == MEDIO and riesgo.gravedad:
            riesgo.subir(ALTO, motivo + " con una señal de gravedad: sube a alto.")
    return riesgo


# --- Datos de la documentación --------------------------------------------------------------

def _severidades_dtc(dtc: set[str]) -> dict[str, tuple[int, str]]:
    """Severidad de cada DTC del catálogo (la más alta si el código aparece varias veces)."""
    resultado: dict[str, tuple[int, str]] = {}
    for _, bloque in store.entradas_de_tipo("DTC"):
        for codigo in codigos(bloque.section) & dtc:
            if (severidad := _severidad(bloque.text)) is not None:
                if codigo not in resultado or severidad[0] > resultado[codigo][0]:
                    resultado[codigo] = severidad
    return resultado


def _perfiles_procedimiento(prc: set[str]) -> dict[str, tuple[int, str]]:
    """Perfil autorizado de cada procedimiento (el más exigente entre sus ediciones)."""
    resultado: dict[str, tuple[int, str]] = {}
    for codigo, bloque in store.entradas_de_tipo("PRC"):
        if codigo in prc and (perfil := _perfil(bloque.text)) is not None:
            if codigo not in resultado or perfil[0] > resultado[codigo][0]:
                resultado[codigo] = perfil
    return resultado


def _prioridades_boletin(bol: set[str]) -> dict[str, str]:
    return {
        codigo: m.group(1).lower()
        for codigo, bloque in store.entradas_de_tipo("BOL")
        if codigo in bol and (m := _PRIORIDAD.search(bloque.text))
    }


def _codigos_alta_tension(cods: set[str]) -> set[str]:
    """Circuitos y componentes de la pregunta que están en alta tensión (según el catálogo)."""
    resultado = cods & CIRCUITOS_ALTA_TENSION
    if componentes := {c for c in cods if c.startswith("CMP-")}:
        for _, bloque in store.entradas_de_tipo("CAT"):
            for codigo in codigos(bloque.section) & componentes:
                if _ALTA_TENSION.search(normalizar(bloque.text)):
                    resultado.add(codigo)
    return resultado


def _severidad(texto: str) -> tuple[int, str] | None:
    if m := _SEVERIDAD.search(texto):
        etiqueta = m.group(1)
        return _NIVEL_SEVERIDAD[etiqueta.lower()], etiqueta.capitalize() if etiqueta.upper() != "N/A" else "N/A"
    return None


def _perfil(texto: str) -> tuple[int, str] | None:
    if not (m := _PERFIL.search(texto)):
        return None
    perfil = " ".join(m.group(1).split())
    normalizado = normalizar(perfil)
    if "alta tension" in normalizado:
        return ALTO, perfil
    if re.search(r"nivel [2-9]", normalizado):
        return MEDIO, perfil
    return BAJO, perfil


def _riesgo_de_bloque(riesgo: Riesgo, bloque: BloqueContexto, cods: set[str], perfil: str) -> None:
    """Señales de un bloque citado que la pregunta no nombraba (como mucho riesgo medio)."""
    documento = bloque.documento
    if documento.code in cods or codigos(bloque.seccion) & cods:
        return
    if documento.doc_type == "DTC":
        severidad = _severidad(bloque.texto)
        if severidad and severidad[0] >= ALTO:
            entrada = ", ".join(sorted(codigos(bloque.seccion))) or bloque.seccion
            riesgo.subir(MEDIO, f"La respuesta se apoya en {entrada}, de severidad {severidad[1]}.")
    elif documento.doc_type == "PRC":
        perfil_doc = _perfil(bloque.texto)
        if perfil_doc and perfil_doc[0] >= MEDIO:
            riesgo.subir(MEDIO, f"La respuesta se apoya en el procedimiento {documento.code}; "
                                f"perfil autorizado: {perfil_doc[1]}.")
        if perfil == "user":
            riesgo.subir(MEDIO, f"Un conductor recibe un procedimiento de taller ({documento.code}).")
