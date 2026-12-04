import { test, expect } from '@playwright/test';

/**
 * Prueba de humo contra la aplicación desplegada de verdad (docker compose): web, backend,
 * RAG y Groq. Solo se ejecuta con E2E_REAL_URL definida, p. ej.:
 *   $env:E2E_REAL_URL = 'http://localhost:5173'; npx playwright test --project=real
 * Crea una cuenta de prueba nueva: úsese solo en instancias de desarrollo.
 */
test.describe.configure({ mode: 'serial' });

const username = `e2e-web-${Date.now().toString(36)}`;
const password = 'solo-pruebas-e2e';

test('registro e inicio de sesión reales', async ({ page }) => {
  await page.goto('/register');
  await page.getByLabel('Usuario').fill(username);
  await page.locator('#password').fill(password);
  await page.locator('#confirm-password').fill(password);
  await page.getByRole('button', { name: 'Crear cuenta' }).click();
  await expect(page.getByText('Cuenta creada')).toBeVisible();

  await page.locator('#password').fill(password);
  await page.getByRole('button', { name: 'Iniciar sesión' }).click();
  await expect(page.getByRole('heading', { name: '¿En qué puedo ayudarte?' })).toBeVisible();
});

test('catálogo documental real y PDF accesible', async ({ page, request }) => {
  await login(page);
  await page.getByRole('button', { name: 'Documentación', exact: true }).click();
  const links = page.getByRole('link', { name: /HTM240-/ });
  await expect(links.first()).toBeVisible();
  expect(await links.count()).toBeGreaterThan(10);

  const href = await links.first().getAttribute('href');
  const pdf = await request.get(href!);
  expect(pdf.status()).toBe(200);
  expect(pdf.headers()['content-type']).toContain('pdf');
});

test('consulta real: respuesta con referencias del catálogo', async ({ page }) => {
  test.setTimeout(180_000);
  await login(page);
  await page.getByRole('button', { name: /Configurar consulta/ }).click();
  await page.getByRole('button', { name: 'V2.0', exact: true }).click();
  await page.getByRole('radio', { name: /Mecánico/ }).click();
  await page.getByRole('button', { name: 'Aplicar' }).click();

  await page.locator('textarea').fill('¿Qué función tiene el electroventilador?');
  await page.locator('textarea').press('Enter');

  // O llega una respuesta con referencias, o un error controlado: ambos dejan de "pensar".
  const references = page.getByRole('region', { name: /Referencias de la respuesta|Fragmentos recuperados/ });
  const failure = page.getByRole('button', { name: 'Reintentar' });
  await expect(references.or(failure)).toBeVisible({ timeout: 150_000 });
  await expect(failure, 'el backend devolvió un error (¿clave de Groq válida?)').toHaveCount(0);
  await expect(references.getByText(/HTM240-/).first()).toBeVisible();
});

async function login(page: import('@playwright/test').Page) {
  await page.goto('/login');
  await page.getByLabel('Usuario').fill(username);
  await page.locator('#password').fill(password);
  await page.getByRole('button', { name: 'Iniciar sesión' }).click();
  await expect(page.getByRole('heading', { name: '¿En qué puedo ayudarte?' })).toBeVisible();
}
