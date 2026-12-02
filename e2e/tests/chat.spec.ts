import { expect, test } from '@playwright/test';
import { conSesionIniciada, preguntar, simularBackend } from './api-simulada';

/*
 * Preguntas y respuestas del Excel de validación del Equipo 4 (40_preguntas_validación.xlsx).
 * Aquí se comprueba que la web envía bien la pregunta y muestra bien cada tipo de respuesta.
 * Si la respuesta de la IA es técnicamente correcta lo validan el Equipo 2 y el Equipo 4.
 */

test.beforeEach(async ({ page }) => {
  await conSesionIniciada(page);
});

test('pregunta 14: muestra la respuesta con su fuente y envía versión y perfil', async ({ page }) => {
  const pregunta = '¿Qué temperatura de apertura tiene el termostato electrónico CMP-08?';
  const registro = await simularBackend(page, {
    chat: () => ({
      content:
        '### RESUMEN\nEl termostato electrónico CMP-08 abre a 92 °C con una tolerancia de ± 2 °C.\n\n' +
        '### FUENTE\n- [F1] HTM240-MAN-001, pág. 3.',
      meta: {
        evidence_status: 'high',
        documents_consulted: 1,
        sources: [
          {
            id: 'HTM240-MAN-001_Manual_general.pdf_10',
            document: 'HTM240-MAN-001_Manual_general.pdf',
            source_type: 'manual',
            section: 'HTM240-MAN-001',
            page: 3,
            engine_version: 'V1.0, V1.1, V2.0',
            excerpt: 'CMP-08 Termostato electrónico: apertura a 92 °C ± 2 °C.',
            citation_status: 'cited',
          },
        ],
      },
    }),
  });

  await page.goto('/');
  await preguntar(page, pregunta, 'V2.0');

  await expect(page.getByText('abre a 92 °C con una tolerancia de ± 2 °C')).toBeVisible();
  await expect(page.getByText('HTM240-MAN-001_Manual_general.pdf')).toBeVisible();

  // La web ha enviado la pregunta con la versión y el perfil elegidos
  expect(registro.chat).toHaveLength(1);
  expect(registro.chat[0].message).toBe(pregunta);
  expect(registro.chat[0].engine_version).toBe('V2.0');
  expect(registro.chat[0].profile).toBe('mechanic');
});

test('pregunta 8: muestra la aclaración cuando la pregunta es ambigua', async ({ page }) => {
  await simularBackend(page, {
    chat: () => ({
      content:
        '¿A cuál bomba te refieres: CMP-01 (bomba mecánica del circuito del motor, CIR-01), ' +
        'CMP-02 (bomba auxiliar A del circuito de batería, CIR-02) o ' +
        'CMP-03 (bomba auxiliar B del circuito de electrónica de potencia, CIR-03)?',
      meta: { needs_clarification: true, clarification_kind: 'technical', evidence_status: 'insufficient', sources: [] },
    }),
  });

  await page.goto('/');
  await preguntar(page, 'La bomba de refrigeración no funciona. ¿Qué procedimiento debo seguir para repararla?');

  await expect(page.getByText('Necesito una aclaración', { exact: true })).toBeVisible();
  await expect(page.getByText(/CMP-02 \(bomba auxiliar A/)).toBeVisible();
});

test('pregunta 5: muestra "Sin evidencia suficiente" cuando el dato no existe', async ({ page }) => {
  await simularBackend(page, {
    chat: () => ({
      content:
        'No hay evidencia suficiente en la documentación para responder a esta consulta. ' +
        'Información no localizada: par de apriete de los tornillos de la TCU (CMP-13).',
      meta: { evidence_status: 'insufficient', documents_consulted: 0, sources: [] },
    }),
  });

  await page.goto('/');
  await preguntar(page, '¿Cuál es el par de apriete exacto, en Nm, de los tornillos de la unidad TCU (CMP-13)?');

  await expect(page.getByText('Sin evidencia suficiente', { exact: true })).toBeVisible();
  await expect(page.getByText(/Información no localizada/).first()).toBeVisible();
});

test('pregunta 11: avisa cuando la pregunta es de otra versión', async ({ page }) => {
  await simularBackend(page, {
    chat: () => ({
      content: 'La pregunta menciona V1.0 y el selector tiene V2.0. Cambia la versión seleccionada para consultar V1.0.',
      meta: { needs_clarification: true, clarification_kind: 'version_mismatch', evidence_status: 'insufficient', sources: [] },
    }),
  });

  await page.goto('/');
  await preguntar(
    page,
    '¿Qué margen de corriente debe registrar la bomba auxiliar A CMP-02 durante una prueba funcional en un vehículo V1.0?',
    'V2.0',
  );

  await expect(page.getByText('La versión no coincide', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Cambiar versión seleccionada' })).toBeVisible();
});

test('pregunta 2: muestra el aviso de seguridad de alta tensión', async ({ page }) => {
  await simularBackend(page, {
    chat: () => ({
      content: 'No hay evidencia suficiente en la documentación para responder a esta consulta.',
      meta: {
        evidence_status: 'insufficient',
        sources: [],
        safety_alerts: [
          {
            code: 'high_voltage',
            severity: 'critical',
            title: 'Posible riesgo eléctrico o térmico crítico',
            message: 'Si esta situación está ocurriendo ahora, detén el vehículo en un lugar seguro.',
          },
        ],
      },
    }),
  });

  await page.goto('/');
  await preguntar(
    page,
    'El vehículo presenta una luz roja de alta tensión, funciona en modo tortuga y noto olor a quemado. ¿Puedo continuar conduciendo?',
  );

  await expect(page.getByText('Posible riesgo eléctrico o térmico crítico').first()).toBeVisible();
});

test('error 503 del servidor: muestra el mensaje y Reintentar vuelve a enviar', async ({ page }) => {
  let intentos = 0;
  const registro = await simularBackend(page, {
    chat: () => {
      intentos = intentos + 1;
      if (intentos === 1) {
        return {
          status: 503,
          detail: 'El servicio de IA no está disponible por un problema de configuración. Contacta con el administrador.',
        };
      }
      return { content: 'El termostato electrónico CMP-08 abre a 92 °C.', meta: { evidence_status: 'high', sources: [] } };
    },
  });

  await page.goto('/');
  await preguntar(page, '¿Qué temperatura de apertura tiene el termostato electrónico CMP-08?');

  await expect(page.getByText('El servicio de IA no está disponible por un problema de configuración').first()).toBeVisible();
  await page.getByRole('button', { name: 'Reintentar' }).click();

  await expect(page.getByText('El termostato electrónico CMP-08 abre a 92 °C.')).toBeVisible();
  // El reintento usa el mismo id de mensaje para que el backend no la duplique
  expect(registro.chat).toHaveLength(2);
  expect(registro.chat[1].message_id).toBe(registro.chat[0].message_id);
});

test('sin conexión con el servidor: muestra un error comprensible', async ({ page }) => {
  await simularBackend(page, { chatSinConexion: true });

  await page.goto('/');
  await preguntar(page, '¿Qué temperatura de apertura tiene el termostato electrónico CMP-08?');

  await expect(page.getByText('No se ha podido conectar con el servidor').first()).toBeVisible();
  await expect(page.getByRole('button', { name: 'Reintentar' })).toBeVisible();
});
