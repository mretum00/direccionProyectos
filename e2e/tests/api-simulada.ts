import type { Page, Route } from '@playwright/test';

/**
 * Backend simulado para las pruebas de la web.
 *
 * Cada petición del navegador a /api/... se contesta aquí con el mismo formato que
 * describe docs/API_CONTRACT.md. Las respuestas del chat son las respuestas reales
 * que recogió el Equipo 4 en su Excel de validación.
 */

export const USUARIO = {
  id: 1,
  username: 'equipo3_prueba',
  created_at: '2026-12-02T10:00:00Z',
  role: 'user',
  active: true,
};

export const DOCUMENTOS = [
  {
    id: 'HTM240-MAN-001_Manual_general.pdf',
    filename: 'HTM240-MAN-001_Manual_general.pdf',
    type: 'manual',
    engine_version: 'Todas las versiones',
    pages: 6,
    uploaded_at: '2026-12-01T10:00:00Z',
    status: 'processed',
  },
  {
    id: 'HTM240-PRC-002_Purgado_del_circuito_termico_del_motor.pdf',
    filename: 'HTM240-PRC-002_Purgado_del_circuito_termico_del_motor.pdf',
    type: 'manual',
    engine_version: 'Todas las versiones',
    pages: 2,
    uploaded_at: '2026-12-01T10:00:00Z',
    status: 'processed',
  },
];

/** Lo que devuelve el backend para una pregunta: el texto y los datos de la respuesta. */
export interface RespuestaChat {
  status?: number;
  detail?: string;
  content?: string;
  meta?: Record<string, unknown>;
}

export interface Opciones {
  /** Decide la respuesta del chat según la petición recibida. */
  chat?: (cuerpo: Record<string, string>) => RespuestaChat;
  /** Si es true, la petición al chat falla como si el servidor estuviera apagado. */
  chatSinConexion?: boolean;
}

/** Peticiones que la web ha enviado al chat (para comprobar qué ha mandado). */
export interface Registro {
  chat: Record<string, string>[];
}

function json(route: Route, status: number, body: unknown) {
  return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
}

/** Construye la respuesta de POST /api/chat con la conversación guardada. */
function respuestaDelChat(cuerpo: Record<string, string>, respuesta: RespuestaChat) {
  const ahora = new Date().toISOString();
  const meta = respuesta.meta ?? {};
  const asistente = {
    id: 'respuesta-' + cuerpo.message_id,
    role: 'assistant',
    content: respuesta.content ?? '',
    created_at: ahora,
    engine_version: cuerpo.engine_version,
    profile: cuerpo.profile,
    response: meta,
  };
  return {
    message: { id: asistente.id, content: asistente.content },
    ...meta,
    conversation: {
      id: cuerpo.conversation_id,
      title: cuerpo.message.slice(0, 50),
      created_at: ahora,
      updated_at: ahora,
      favorite: false,
      engine_version: cuerpo.engine_version,
      profile: cuerpo.profile,
      messages: [
        {
          id: cuerpo.message_id,
          role: 'user',
          content: cuerpo.message,
          created_at: ahora,
          engine_version: cuerpo.engine_version,
          profile: cuerpo.profile,
        },
        asistente,
      ],
    },
  };
}

export async function simularBackend(page: Page, opciones: Opciones = {}): Promise<Registro> {
  const registro: Registro = { chat: [] };

  await page.route(
    (url) => url.pathname.startsWith('/api/'),
    async (route) => {
      const peticion = route.request();
      const ruta = new URL(peticion.url()).pathname;
      const metodo = peticion.method();

      if (ruta === '/api/versions') {
        return json(route, 200, { versions: ['V1.0', 'V1.1', 'V2.0'] });
      }
      if (ruta === '/api/documents') {
        return json(route, 200, { documents: DOCUMENTOS });
      }
      if (ruta === '/api/auth/me') {
        return json(route, 200, USUARIO);
      }
      if (ruta === '/api/auth/login') {
        const datos = peticion.postDataJSON();
        if (datos.password === 'clave-correcta-1') {
          return json(route, 200, { token: 'token-de-prueba', user: USUARIO });
        }
        return json(route, 401, { detail: 'Usuario o contraseña incorrectos' });
      }
      if (ruta === '/api/auth/logout') {
        return route.fulfill({ status: 204 });
      }
      if (ruta === '/api/conversations' && metodo === 'GET') {
        return json(route, 200, { conversations: [] });
      }
      if (ruta === '/api/chat' && metodo === 'POST') {
        if (opciones.chatSinConexion) {
          return route.abort('connectionrefused');
        }
        const cuerpo = peticion.postDataJSON();
        registro.chat.push(cuerpo);
        let respuesta: RespuestaChat = { content: 'Respuesta de prueba', meta: { evidence_status: 'high', sources: [] } };
        if (opciones.chat) {
          respuesta = opciones.chat(cuerpo);
        }
        if (respuesta.status && respuesta.status >= 400) {
          return json(route, respuesta.status, { detail: respuesta.detail });
        }
        return json(route, 200, respuestaDelChat(cuerpo, respuesta));
      }
      return json(route, 404, { detail: 'Ruta no simulada en las pruebas: ' + ruta });
    },
  );

  return registro;
}

/** Deja la sesión iniciada antes de abrir la web (como si ya se hubiera hecho login). */
export async function conSesionIniciada(page: Page) {
  await page.addInitScript((usuario) => {
    window.localStorage.setItem('arsoft_session', JSON.stringify({ token: 'token-de-prueba', user: usuario }));
  }, USUARIO);
}

/** Escribe la pregunta, la envía y, como aún no hay versión, elige versión y perfil en el selector. */
export async function preguntar(page: Page, pregunta: string, version = 'V2.0') {
  const caja = page.getByPlaceholder('Elige versión y tipo de usuario para empezar…');
  await caja.fill(pregunta);
  await caja.press('Enter');

  await page.getByText('Configura tu consulta').waitFor();
  await page.getByRole('button', { name: version, exact: true }).click();
  await page.getByRole('radio', { name: /Mecánico/ }).click();
  await page.getByRole('button', { name: 'Aplicar' }).click();
}
