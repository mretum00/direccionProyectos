# Verificación de cierre — 04/12/2026

Registro de las comprobaciones ejecutadas para cerrar las tareas de frontend, integración y gestión de errores. Cada resultado está vinculado al build verificado.

## Build verificado

| Elemento | Valor |
|---|---|
| Commit | `main@c55ac62` (A-276, merge de `feature/docker`) + cambios de este registro sin confirmar |
| Despliegue | `docker compose up -d --build` en local |
| Imagen backend | `direccionproyectos-backend` `1b13dd677fc5` |
| Imagen frontend | `direccionproyectos-frontend` `3023b2068499` |
| LLM | `openai/gpt-oss-20b` vía Groq (ver bloqueo más abajo) |

## Resultados

| Comprobación | Comando | Resultado |
|---|---|---|
| Tipos frontend | `npm run typecheck` | OK |
| Lint frontend | `npm run lint` | OK |
| Build frontend | `npm run build` | OK |
| Pruebas unitarias backend | `pytest` (en la imagen del backend) | **293 OK**, 0 fallos |
| Pruebas de integración backend | `pytest -m integration` | **5 OK**, 0 fallos |
| Extremo a extremo (API desplegada) | `python backend/evaluation/e2e_verificacion.py` | **23/27 OK**; 4 fallos por la clave de Groq |
| Pantallas (móvil 375 px, tablet 768 px, escritorio) | Navegador, comprobación de desbordes y navegación | Sin desbordamiento horizontal; 2 correcciones aplicadas |

El detalle de cada caso extremo a extremo está en [`backend/evaluation/e2e_verificacion_resultado.json`](../backend/evaluation/e2e_verificacion_resultado.json).

### Casos extremo a extremo

- **OK:** catálogo (31 documentos) y apertura de PDF real; PDF inexistente → 404; alta, alta duplicada (409), contraseña corta (422), login erróneo (401), login y `/me`; chat sin token (401), cuerpo vacío y consulta vacía (422); aclaración de versión sin LLM; pregunta fuera de dominio marcada como evidencia insuficiente; historial guardado; aislamiento entre usuarios (lectura y escritura en conversación ajena → 404, historial ajeno vacío); usuario sin rol admin → 403; logout invalida el token; el historial persiste al volver a iniciar sesión.
- **FALLO (E2E-15 a E2E-18):** las cuatro consultas técnicas reales devuelven **503** «El servicio de IA no está disponible por un problema de configuración». El log del backend muestra `groq.AuthenticationError 401 invalid_api_key`: la `GROQ_API_KEY` del `.env` no es válida. El error se gestiona correctamente (mensaje controlado, sin caída), pero impide comprobar respuestas reales con referencias.
- **Retest (04/12/2026):** se sustituyó la clave por una nueva facilitada por el equipo y se recreó el backend. Resultado idéntico (23/27): la propia API de Groq (`GET /openai/v1/models`) rechaza también la nueva clave con **401**. Hay que generar una clave nueva y activa.

## Correcciones aplicadas en esta revisión

| Hallazgo | Corrección | Fichero |
|---|---|---|
| En móvil, los metadatos de cada documento se partían palabra a palabra («Todas / las / versiones») | La fila pasa a otra línea completa (`flex-wrap`, sin partir) y el nombre completo aparece como tooltip | `frontend/src/components/ui/PageLayout.tsx` |
| En móvil, el botón de menú y los iconos de navegación no tenían nombre accesible | `aria-label`, `title` y `aria-current` en la navegación | `frontend/src/components/ui/Header.tsx` |

Tras las correcciones: typecheck y lint OK, imagen del frontend reconstruida y verificada en 375 px y 768 px.

## Tarea 11 (semana 7): automatización de pruebas de la web y la API — parte del Equipo 3

