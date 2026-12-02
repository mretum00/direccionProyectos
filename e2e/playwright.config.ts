import { defineConfig, devices } from '@playwright/test';

/**
 * Pruebas de la web (Tarea 11, Equipo 3).
 *
 * Arranca el frontend con Vite y prueba la interfaz real en Chromium.
 * Las respuestas del backend se simulan en cada prueba (ver tests/api-simulada.ts),
 * así no hace falta el backend ni la clave de Groq.
 */
export default defineConfig({
  testDir: './tests',
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  reporter: [
    ['list'],
    ['html', { open: 'never' }],
    ['junit', { outputFile: 'test-results/resultados-e2e.xml' }],
  ],
  use: {
    baseURL: 'http://localhost:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    // Se compila la web una vez y se sirve ya compilada: carga al instante (el modo dev de Vite
    // compila en el primer acceso y en Docker sobre una carpeta de Windows tarda más de 30 s).
    command: 'npm --prefix ../frontend run build && npm --prefix ../frontend run preview -- --port 5173 --strictPort',
    url: 'http://localhost:5173',
    reuseExistingServer: !process.env.CI,
    timeout: 180_000,
    env: { VITE_API_URL: 'http://localhost:8000' },
  },
});
