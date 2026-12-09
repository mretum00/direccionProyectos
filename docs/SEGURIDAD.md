# Revisión de seguridad web — registro de hallazgos (tarea 3-26)

**Fecha:** 9 de diciembre de 2026 · **Base revisada:** `main` en `347668c` · **Rama con las correcciones:** `chore/3-35-3-26-repo-seguridad`
**Alcance:** autenticación, permisos, sesiones, privacidad y exposición de datos del backend (FastAPI), del frontend (React) y del despliegue con Docker. Continúa las revisiones de las tareas 3-27 (PR #17) y 3-33 (PR #18).

## Escala de severidad

| Severidad | Criterio |
|---|---|
| **Alta** | Permite acceder a datos o recursos de terceros, o compromete un secreto, sin requisitos especiales. |
| **Media** | Explotable con algo de esfuerzo (fuerza bruta, otra vulnerabilidad previa) o con impacto limitado a una cuenta. |
| **Baja** | Endurecimiento recomendado; impacto bajo o condiciones poco probables en el prototipo. |
| **Info** | Decisión de diseño documentada; no requiere cambio. |

Estados: **Corregido** (cambio en esta rama o en una PR anterior), **Aceptado** (riesgo asumido para el prototipo, con motivo), **Abierto** (requiere una acción fuera del código).

## Resumen

| ID | Área | Hallazgo | Severidad | Estado |
|---|---|---|---|---|
| S-01 | Secretos | Clave de Groq en un documento de la carpeta compartida de Drive | Alta | Abierto |
| S-02 | Autenticación | Sin límite de intentos en el inicio de sesión | Media | Corregido |
| S-03 | Sesiones | Token de sesión en `localStorage` | Media | Aceptado |
| S-04 | Exposición de datos | Manuales y lista de documentos accesibles sin sesión | Baja | Aceptado |
| S-05 | Disponibilidad / coste | Preguntas sin longitud máxima | Baja | Corregido |
| S-06 | Cabeceras HTTP | nginx sin cabeceras de seguridad y anunciando su versión | Baja | Corregido |
| S-07 | Exposición de datos | Documentación interactiva de la API (`/docs`, `/openapi.json`) pública | Baja | Aceptado |
| S-08 | Privacidad | El registro de auditoría guarda el texto de las preguntas sin plazo de borrado | Baja | Aceptado |
| S-09 | Transporte | El despliegue con Docker sirve HTTP sin cifrar | Baja | Aceptado |
| S-10 | CORS | `allow_methods` y `allow_headers` abiertos | Info | Aceptado |
| S-11 | Registro | Registro público abierto a cualquiera | Info | Aceptado |

## Hallazgos

### S-01 · Clave de Groq en la carpeta compartida de Drive — Alta — Abierto

- **Evidencia:** en la raíz de la carpeta compartida de Dirección de Proyectos hay un documento de Google llamado «Clave GROQ». Cualquiera con acceso a la carpeta puede leer la clave y consumir la cuota del proyecto.
- **Comprobaciones realizadas:** el repositorio no contiene la clave. `.env` está en `.gitignore` y `.dockerignore`, `.env.example` no lleva valor, y la revisión del 7/12 no encontró patrones de claves en el historial de `origin/main`. La clave del `.env` local fue rechazada por Groq el 3/12 (`provider_authentication`).
- **Recomendación:** rotar la clave en la consola de Groq, borrar el documento de Drive y repartir la clave nueva por un canal privado. La tarea de Dirección 0-030 debe confirmar que el ZIP de entrega no incluye ese documento ni ningún `.env`.

### S-02 · Sin límite de intentos en el inicio de sesión — Media — Corregido

- **Evidencia:** `POST /api/auth/login` (`backend/api/routers/auth.py`) aceptaba intentos ilimitados. PBKDF2 con 600 000 iteraciones ralentiza cada intento, pero no impedía probar contraseñas comunes.
- **Corrección:** `backend/core/auth.py` cuenta los fallos por pareja (usuario, dirección IP). Tras `LOGIN_MAX_ATTEMPTS` (5) fallos en `LOGIN_LOCKOUT_MINUTES` (15) responde **429** con `Retry-After`, sin comprobar siquiera la contraseña. Un inicio correcto reinicia el contador. La clave incluye la IP para que un tercero no pueda bloquear desde fuera la cuenta de otra persona con solo conocer su usuario.
- **Pruebas:** `test_bloqueo_tras_varios_fallos_de_inicio_de_sesion` y `test_inicio_correcto_reinicia_los_fallos` en `backend/tests/api/test_auth_roles.py`.
- **Riesgo residual:** el contador vive en memoria (se reinicia al reiniciar el backend y no se comparte entre procesos; el backend se ejecuta con un único proceso). Detrás de un proxy o NAT todos los clientes comparten IP: en ese caso, un atacante sí podría bloquear durante 15 minutos una cuenta concreta. Para producción conviene un limitador compartido (Redis o el proxy) y leer la IP real de `X-Forwarded-For` de un proxy de confianza.

### S-03 · Token de sesión en `localStorage` — Media — Aceptado

- **Evidencia:** `frontend/src/services/session.ts` guarda el token en `localStorage`. Un script inyectado en la página (XSS) podría leerlo.
- **Mitigaciones existentes:** React escapa todo el texto; las respuestas del modelo se pintan con `react-markdown` sin `rehype-raw`, por lo que no se interpreta HTML; no se usa `dangerouslySetInnerHTML`. En el servidor solo se guarda el hash SHA-256 del token, que caduca a las 8 h (`SESSION_TTL_HOURS`, PR #18). Cada cuenta tiene una única sesión activa y cerrar sesión invalida el token en el servidor.
- **Motivo de aceptación:** pasar a una cookie `HttpOnly` exige cambiar el contrato de la API y añadir protección CSRF. Queda como mejora para una versión de producción.

### S-04 · Manuales accesibles sin sesión — Baja — Aceptado

- **Evidencia:** `GET /api/documents` y `GET /api/documents/{filename}/file` (`backend/api/routers/documents.py`) no exigen sesión.
- **Comprobaciones realizadas:** la ruta del PDF no se construye con el texto recibido, sino que se busca entre los PDF de la carpeta de manuales, así que `../../.env` devuelve 404 (sin path traversal). No existe ningún endpoint de subida ni de borrado de documentos.
- **Motivo de aceptación:** es documentación técnica de formación, la misma que ya se reparte a los alumnos. El frontend abre el PDF con un enlace normal, que no envía la cabecera `Authorization`. Si los manuales pasan a ser confidenciales, habrá que servirlos con un enlace firmado de corta duración.

### S-05 · Preguntas sin longitud máxima — Baja — Corregido

- **Evidencia:** `ChatRequest.message` (`backend/api/schemas.py`) solo comprobaba que no estuviera vacío. Un texto enorme se enviaba al modelo de embeddings y a Groq, con el consiguiente gasto de tokens y de cuota.
- **Corrección:** máximo de `CHAT_MAX_MESSAGE_CHARS` (2000) caracteres; por encima, la API responde 422. El cuadro de texto del frontend (`MessageInput.tsx`) aplica el mismo límite.
- **Prueba:** `test_rechaza_preguntas_demasiado_largas` en `backend/tests/api/test_chat.py`.

### S-06 · nginx sin cabeceras de seguridad — Baja — Corregido

- **Evidencia:** `frontend/nginx.conf` no enviaba cabeceras de seguridad y anunciaba la versión de nginx.
- **Corrección:** `server_tokens off` y las cabeceras `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` (impide incrustar la app en otra web, *clickjacking*), `Referrer-Policy` y `Permissions-Policy`, repetidas en cada `location` porque nginx no hereda `add_header`.
- **Pendiente recomendado:** una `Content-Security-Policy` estricta. No se añade todavía porque la URL de la API se fija al compilar (`VITE_API_URL`) y una política mal ajustada rompería la app sin que las pruebas lo detecten.

### S-07 · Documentación de la API pública — Baja — Aceptado

- **Evidencia:** FastAPI publica por defecto `/docs`, `/redoc` y `/openapi.json`, que describen todos los endpoints.
- **Motivo de aceptación:** no expone datos y es útil para la evaluación del prototipo. Todos los endpoints con datos exigen sesión. Para producción: `FastAPI(docs_url=None, redoc_url=None, openapi_url=None)`.

### S-08 · Conservación del registro de auditoría — Baja — Aceptado

- **Evidencia:** `backend/core/audit_log.py` escribe en `backend/logs/consultas.jsonl` el texto de cada pregunta junto con el id del usuario. Borrar una conversación no borra sus líneas del registro.
- **Mitigaciones existentes:** no se guarda la respuesta completa ni credenciales; en los errores solo se guarda el tipo de excepción. `backend/logs/` está en `.gitignore` y en `.dockerignore`. La página `/privacidad` lo explica y dice que los registros se conservan hasta que los elimina quien gestiona la instalación.
- **Recomendación:** fijar un plazo de rotación del registro antes de usarlo con datos reales.

### S-09 · HTTP sin cifrar en Docker — Baja — Aceptado

- **Evidencia:** `docker-compose.yml` publica el frontend (5173) y el backend (8000) por HTTP. El token viaja en la cabecera `Authorization`.
- **Motivo de aceptación:** el despliegue con Docker es local (`localhost`). En un servidor real, la app debe ir detrás de un proxy con TLS (HTTPS).

### S-10 · CORS con métodos y cabeceras abiertos — Info — Aceptado

- **Evidencia:** `backend/main.py` usa `allow_methods=["*"]` y `allow_headers=["*"]`.
- **Motivo:** los orígenes sí están limitados (`CORS_ORIGINS`) y no se usan cookies (`allow_credentials` desactivado), así que otra web no puede actuar con la sesión del usuario.

### S-11 · Registro público — Info — Aceptado

- **Evidencia:** `POST /api/auth/register` permite crear cuentas sin invitación.
- **Motivo:** es un requisito del prototipo. Desde la PR #17 el alta pública solo crea cuentas con rol `user`; el primer administrador se crea con `backend/scripts/crear_admin.py`. Un administrador puede desactivar cuentas.

## Controles verificados sin hallazgos

| Control | Evidencia |
|---|---|
| Contraseñas con PBKDF2-SHA256, 600 000 iteraciones y sal aleatoria; comparación en tiempo constante | `backend/core/auth.py` (`hashear_password`, `verificar_password`); `test_contrasena_no_se_guarda_en_claro` |
| No se revela si un usuario existe: se verifica contra un hash falso y el mismo mensaje de error | `iniciar_sesion` (`_HASH_FALSO`); el aviso de cuenta desactivada solo se da tras comprobar la contraseña |
| En la base solo se guarda el hash del token; una sesión por cuenta; caducidad comprobada en el backend | `UserRepository.get_by_token` (filtra `active` y `token_expires_at > now`); PR #18 |
| El registro público no puede crear administradores ni cambiar su rol | PR #17; `backend/tests/api/test_auth_roles.py` |
| El administrador gestiona cuentas, pero no puede leer conversaciones ajenas; no puede quitarse su rol ni dejar el sistema sin administradores | `backend/api/routers/admin.py` |
| Aislamiento de conversaciones: una conversación ajena responde 404, igual que una inexistente | `backend/api/routers/conversations.py`, todas las rutas con `Depends(usuario_actual)` |
| Sin path traversal al servir PDF | `documents._ruta_pdf` |
| Los errores internos devuelven mensajes genéricos, sin trazas | `backend/api/routers/chat.py` (500 «Error interno al procesar la consulta») |
| Secretos fuera de Git y de la imagen; ningún secreto en variables `VITE_` | `.gitignore`, `.dockerignore`; compilación de prueba del 7/12 |
| El contenedor del backend no se ejecuta como root | `backend/Dockerfile` (usuario `app`) |

## Cómo repetir la comprobación

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q backend/tests/api
```
