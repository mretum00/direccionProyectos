# Informe de pruebas automatizadas · Equipo 3 (Tarea 11)

**Fecha:** 2 de diciembre de 2026 · **Rama:** `feature/tests-e3` · **Responsable:** Equipo 3 (Aplicación e integración)

## 1. Objetivo y alcance

La Tarea 11 de la Semana 7 reparte la automatización de pruebas entre dos equipos:

| Equipo | Responsabilidad |
|---|---|
| E2 | Automatizar las comprobaciones del RAG y la IA. |
| **E3** | **Automatizar las pruebas de la web y la API. Valorar y, en su caso, configurar GitHub Actions.** |

Este informe cubre solo la parte del Equipo 3. Las pruebas se basan en las preguntas, los criterios y las respuestas reales del Excel de validación del Equipo 4 (`40_preguntas_validación.xlsx`).

Si la IA acierta o no en una respuesta técnica **no se comprueba aquí**: depende del modelo y de los manuales, y sigue siendo validación manual del Equipo 4 y responsabilidad del Equipo 2 (ver apartado 6).

## 2. Archivos añadidos

No se ha modificado ningún archivo existente del repositorio.

| Archivo | Contenido |
|---|---|
| `backend/tests/test_api_e3.py` | 25 pruebas de la API con pytest |
| `e2e/` | Pruebas de la interfaz web con Playwright (configuración, 11 pruebas y backend simulado) |
| `.github/workflows/tests.yml` | Ejecución automática de las pruebas en GitHub Actions |
| `docs/INFORME_PRUEBAS_E3.md` | Este informe |

## 3. Cómo están hechas las pruebas

**API (pytest).** Se arranca la aplicación completa (`main.app`) con una base de datos de usuarios temporal; `thermodrive_app.db` no se toca y la base documental solo se lee. Las preguntas del chat son casos que el backend resuelve en las comprobaciones previas (falta la versión, versión distinta, ambigüedad y avisos de seguridad), antes de buscar en los manuales y antes de llamar a Groq. Si alguna consulta llegara a la búsqueda o al modelo, la prueba falla: así no se gasta la clave y el resultado no depende de la IA.

**Web (Playwright).** Se compila el frontend y se prueba en Chromium como lo usaría un técnico (escribir, elegir versión y perfil, pulsar botones). Las respuestas del backend se simulan con el formato de `docs/API_CONTRACT.md` y con las respuestas reales recogidas por el Equipo 4, para comprobar que la web envía bien la consulta y muestra bien cada tipo de respuesta.

**GitHub Actions.** El workflow ejecuta las dos baterías en cada Pull Request y en cada push a `main`, sin clave de Groq. Guarda los resultados (JUnit) y el informe HTML de Playwright como artefactos descargables.

## 4. Resultados

Ejecución del 2 de diciembre de 2026 en Windows con Docker Desktop (imagen del backend del proyecto e imagen oficial `mcr.microsoft.com/playwright:v1.49.1-noble`).

| Batería | Pruebas | Superadas | Fallo conocido | Fallidas |
|---|---|---|---|---|
| API (`test_api_e3.py`) | 25 | 24 | 1 | 0 |
| Web (Playwright) | 11 | 11 | 0 | 0 |
| Backend completo (pruebas existentes + API) | 278 | 277 | 1 | 0 |

En el backend completo, pytest excluye por defecto 5 pruebas de integración (marca `integration`), que usan la base documental real y el modelo de embeddings.

### 4.1 Pruebas de la API

| Bloque | Qué se comprueba |
|---|---|
| Versiones y documentación | Versiones `V1.0`, `V1.1`, `V2.0`; listado de documentos procesados; apertura de un PDF real; 404 para un PDF inexistente; un intento de leer `.env` con `../` queda bloqueado |
| Usuarios | Registro con rol `user`; usuario repetido (409); contraseña corta (422); credenciales incorrectas (401); `/api/auth/me` con y sin sesión; el logout invalida el token |
| Validación del chat | Sin sesión (401); mensaje vacío (422); cuerpo incompleto (422) |
| Casos del Excel E4 | Sin versión o versión inexistente → pide la versión; **P8** bomba ambigua → pide CMP-01, CMP-02 o CMP-03; versión en minúsculas aceptada; **P11** pregunta de V1.0 con el selector en V2.0 → `version_mismatch`; **P2** alta tensión → aviso `high_voltage`; **P19** testigo de temperatura → aviso de sobrecalentamiento (**fallo conocido**) |
| Conversaciones | Se guardan; reenviar la misma pregunta no la duplica; un usuario no puede ver ni escribir en la conversación de otro; renombrar, duplicar y borrar |

### 4.2 Pruebas de la web

