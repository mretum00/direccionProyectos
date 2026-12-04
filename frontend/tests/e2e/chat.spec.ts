import { test, expect, answer, ask, chooseEngine } from './support/fakeBackend';

test.describe('Chat: consulta y respuesta con fuentes', () => {
  test('sin versión ni perfil se abre el selector y la pregunta se envía al aplicar', async ({ page, api, signIn }) => {
    await signIn();
    await ask(page, '¿Qué función tiene el electroventilador?');

    await expect(page.getByText('Antes de responderte necesito saber')).toBeVisible();
    expect(api.chatRequests).toHaveLength(0);

    await chooseEngine(page, 'V2.0', 'Mecánico');
    await expect(page.getByText('refrigera el radiador')).toBeVisible();
    expect(api.chatRequests).toHaveLength(1);
    expect(api.chatRequests[0]).toMatchObject({
      message: '¿Qué función tiene el electroventilador?',
      engine_version: 'V2.0',
      profile: 'mechanic',
    });
  });

  test('la respuesta muestra referencias reales y su detalle', async ({ page, signIn }) => {
    await signIn();
    await chooseEngine(page);
    await ask(page, '¿Qué función tiene el electroventilador?');

    const references = page.getByRole('region', { name: 'Referencias de la respuesta' });
    await expect(references).toBeVisible();
    await expect(references.getByText('HTM240-MAN-001_Manual_general.pdf')).toBeVisible();
    await expect(references.getByText('Cita comprobada')).toBeVisible();
    await expect(references.getByText('· pág. 7')).toBeVisible();

    // El fragmento solo recuperado no se mezcla con las referencias: está plegado aparte.
    await expect(page.getByRole('button', { name: 'Ver 1 fragmento consultado no citado' })).toBeVisible();

    await references.getByRole('button', { name: /HTM240-MAN-001/ }).click();
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    await expect(dialog.getByText(/fuerza el paso de aire/)).toBeVisible();
  });

  test('la conversación aparece en el historial y se conserva al recargar', async ({ page, signIn }) => {
    await signIn();
    await chooseEngine(page);
    await ask(page, 'Testigo de temperatura encendido');
    await expect(page.getByText('refrigera el radiador')).toBeVisible();

    await page.reload();
    const isMobile = (page.viewportSize()?.width ?? 1280) < 1024;
    if (isMobile) await page.getByRole('button', { name: 'Abrir historial de conversaciones' }).click();
    // En móvil la barra lateral de escritorio sigue en el DOM, oculta: se pulsa la visible.
    await page.getByText('Testigo de temperatura encendido').filter({ visible: true }).first().click();
    await expect(page.getByText('refrigera el radiador')).toBeVisible();
  });

  test('aclaración: pide elegir la versión y ofrece abrir el selector', async ({ page, api, signIn }) => {
    api.chatHandler = () => ({
      kind: 'answer',
      reply: {
        message: { id: crypto.randomUUID(), content: 'Indica la versión del motor para buscar en la documentación correcta.' },
        needs_clarification: true,
        clarification_kind: 'engine_version',
      },
    });
    await signIn();
    await chooseEngine(page);
    await ask(page, '¿Cada cuánto se cambia el refrigerante?');
    await expect(page.getByText('Elige la versión del motor')).toBeVisible();
    await page.getByRole('button', { name: 'Abrir selector de motor' }).click();
    await expect(page.getByRole('heading', { name: 'Configura tu consulta' })).toBeVisible();
  });

  test('sin evidencia: avisa y no muestra fuentes inventadas', async ({ page, api, signIn }) => {
    api.chatHandler = () => ({
      kind: 'answer',
      reply: {
        message: { id: crypto.randomUUID(), content: 'La documentación disponible no cubre esta pregunta.' },
        evidence_status: 'insufficient',
        sources: [],
      },
    });
    await signIn();
    await chooseEngine(page);
    await ask(page, '¿Cuál es la capital de Francia?');
    await expect(page.getByText('Sin evidencia suficiente')).toBeVisible();
    await expect(page.getByRole('region', { name: 'Referencias de la respuesta' })).toHaveCount(0);
  });

  test('muestra los avisos de seguridad que envía el backend', async ({ page, api, signIn }) => {
    api.chatHandler = () => {
      const base = answer('Desconecta la alta tensión antes de intervenir.');
      if (base.kind !== 'answer') return base;
      base.reply.safety_alerts = [
        { code: 'high_voltage', severity: 'critical', title: 'Alta tensión', message: 'Usa EPIs homologados.' },
      ];
      return base;
    };
    await signIn();
    await chooseEngine(page);
    await ask(page, '¿Qué EPIs necesito para la alta tensión?');
    await expect(page.getByText('Usa EPIs homologados.')).toBeVisible();
  });

  test('el botón de enviar está desactivado con el campo vacío', async ({ page, signIn }) => {
    await signIn();
    await chooseEngine(page);
    await page.locator('textarea').fill('   ');
    await expect(page.getByRole('button', { name: 'Enviar consulta' })).toBeDisabled();
  });
});

