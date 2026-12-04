import { test as base, expect, type Page, type Route } from '@playwright/test';
import type { AssistantResponse, ChatMessage, ChatRequest, Source } from '../../../src/types/chat';
import type { Conversation } from '../../../src/types/conversation';
import type { TechnicalDocument } from '../../../src/types/document';
import type { User, UserRole } from '../../../src/types/user';

/** URL con la que se compila la web para las pruebas (ver playwright.config.ts). */
export const MOCK_API = 'http://api.mock';

/** Respuesta del chat que no es un 200: un código HTTP con su `detail`, o la red caída. */
export type ChatOutcome =
  | { kind: 'answer'; reply: Omit<AssistantResponse, 'conversation'>; delayMs?: number }
  | { kind: 'error'; status: number; detail: string }
  | { kind: 'offline' };

type ChatHandler = (request: ChatRequest) => ChatOutcome;

interface StoredUser {
  user: User;
  password: string;
}

const now = () => new Date().toISOString();

export const DOCUMENTS: TechnicalDocument[] = [
  { id: 'HTM240-MAN-001_Manual_general.pdf', filename: 'HTM240-MAN-001_Manual_general.pdf', type: 'manual', engine_version: 'Todas las versiones', pages: 12, uploaded_at: '2026-11-30T10:00:00Z', status: 'processed' },
  { id: 'HTM240-DTC-001_Catalogo_DTC.pdf', filename: 'HTM240-DTC-001_Catalogo_DTC.pdf', type: 'dtc_catalog', engine_version: 'V2.0', pages: 8, uploaded_at: '2026-11-30T10:00:00Z', status: 'processed' },
  { id: 'HTM240-SEG-001_Manual_seguridad.pdf', filename: 'HTM240-SEG-001_Manual_seguridad.pdf', type: 'safety_manual', engine_version: 'Todas las versiones', pages: 5, uploaded_at: '2026-11-30T10:00:00Z', status: 'processed' },
];

export const SOURCES: Source[] = [
  {
    id: 'src-1',
    document: 'HTM240-MAN-001_Manual_general.pdf',
    source_type: 'manual',
    section: '3.2 Electroventilador',
    page: 7,
    engine_version: 'V2.0',
    excerpt: 'El electroventilador fuerza el paso de aire a través del radiador cuando la temperatura supera el umbral.',
    citation_status: 'verified',
  },
  {
    id: 'src-2',
    document: 'HTM240-DTC-001_Catalogo_DTC.pdf',
    source_type: 'dtc_catalog',
    section: 'HTM-0101',
    page: 2,
    engine_version: 'V2.0',
    excerpt: 'Fallo del circuito del electroventilador.',
    citation_status: 'retrieved',
  },
];

/** Respuesta normal con evidencia alta, una referencia verificada y un fragmento solo recuperado. */
export function answer(content = 'El **electroventilador** refrigera el radiador cuando sube la temperatura.'): ChatOutcome {
  return {
    kind: 'answer',
    reply: {
      message: { id: crypto.randomUUID(), content },
      evidence_status: 'high',
      documents_consulted: 2,
      sources: SOURCES,
      safety_alerts: [],
    },
  };
}

/**
 * Backend simulado dentro del navegador: intercepta todas las peticiones a MOCK_API y responde
 * como la API real (docs/API_CONTRACT.md). Guarda usuarios, sesiones y conversaciones en memoria,
 * así que cada prueba empieza con un estado limpio.
 */
export class FakeBackend {
  private users = new Map<string, StoredUser>();
  private tokens = new Map<string, string>();
  private conversations = new Map<number, Conversation[]>();
  private nextUserId = 1;
  /** Rutas que responden con un error fijo (p. ej. el catálogo caído). */
  private failures: { pattern: RegExp; status: number | 'offline'; detail: string }[] = [];

  documents: TechnicalDocument[] = [...DOCUMENTS];
  versions = ['V1.0', 'V1.1', 'V2.0'];
  chatHandler: ChatHandler = () => answer();
  /** Cuerpos recibidos en POST /api/chat, para comprobar qué envía la web. */
  chatRequests: ChatRequest[] = [];
  cancelled: string[] = [];

