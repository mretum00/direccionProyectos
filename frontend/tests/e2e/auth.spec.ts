import { test, expect, PASSWORD } from './support/fakeBackend';

test.describe('Autenticación', () => {
  test('sin sesión, cualquier ruta lleva al inicio de sesión', async ({ page }) => {
    await page.goto('/');
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByRole('heading', { name: 'Acceso al asistente' })).toBeVisible();
  });

  test('el registro valida los campos antes de enviar', async ({ page }) => {
    await page.goto('/register');
    await page.getByLabel('Usuario').fill('nuevo');
    await page.locator('#password').fill('corta');
    await page.getByRole('button', { name: 'Crear cuenta' }).click();
    await expect(page.getByText('La contraseña debe tener entre 8 y 128 caracteres.')).toBeVisible();

    await page.locator('#password').fill('una-clave-larga');
    await page.locator('#confirm-password').fill('otra-clave-larga');
    await page.getByRole('button', { name: 'Crear cuenta' }).click();
    await expect(page.getByText('Las contraseñas no coinciden.')).toBeVisible();
  });

  test('alta, inicio de sesión y cierre de sesión', async ({ page, api }) => {
    await page.goto('/register');
    await page.getByLabel('Usuario').fill('mecanico7');
    await page.locator('#password').fill(PASSWORD);
    await page.locator('#confirm-password').fill(PASSWORD);
    await expect(page.getByText('Las contraseñas coinciden.')).toBeVisible();
    await page.getByRole('button', { name: 'Crear cuenta' }).click();

    // Vuelve al login con el usuario ya escrito.
    await expect(page.getByText('Cuenta creada')).toBeVisible();
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByLabel('Usuario')).toHaveValue('mecanico7');
    expect(api.conversationsOf('mecanico7')).toEqual([]);

    await page.locator('#password').fill(PASSWORD);
    await page.getByRole('button', { name: 'Iniciar sesión' }).click();
    await expect(page.getByRole('heading', { name: '¿En qué puedo ayudarte?' })).toBeVisible();
    await expect(page).toHaveURL(/\/$/);

    await page.getByRole('button', { name: 'Cerrar sesión' }).click();
    await expect(page.getByRole('heading', { name: 'Acceso al asistente' })).toBeVisible();
    await expect(page.getByText('Has cerrado sesión correctamente.')).toBeVisible();
    expect(await page.evaluate(() => localStorage.getItem('arsoft_session'))).toBeNull();
  });

  test('usuario duplicado: el error aparece bajo el campo', async ({ page, api }) => {
    api.addUser('repetido', PASSWORD);
    await page.goto('/register');
    await page.getByLabel('Usuario').fill('repetido');
    await page.locator('#password').fill(PASSWORD);
    await page.locator('#confirm-password').fill(PASSWORD);
    await page.getByRole('button', { name: 'Crear cuenta' }).click();
    await expect(page.getByText('Ese usuario ya existe. Prueba con otro.')).toBeVisible();
  });

  test('contraseña incorrecta: aviso claro y campo vacío', async ({ page, api }) => {
    api.addUser('tecnico', PASSWORD);
    await page.goto('/login');
    await page.getByLabel('Usuario').fill('tecnico');
    await page.locator('#password').fill('no-es-esta');
    await page.getByRole('button', { name: 'Iniciar sesión' }).click();
    await expect(page.getByText('Usuario o contraseña incorrectos.')).toBeVisible();
    await expect(page.locator('#password')).toHaveValue('');
  });

  test('servidor caído al iniciar sesión: mensaje de sin conexión', async ({ page, api }) => {
    api.fail(/^\/api\/auth\/login$/, 'offline');
    await page.goto('/login');
    await page.getByLabel('Usuario').fill('tecnico');
    await page.locator('#password').fill(PASSWORD);
    await page.getByRole('button', { name: 'Iniciar sesión' }).click();
    await expect(page.getByText('Sin conexión con el servidor')).toBeVisible();
  });

  test('si la sesión deja de ser válida, vuelve al login con aviso', async ({ page, api, signIn }) => {
    await signIn('sesion-caducada');
    api.revokeAllTokens();
    await page.reload();
    await expect(page.getByRole('heading', { name: 'Acceso al asistente' })).toBeVisible();
    await expect(page.getByText('Vuelve a iniciar sesión.')).toBeVisible();
  });

  test('solo el administrador ve el panel de administración', async ({ page, signIn }) => {
    await signIn('jefe', 'admin');
    await page.getByRole('button', { name: 'Administración' }).click();
    await expect(page.getByRole('button', { name: 'Administración' })).toHaveAttribute('aria-current', 'page');
  });

  test('un usuario normal no ve el panel de administración', async ({ page, signIn }) => {
    await signIn('normal');
    await expect(page.getByRole('button', { name: 'Documentación' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Administración' })).toHaveCount(0);
  });
});