test.describe('Chat: gestión de errores', () => {
  test('proveedor de IA no disponible (503): mensaje del backend y reintento', async ({ page, api, signIn }) => {
    let calls = 0;
    api.chatHandler = () =>
      ++calls === 1
        ? { kind: 'error', status: 503, detail: 'El servicio de IA no está disponible. Inténtalo más tarde.' }
        : answer();
    await signIn();
    await chooseEngine(page);
    await ask(page, '¿Qué función tiene el electroventilador?');

    await expect(page.getByText('El servicio de IA no está disponible. Inténtalo más tarde.')).toBeVisible();
    await page.getByRole('button', { name: 'Reintentar' }).click();
    await expect(page.getByText('refrigera el radiador')).toBeVisible();
    // El reintento reutiliza el mismo identificador: el backend no duplica la pregunta.
    expect(api.chatRequests[1].message_id).toBe(api.chatRequests[0].message_id);
  });

  test('límite de peticiones (429): se muestra el mensaje del backend', async ({ page, api, signIn }) => {
    api.chatHandler = () => ({ kind: 'error', status: 429, detail: 'Demasiadas consultas seguidas. Espera unos segundos.' });
    await signIn();
    await chooseEngine(page);
    await ask(page, 'Pregunta');
    await expect(page.getByText('Demasiadas consultas seguidas. Espera unos segundos.')).toBeVisible();
  });

  test('error interno (500): mensaje genérico comprensible', async ({ page, api, signIn }) => {
    api.chatHandler = () => ({ kind: 'error', status: 500, detail: 'Traceback (most recent call last)...' });
    await signIn();
    await chooseEngine(page);
    await ask(page, 'Pregunta');
    await expect(page.getByText('Se ha producido un error interno. Inténtalo de nuevo.')).toBeVisible();
    await expect(page.getByText('Traceback')).toHaveCount(0);
  });

  test('sin conexión con el backend: lo indica y permite reintentar', async ({ page, api, signIn }) => {
    api.chatHandler = () => ({ kind: 'offline' });
    await signIn();
    await chooseEngine(page);
    await ask(page, 'Pregunta');
    await expect(page.getByText('No se ha podido conectar con el servidor')).toBeVisible();
    await expect(page.getByRole('button', { name: 'Reintentar' })).toBeVisible();
  });

  test('cancelar una consulta lenta la quita del chat y avisa', async ({ page, api, signIn }) => {
    api.chatHandler = () => ({ ...answer(), delayMs: 5_000 } as ReturnType<typeof answer>);
    await signIn();
    await chooseEngine(page);
    await ask(page, 'Consulta que tarda mucho');
    await page.getByRole('button', { name: 'Cancelar consulta' }).click();

    await expect(page.getByText('Consulta cancelada')).toBeVisible();
    await expect(page.getByText('Consulta que tarda mucho')).toHaveCount(0);
    await expect.poll(() => api.cancelled.length).toBe(1);
  });
});
