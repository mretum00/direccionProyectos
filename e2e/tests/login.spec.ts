import { expect, test } from '@playwright/test';
import { simularBackend } from './api-simulada';

test.describe('Inicio de sesión', () => {
  test('sin sesión, la web lleva a la pantalla de login', async ({ page }) => {
    await simularBackend(page);
    await page.goto('/');
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('heading', { name: 'Acceso al asistente' })).toBeVisible();
  });

  test('con usuario y contraseña correctos entra al asistente', async ({ page }) => {
    await simularBackend(page);
    await page.goto('/login');
    await page.locator('#username').fill('equipo3_prueba');
    await page.locator('#password').fill('clave-correcta-1');
    await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click();

    await expect(page.getByText('¿En qué puedo ayudarte?')).toBeVisible();
    await expect(page.getByText('equipo3_prueba').first()).toBeVisible();
  });

  test('con contraseña incorrecta muestra el error y no entra', async ({ page }) => {
    await simularBackend(page);
    await page.goto('/login');
    await page.locator('#username').fill('equipo3_prueba');
    await page.locator('#password').fill('clave-mala-123');
    await page.getByRole('button', { name: 'Iniciar sesión', exact: true }).click();

    await expect(page.getByText('Usuario o contraseña incorrectos.').first()).toBeVisible();
    await expect(page).toHaveURL(/\/login$/);
  });
});