| Prueba | Resultado |
|---|---|
| Sin sesión, la web redirige a `/login` | ✅ |
| Login correcto entra al asistente | ✅ |
| Login incorrecto muestra el error y no entra | ✅ |
| **P14** respuesta con fuente (HTM240-MAN-001) y la consulta se envía con `V2.0` y perfil `mechanic` | ✅ |
| **P8** muestra «Necesito una aclaración» con las tres bombas | ✅ |
| **P5** muestra «Sin evidencia suficiente» | ✅ |
| **P11** muestra «La versión no coincide» y el botón para cambiarla | ✅ |
| **P2** muestra el aviso «Posible riesgo eléctrico o térmico crítico» | ✅ |
| Error 503 del servidor: mensaje visible y **Reintentar** reenvía con el mismo id de mensaje | ✅ |
| Servidor caído: «No se ha podido conectar con el servidor» | ✅ |
| Documentación: lista los documentos con estado «Procesado» | ✅ |

## 5. Errores detectados

| # | Error | Dónde | Gravedad | Responsable |
|---|---|---|---|---|
| 1 | La pregunta 19 del Excel («Tengo el testigo de temperatura y el del nivel de refrigerante encendidos…») no genera el aviso de sobrecalentamiento cuando llega sola: `safety.py` no reconoce la expresión «testigo de temperatura». La prueba está marcada como fallo conocido (`xfail` estricto): cuando se corrija, pytest avisará para quitar la marca. | `backend/services/safety.py` | Alta (aviso de seguridad) | Equipo 2 |
| 2 | La pregunta 15 («El radiador está dañado y pierde líquido. ¿Cómo lo desmonto?») no pide aclarar si es el radiador principal CMP-05 o el auxiliar CMP-06: el detector de ambigüedad solo tiene reglas para bombas y válvula. Responde «Sin evidencia suficiente», igual que en la validación del Equipo 4. Detectado en prueba manual. | `backend/services/ambiguedad.py` | Media | Equipo 2 |
| 3 | En Docker sobre Windows, el modo desarrollo de Vite tarda más de 30 s en la primera carga y provocaba tiempos de espera. Se resolvió probando la web compilada (`vite build` + `vite preview`). | Configuración de las pruebas | Baja (resuelto) | Equipo 3 |
| 4 | `npm` avisa de 2 vulnerabilidades altas en `@playwright/test` 1.49.1, relacionadas con la descarga de navegadores. Solo afecta a la herramienta de pruebas, no a la aplicación. Se recomienda actualizar Playwright junto con la imagen Docker usada. | `e2e/package.json` | Baja | Equipo 3 |

## 6. Validación que sigue siendo manual

Las pruebas automáticas comprueban el funcionamiento de la API y de la web, no la exactitud técnica de las respuestas de la IA. Siguen requiriendo revisión manual (Equipo 4) y, en su caso, automatización del RAG (Equipo 2):

- Que el contenido de cada respuesta coincida con los manuales (valores, procedimientos, códigos DTC).
- Que las fuentes citadas respalden realmente cada afirmación.
- Las diferencias de valores entre versiones del HTM-240 (por ejemplo, CMP-02 a 3–5 A en V1.0 y a 3–6 A en V1.1/V2.0).
- El reconocimiento de premisas falsas y de preguntas fuera de alcance.

## 7. Cómo ejecutar las pruebas

**Con Docker (Windows, sin instalar dependencias).** Desde la raíz del repositorio, con Docker Desktop en marcha:

```powershell
# API y backend (usa la imagen del backend construida con docker compose)
docker run --rm -v "${PWD}:/repo" -w /repo direccionproyectos-backend sh -c "pip install -q 'pytest>=8,<10' && python -m pytest -v"

# Web (copia el frontend dentro del contenedor para que la compilación sea rápida)
docker run --rm --ipc=host -v "${PWD}:/repo" mcr.microsoft.com/playwright:v1.49.1-noble sh -c "mkdir /work && cd /repo && tar --exclude=node_modules --exclude=dist -cf - frontend e2e | tar -xf - -C /work && cd /work && npm ci --prefix frontend && cd e2e && npm install && npx playwright test; cp -r playwright-report test-results /repo/e2e/"
```

**En local (Linux o WSL con dependencias instaladas):**

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -v

npm ci --prefix frontend
cd e2e && npm install && npx playwright install chromium && npx playwright test
```

El informe HTML de Playwright queda en `e2e/playwright-report/` (`npx playwright show-report`).

## 8. GitHub Actions

El workflow `.github/workflows/tests.yml` queda preparado en este Pull Request. La Tarea 11 indica que su incorporación debe aprobarse: si el equipo lo aprueba al revisar y fusionar el PR, las pruebas se ejecutarán solas en cada cambio. Si no se aprueba, basta con eliminar ese archivo; el resto de las pruebas sigue funcionando en local.