| Entregable | Ubicación | Resultado (04/12/2026) |
|---|---|---|
| Pruebas de la interfaz con Playwright (backend simulado) | `frontend/tests/e2e/*.spec.ts` | **60 OK**, 0 fallos, 2 omitidas a propósito (casos solo de escritorio o solo de móvil); 31 pruebas × escritorio y móvil (07/12: +2 de la política de privacidad) |
| Prueba de humo contra la aplicación desplegada | `frontend/tests/e2e/real/stack-real.spec.ts` | Registro e inicio de sesión reales: OK. Catálogo real y PDF: OK. Consulta real con referencias: **FALLO por la clave de Groq** |
| Pruebas de la API desplegada | `backend/evaluation/e2e_verificacion.py` | 23/27 (los 4 fallos son la clave de Groq) |
| GitHub Actions | `.github/workflows/pruebas.yml` | Preparado pero **no subido**: hace falta un token con permiso `workflow` |
| Instrucciones | `README.md`, sección 12 | Actualizado |
| Informe | `frontend/playwright-report/` y `frontend/test-results/resultados.json` | Generado (no se sube al repositorio; en CI se adjunta como artefacto) |

Las pruebas de Playwright detectaron y se corrigieron:

- **Móvil:** en las tarjetas de referencias el nombre del documento se quedaba sin ancho y no se veía qué documento se citaba (`SourceCard.tsx`).
- **Accesibilidad:** los modales (detalle de la fuente, confirmación, búsqueda) no se anunciaban como diálogo, el botón × no tenía nombre y no se cerraban con Escape (`Modal.tsx`).

Nota de entorno: en este equipo, Smart App Control de Windows bloquea los binarios nativos que instala npm (Rollup y Chromium de Playwright). Las pruebas se ejecutaron en la imagen oficial `mcr.microsoft.com/playwright:v1.65.2-noble`, equivalente al entorno de GitHub Actions.

## Contraste con el seguimiento en Drive («tareas semanales», Equipo 3)

| Tarea (semana) | Estado en el documento | Estado verificado en este build |
|---|---|---|
| S5 · Finalizar diseño de la web | Finalizado | Build OK; falta la aceptación visual con E4 |
| S5 · Corregir problemas de funcionamiento | Finalizado | Errores controlados OK; 2 fallos visuales de móvil corregidos hoy |
| S5 · Mejorar la experiencia de usuario | Finalizado | Sin desbordes en 375/768 px; cabecera apretada en tablet; falta prueba con usuarios |
| S6 · Integración completa de componentes | En proceso | **Bloqueada** por la clave de Groq (E2E-15 a E2E-18) |
| S6 · Registro e inicio de sesión | En proceso (en el documento) | **Funciona**: E2E-05 a E2E-10, E2E-21 a E2E-28; contraseñas con hash (`backend/services/auth.py`) |
| S6 · Gestión de errores y cierre de funcionalidades | En proceso | Errores 401/404/409/422/503 con mensajes comprensibles; catálogo y PDF reales; falta el retest de consultas reales |

El documento de Drive conserva el texto antiguo de la S6 para el registro e inicio de sesión («En proceso»). Conviene actualizarlo a «Completado» y enlazar este informe.

## Pendiente para cerrar

1. **Renovar la clave de Groq** en `.env` (console.groq.com → API Keys), `docker compose up -d` y volver a ejecutar `python backend/evaluation/e2e_verificacion.py --build <id>`. Con 27/27 OK quedan acreditadas las consultas reales con referencias (E2E-15 a E2E-18).
2. **Tablet (768 px):** la cabecera queda apretada (el subtítulo del logo ocupa tres líneas y «Configurar consulta» se parte). No bloquea el uso; conviene ocultar el logo de la cabecera entre 640 y 1023 px o acortar el texto del selector.
3. **Validación con usuarios:** falta una sesión con usuarios reales (navegación y presentación de respuestas) y su registro de hallazgos; no se puede automatizar.
4. **Aceptación visual con E4:** revisión conjunta del diseño acordado sobre este build.
5. **Mejoras de sesión (tarea de autenticación, ya completada):** el token no caduca automáticamente (ver `docs/API_CONTRACT.md`). Registrar la caducidad de sesiones como mejora aparte, sin reabrir el hito.

Las pruebas extremo a extremo crean cuentas `e2e-a-*`, `e2e-b-*` y `e2e-ui-*` en la base local del contenedor (volumen `app_data`); no afectan a otros entornos.