  addUser(username: string, password: string, role: UserRole = 'user'): User {
    const user: User = { id: this.nextUserId++, username, created_at: now(), role, active: true };
    this.users.set(username, { user, password });
    this.conversations.set(user.id, []);
    return user;
  }

  /** Crea una sesión válida sin pasar por la pantalla de login. */
  issueToken(username: string): string {
    const token = `token-${username}-${crypto.randomUUID()}`;
    this.tokens.set(token, username);
    return token;
  }

  revokeAllTokens(): void {
    this.tokens.clear();
  }

  conversationsOf(username: string): Conversation[] {
    const stored = this.users.get(username);
    return stored ? this.conversations.get(stored.user.id) ?? [] : [];
  }

  fail(pattern: RegExp, status: number | 'offline', detail = 'Error simulado'): void {
    this.failures.push({ pattern, status, detail });
  }

  async attach(page: Page): Promise<void> {
    await page.route(`${MOCK_API}/**`, (route) => this.handle(route));
  }

  // --- Implementación ---------------------------------------------------------------

  private async handle(route: Route): Promise<void> {
    const request = route.request();
    const url = new URL(request.url());
    const path = decodeURIComponent(url.pathname);
    const method = request.method();

    const failure = this.failures.find((f) => f.pattern.test(path));
    if (failure) {
      if (failure.status === 'offline') return route.abort('internetdisconnected');
      return json(route, failure.status, { detail: failure.detail });
    }

    const body = request.postData() ? JSON.parse(request.postData() as string) : undefined;
    const user = this.userFromToken(request.headers()['authorization']);

    // Rutas públicas
    if (method === 'GET' && path === '/api/versions') return json(route, 200, { versions: this.versions });
    if (method === 'GET' && path === '/api/documents') return json(route, 200, { documents: this.documents });
    if (method === 'GET' && /^\/api\/documents\/.+\/file$/.test(path)) {
      return route.fulfill({ status: 200, contentType: 'application/pdf', body: '%PDF-1.4 simulado' });
    }
    if (method === 'POST' && path === '/api/auth/register') return this.register(route, body);
    if (method === 'POST' && path === '/api/auth/login') return this.login(route, body);

    // Rutas con sesión
    if (!user) return json(route, 401, { detail: 'Sesión no válida' });

    if (method === 'GET' && path === '/api/auth/me') return json(route, 200, user);
    if (method === 'POST' && path === '/api/auth/logout') {
      for (const [token, name] of this.tokens) if (name === user.username) this.tokens.delete(token);
      return route.fulfill({ status: 204 });
    }
    if (method === 'GET' && path === '/api/conversations') {
      return json(route, 200, { conversations: this.conversations.get(user.id) ?? [] });
    }
    const cancel = path.match(/^\/api\/chat\/(.+)\/cancel$/);
    if (method === 'POST' && cancel) {
      this.cancelled.push(cancel[1]);
      return route.fulfill({ status: 204 });
    }
    if (method === 'POST' && path === '/api/chat') return this.chat(route, user, body);
    if (method === 'GET' && path === '/api/admin/users') {
      if (user.role !== 'admin') return json(route, 403, { detail: 'Solo administradores' });
      return json(route, 200, { users: [...this.users.values()].map((u) => u.user) });
    }

    return json(route, 404, { detail: `Ruta no simulada: ${method} ${path}` });
  }

  private userFromToken(header?: string): User | null {
    const token = header?.replace(/^Bearer\s+/i, '');
    const username = token ? this.tokens.get(token) : undefined;
    return username ? this.users.get(username)?.user ?? null : null;
  }

  private register(route: Route, body: { username?: string; password?: string }) {
    const username = body?.username ?? '';
    const password = body?.password ?? '';
    if (password.length < 8) {
      return json(route, 422, { detail: [{ loc: ['body', 'password'], msg: 'too short' }] });
    }
    if (this.users.has(username)) return json(route, 409, { detail: 'El usuario ya existe' });
    return json(route, 201, this.addUser(username, password));
  }

  private login(route: Route, body: { username?: string; password?: string }) {
    const stored = this.users.get(body?.username ?? '');
    if (!stored || stored.password !== body?.password) {
      return json(route, 401, { detail: 'Usuario o contraseña incorrectos' });
    }
    return json(route, 200, { token: this.issueToken(stored.user.username), user: stored.user });
  }

