import type { Page } from '@playwright/test';
import { test, expect, DOCUMENTS, MOCK_API } from './support/fakeBackend';

/** Elementos que se salen por la derecha de la ventana (provocan scroll horizontal). */
async function overflowingElements(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    return [...document.querySelectorAll<HTMLElement>('body *')]
      .filter((el) => {
        const box = el.getBoundingClientRect();
        return box.width > 0 && box.right > width + 1 && getComputedStyle(el).position !== 'fixed';
      })
      .map((el) => `${el.tagName.toLowerCase()}.${String(el.className).slice(0, 60)}`);
  });
}

test.describe('Navegación y documentación', () => {
  test('las secciones se recorren desde la cabecera y marcan la actual', async ({ page, signIn }) => {
    await signIn();
    for (const [name, heading] of [
      ['Documentación', 'Documentación'],
      ['Sistema', 'Información del sistema'],
      ['Chat', '¿En qué puedo ayudarte?'],
    ]) {
      const button = page.getByRole('button', { name, exact: true });
      await button.click();
      await expect(button).toHaveAttribute('aria-current', 'page');
      await expect(page.getByRole('heading', { name: heading })).toBeVisible();
    }
  });

  test('la documentación lista el catálogo real y enlaza cada PDF', async ({ page, signIn }) => {
    await signIn();
    await page.getByRole('button', { name: 'Documentación', exact: true }).click();
    for (const doc of DOCUMENTS) {
      const link = page.getByRole('link', { name: new RegExp(doc.filename.replace('.pdf', '')) });
      await expect(link).toBeVisible();
      await expect(link).toHaveAttribute('href', `${MOCK_API}/api/documents/${encodeURIComponent(doc.id)}/file`);
      await expect(link).toHaveAttribute('target', '_blank');
    }
  });

  test('si el catálogo no carga, lo dice en vez de mostrar una lista vacía', async ({ page, api, signIn }) => {
    api.fail(/^\/api\/documents$/, 'offline');
    await signIn();
    await page.getByRole('button', { name: 'Documentación', exact: true }).click();
    await expect(page.getByText('No se ha podido cargar la documentación')).toBeVisible();
  });

  test('la información del sistema muestra las versiones del backend', async ({ page, signIn }) => {
    await signIn();
    await page.getByRole('button', { name: 'Sistema', exact: true }).click();
    await expect(page.getByText('V1.0 · V1.1 · V2.0')).toBeVisible();
  });

  test('sin backend, el selector avisa de que no hay versiones', async ({ page, api, signIn }) => {
    api.fail(/^\/api\/versions$/, 'offline');
    await signIn();
    await page.getByRole('button', { name: /Configurar consulta/ }).click();
    await expect(page.getByText('No se han podido cargar las versiones')).toBeVisible();
  });
});

test.describe('Adaptación a la pantalla', () => {
  test('ninguna sección provoca scroll horizontal', async ({ page, signIn }) => {
    await signIn();
    for (const section of ['Chat', 'Documentación', 'Sistema']) {
      await page.getByRole('button', { name: section, exact: true }).click();
      expect(await overflowingElements(page), `desbordes en ${section}`).toEqual([]);
    }
  });

  test('en pantallas estrechas el historial se abre como panel lateral', async ({ page, signIn }) => {
    const width = page.viewportSize()?.width ?? 1280;
    test.skip(width >= 1024, 'En escritorio el historial está siempre visible');
    await signIn();
    const menu = page.getByRole('button', { name: 'Abrir historial de conversaciones' });
    await expect(menu).toBeVisible();
    await menu.click();
    await expect(page.getByRole('button', { name: 'Nueva conversación' })).toBeVisible();
  });

  test('en escritorio el historial está siempre visible', async ({ page, signIn }) => {
    const width = page.viewportSize()?.width ?? 1280;
    test.skip(width < 1024, 'Solo en escritorio');
    await signIn();
    await expect(page.getByRole('button', { name: 'Nueva conversación' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Abrir historial de conversaciones' })).toBeHidden();
  });
});

test.describe('Política de privacidad', () => {
  test('se puede leer sin sesión desde el inicio de sesión', async ({ page }) => {
    await page.goto('/login');
    await page.getByRole('link', { name: 'Política de privacidad' }).click();
    await expect(page).toHaveURL(/\/privacidad$/);
    await expect(page.getByRole('heading', { name: 'Política de privacidad', level: 1 })).toBeVisible();
    await expect(page.getByRole('heading', { name: '2. Qué datos se guardan' })).toBeVisible();
    expect(await overflowingElements(page)).toEqual([]);

    await page.getByRole('link', { name: 'Volver al inicio de sesión' }).click();
    await expect(page).toHaveURL(/\/login$/);
  });

  test('con sesión se abre desde el historial y vuelve al asistente', async ({ page, signIn }) => {
    await signIn();
    const width = page.viewportSize()?.width ?? 1280;
    if (width < 1024) await page.getByRole('button', { name: 'Abrir historial de conversaciones' }).click();
    await page.getByRole('link', { name: 'Política de privacidad' }).filter({ visible: true }).click();
    await expect(page).toHaveURL(/\/privacidad$/);

    await page.getByRole('link', { name: 'Volver al asistente' }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole('heading', { name: '¿En qué puedo ayudarte?' })).toBeVisible();
  });
});
