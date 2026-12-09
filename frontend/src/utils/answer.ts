// Fuentes o citas escritas por el LLM dentro del texto (o guardadas en conversaciones antiguas):
// se ocultan porque las fuentes y las citas comprobadas se muestran aparte, bajo la respuesta.
// El modelo las escribe de dos formas:
//  - como sección final: "### FUENTE", "**Citas**", "### REFERENCIAS" (con o sin "---" antes)
//  - como línea:         "Fuente: ..." / "**Fuente**: ..." / "**Fuentes:** ..." (hasta el final del párrafo)
// La forma en negrita solo cuenta si va sola en su línea: "**Fuente**: F2" es una línea, no una sección.
const SECCION_FUENTE =
  /\n(?:-{3,}[ \t]*\n+)?[ \t]*(?:#{1,6}[ \t]*(?:FUENTES?|CITAS|REFERENCIAS)\b|\*\*(?:FUENTES?|CITAS|REFERENCIAS):?\*\*:?[ \t]*\n)[\s\S]*$/i;
const LINEA_FUENTE = /\n+\*{0,2}FUENTES?(?:\s*:\s*\*{0,2}|\*{0,2}\s*:)[^\n]*(?:\n(?!\n)[^\n]*)*/gi;

// Marcas de fragmento dentro del texto ("[F1]", "[F1, F3]", "(F2)"): las fichas de fuentes no
// muestran esos números, así que al usuario no le dicen nada.
const MARCA_FRAGMENTO = /[ \t]*[[(]F\d+(?:\s*,\s*F?\d+)*[\])]/g;

export function stripSourceReferences(content: string): string {
  return content.replace(SECCION_FUENTE, '').replace(LINEA_FUENTE, '').replace(MARCA_FRAGMENTO, '').trimEnd();
}

// Pasos numerados escritos seguidos en un mismo párrafo ("...está bajo. 1. Detén... 2. Apaga..."):
// a veces el modelo no pone saltos de línea dentro del JSON y Markdown lo muestra como un solo bloque.
// Un número cuenta como paso si va al principio de la línea o detrás de un fin de frase (. : ; ! ?).
// Así no se tocan "40 °C", "V2.0" ni "HTM240-PRC-002." (el número va pegado a un guion, no a un espacio).
const PASO_EN_LINEA = /(^|[.:;!?]\s+)(\d{1,2})\.\s+(?=\S)/g;

/** Pone en su propia línea cada paso de una serie 1, 2, 3... (de al menos dos) escrita en un solo párrafo. */
export function separateInlineSteps(content: string): string {
  let inCodeBlock = false;
  return content
    .split('\n')
    .map((line) => {
      if (line.trim().startsWith('```')) inCodeBlock = !inCodeBlock;
      return inCodeBlock ? line : splitStepsInLine(line);
    })
    .join('\n');
}

function splitStepsInLine(line: string): string {
  // Series 1, 2, 3... seguidas. Un "1." empieza una serie nueva; un número fuera de orden se ignora.
  const series: RegExpMatchArray[][] = [];
  let current: RegExpMatchArray[] = [];
  for (const mark of line.matchAll(PASO_EN_LINEA)) {
    const number = Number(mark[2]);
    if (number === current.length + 1) {
      current.push(mark);
    } else if (number === 1) {
      if (current.length >= 2) series.push(current);
      current = [mark];
    }
  }
  if (current.length >= 2) series.push(current);
  if (series.length === 0) return line;

  const firsts = new Set(series.map((serie) => serie[0]));
  let result = '';
  let last = 0;
  for (const mark of series.flat()) {
    // El signo de fin de frase se queda con el texto anterior; el espacio se cambia por el salto de línea.
    const numberAt = (mark.index ?? 0) + mark[1].length;
    const before = line.slice(last, numberAt).trimEnd();
    // Línea en blanco antes de la lista para que no se pegue al párrafo; un salto entre pasos.
    const separator = !before ? '' : firsts.has(mark) ? '\n\n' : '\n';
    result += before + separator;
    last = numberAt;
  }
  return result + line.slice(last);
}

interface AnswerSection {
  title: string;
  body: string;
}

export interface ParsedAnswer {
  /** Texto previo al primer encabezado (o toda la respuesta si no hay encabezados). */
  intro: string;
  /** Una sección por encabezado Markdown (CAUSAS POSIBLES, COMPROBACIONES...), en orden. */
  sections: AnswerSection[];
}

const HEADING_LINE = /^#{1,4}[ \t]+(.+?)[ \t]*#*[ \t]*$/;

/** Divide la respuesta del modelo en introducción + secciones por encabezado Markdown. */
export function parseAnswer(content: string): ParsedAnswer {
  const intro: string[] = [];
  const sections: { title: string; lines: string[] }[] = [];
  let inCodeBlock = false;

  for (const line of content.split('\n')) {
    if (line.trim().startsWith('```')) inCodeBlock = !inCodeBlock;
    const heading = inCodeBlock ? null : HEADING_LINE.exec(line);
    if (heading) {
      sections.push({ title: heading[1].replace(/[*_`]/g, '').trim(), lines: [] });
    } else {
      (sections.length > 0 ? sections[sections.length - 1].lines : intro).push(line);
    }
  }

  return {
    intro: intro.join('\n').trim(),
    sections: sections
      .map(({ title, lines }) => ({ title, body: lines.join('\n').trim() }))
      .filter((section) => section.body),
  };
}