  private async chat(route: Route, user: User, body: ChatRequest) {
    if (!body?.message?.trim()) {
      return json(route, 422, { detail: [{ loc: ['body', 'message'], msg: 'empty' }] });
    }
    this.chatRequests.push(body);
    const outcome = this.chatHandler(body);
    if (outcome.kind === 'offline') return route.abort('internetdisconnected');
    if (outcome.kind === 'error') return json(route, outcome.status, { detail: outcome.detail });

    if (outcome.delayMs) await new Promise((resolve) => setTimeout(resolve, outcome.delayMs));
    // Cancelada mientras "pensaba": como el backend real, no se guarda.
    if (this.cancelled.includes(body.message_id)) return json(route, 409, { detail: 'Consulta cancelada' }).catch(() => undefined);

    const list = this.conversations.get(user.id) ?? [];
    let conversation = list.find((c) => c.id === body.conversation_id);
    if (!conversation) {
      conversation = {
        id: body.conversation_id,
        title: body.message.slice(0, 60),
        created_at: now(),
        updated_at: now(),
        favorite: false,
        engine_version: body.engine_version,
        profile: body.profile,
        messages: [],
      };
      list.unshift(conversation);
      this.conversations.set(user.id, list);
    }
    const { message, ...meta } = outcome.reply;
    const question: ChatMessage = {
      id: body.message_id,
      role: 'user',
      content: body.message,
      created_at: now(),
      engine_version: body.engine_version,
      profile: body.profile,
    };
    const reply: ChatMessage = {
      id: message.id,
      role: 'assistant',
      content: message.content,
      created_at: now(),
      engine_version: body.engine_version,
      profile: body.profile,
      response: meta,
    };
    conversation.messages.push(question, reply);
    conversation.updated_at = now();
    conversation.engine_version = body.engine_version;
    conversation.profile = body.profile;

    return json(route, 200, { ...outcome.reply, conversation }).catch(() => undefined);
  }
}

function json(route: Route, status: number, payload: unknown) {
  return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(payload) });
}

// --- Fixtures ----------------------------------------------------------------------

export const PASSWORD = 'clave-de-prueba';

interface Fixtures {
  api: FakeBackend;
  /** Inicia sesión directamente (token en localStorage) y abre el asistente. */
  signIn: (username?: string, role?: UserRole) => Promise<User>;
}

export const test = base.extend<Fixtures>({
  // Automático: ninguna prueba de estos proyectos llega a un backend de verdad.
  api: [
    async ({ page }, use) => {
      const api = new FakeBackend();
      await api.attach(page);
      await use(api);
    },
    { auto: true },
  ],
  signIn: async ({ page, api }, use) => {
    await use(async (username = 'tecnico1', role = 'user') => {
      const user = api.addUser(username, PASSWORD, role);
      const token = api.issueToken(username);
      await page.addInitScript(
        ([session]) => {
          if (!sessionStorage.getItem('e2e-session-seeded')) {
            localStorage.setItem('arsoft_session', session);
            sessionStorage.setItem('e2e-session-seeded', '1');
          }
        },
        [JSON.stringify({ token, user })],
      );
      await page.goto('/');
      await expect(page.getByRole('heading', { name: '¿En qué puedo ayudarte?' })).toBeVisible();
      // Que terminen las cargas iniciales (conversaciones, versiones) antes de que la prueba cambie el backend.
      await page.waitForLoadState('networkidle');
      return user;
    });
  },
});

export { expect };

/** Abre el selector, elige versión y perfil y aplica. */
export async function chooseEngine(page: Page, version = 'V2.0', profile: 'Mecánico' | 'Usuario' = 'Mecánico') {
  const panel = page.getByRole('heading', { name: 'Configura tu consulta' });
  if (!(await panel.isVisible())) {
    await page.getByRole('button', { name: /Configurar consulta|Consulta:/ }).click();
  }
  await page.getByRole('button', { name: version, exact: true }).click();
  await page.getByRole('radio', { name: new RegExp(profile) }).click();
  await page.getByRole('button', { name: 'Aplicar' }).click();
}

/** Escribe una pregunta en el campo del chat y la envía con Enter. */
export async function ask(page: Page, question: string) {
  const input = page.locator('textarea');
  await input.fill(question);
  await input.press('Enter');
}
