import { defineConfig, devices } from '@playwright/test';

/**
 * Pruebas de la interfaz web con Playwright. Dos modos:
 *
 * - Por defecto (proyectos "web-escritorio" y "web-movil"): la web se compila y habla con un backend
 *   simulado dentro del navegador (tests/e2e/support/fakeBackend.ts). Son deterministas, no necesitan
 *   Python, Groq ni Docker y son las que se ejecutan en GitHub Actions.
 * - Con E2E_REAL_URL definida (proyecto "real"): prueba de humo contra la aplicación ya desplegada,
 *   p. ej. http://localhost:5173 tras `docker compose up`. Usa el backend, el RAG y Groq de verdad.
 */
// Debe coincidir con MOCK_API de tests/e2e/support/fakeBackend.ts.
const MOCK_API = 'http://api.mock';
const PORT = 4173;
const realUrl = process.env.E2E_REAL_URL;
const REAL_TESTS = /[\\/]real[\\/].*\.spec\.ts$/;

export default defineConfig({
  testDir: './tests/e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: [
    ['list'],
    ['html', { outputFolder: 'playwright-report', open: 'never' }],
    ['json', { outputFile: 'test-results/resultados.json' }],
  ],
  use: {
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    locale: 'es-ES',
  },
  projects: realUrl
    ? [{ name: 'real', testMatch: REAL_TESTS, use: { ...devices['Desktop Chrome'], baseURL: realUrl } }]
    : [
        {
          name: 'web-escritorio',
          testIgnore: REAL_TESTS,
          use: { ...devices['Desktop Chrome'], baseURL: `http://localhost:${PORT}` },
        },
        {
          name: 'web-movil',
          testIgnore: REAL_TESTS,
          use: { ...devices['Pixel 7'], baseURL: `http://localhost:${PORT}` },
        },
      ],
  // La web se compila apuntando al backend simulado; las variables de entorno ya definidas
  // tienen prioridad sobre el .env de la raíz.
  webServer: realUrl
    ? undefined
    : {
        command: `npm run build && npm run preview -- --port ${PORT} --strictPort`,
        url: `http://localhost:${PORT}`,
        reuseExistingServer: !process.env.CI,
        timeout: 180_000,
        env: { VITE_API_URL: MOCK_API },
      },
});
