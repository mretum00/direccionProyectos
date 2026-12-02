import { expect, test } from '@playwright/test';
import { DOCUMENTOS, conSesionIniciada, simularBackend } from './api-simulada';

test('la sección Documentación lista los documentos indexados', async ({ page }) => {
  await conSesionIniciada(page);
  await simularBackend(page);

  await page.goto('/');
  await page.getByRole('button', { name: 'Documentación', exact: true }).click();

  await expect(page.getByText('Documentos técnicos indexados en el sistema')).toBeVisible();
  for (const doc of DOCUMENTOS) {
    await expect(page.getByText(doc.filename).first()).toBeVisible();
  }
  await expect(page.getByText('Procesado')).toHaveCount(DOCUMENTOS.length);
});
