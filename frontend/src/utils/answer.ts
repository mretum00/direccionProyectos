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
