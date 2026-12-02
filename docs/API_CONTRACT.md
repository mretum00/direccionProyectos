# Contrato de la API de ARSOFT

La API REST de FastAPI se sirve por defecto en `http://localhost:8000`. La referencia generada por el backend está en [Swagger UI](http://localhost:8000/docs) y en [OpenAPI JSON](http://localhost:8000/openapi.json).

Los modelos del servidor están en [`backend/models/schemas.py`](../backend/models/schemas.py). El cliente usa los tipos [`ChatRequest`, `AssistantResponse` y `AnswerMeta`](../frontend/src/types/chat.ts), [`Conversation`](../frontend/src/types/conversation.ts) y llama a la API mediante [`services/api.ts`](../frontend/src/services/api.ts).

## Rutas y autenticación

Las rutas protegidas requieren la cabecera `Authorization: Bearer <token>`, obtenida al iniciar sesión. El token no caduca automáticamente: cerrar sesión, iniciar otra con la misma cuenta o desactivar la cuenta invalida el token anterior.

| Método y ruta | Sesión | Éxito | Resultado |
|---|---|---|---|
| `POST /api/auth/register` | No | 201 | Crea una cuenta activa con rol `user` y devuelve `UserOut`; no inicia sesión. |
| `POST /api/auth/login` | No | 200 | Devuelve `token` y `user`. |
| `GET /api/auth/me` | Sí | 200 | Devuelve el usuario de la sesión. |
| `POST /api/auth/logout` | Sí | 204 | Cierra la sesión; sin cuerpo. |
| `GET /api/admin/users` | Sí, rol `admin` | 200 | Devuelve `{ "users": [...] }` con las cuentas. |
| `PATCH /api/admin/users/{user_id}` | Sí, rol `admin` | 200 | Cambia el rol o el estado activo de una cuenta y devuelve su `UserOut`. |
| `POST /api/chat` | Sí | 200 | Envía una pregunta y devuelve la respuesta y la conversación guardada. |
| `POST /api/chat/{message_id}/cancel` | Sí | 204 | Cancela la consulta o borra la pregunta y su respuesta si ya se guardaron; sin cuerpo. |
| `GET /api/conversations` | Sí | 200 | Devuelve `{ "conversations": [...] }` para la cuenta actual. |
| `GET /api/conversations/{conversation_id}` | Sí | 200 | Devuelve una conversación de la cuenta actual con sus mensajes. |
| `PATCH /api/conversations/{conversation_id}` | Sí | 200 | Actualiza `title`, `favorite` o ambos; devuelve la conversación. |
| `POST /api/conversations/{conversation_id}/duplicate` | Sí | 201 | Devuelve una copia de la conversación. |
| `DELETE /api/conversations/{conversation_id}` | Sí | 204 | Borra la conversación de la cuenta actual; sin cuerpo. |
| `GET /api/versions` | No | 200 | Devuelve las versiones admitidas en `{ "versions": [...] }`. |
| `GET /api/documents` | No | 200 | Devuelve el catálogo indexado en `{ "documents": [...] }`. |
| `GET /api/documents/{filename}/file` | No | 200 | Abre el PDF como `application/pdf`; devuelve 404 si no existe. |

`GET /api/versions` permite comprobar que la API responde, pero no verifica Groq ni la base documental. No existen `GET /api/health` ni `POST /api/conversations`. El chat crea la conversación al guardar el primer intercambio.

## Administración de cuentas

`UserOut` incluye `id`, `username`, `created_at`, `role` (`user` o `admin`) y `active` (booleano). Este objeto se devuelve al registrar una cuenta, al consultar la sesión y en las operaciones de administración. En el login aparece dentro de `user`.

- **Registro y login:** el registro público asigna siempre `role: "user"` y `active: true`. El login devuelve `401` si las credenciales son incorrectas o `403` si son correctas pero la cuenta está desactivada.
- **Cambios de cuenta:** envía a `PATCH /api/admin/users/{user_id}` uno o ambos campos: `role` (`"user"` o `"admin"`) y `active` (`true` o `false`). Los campos omitidos no cambian. Por ejemplo, `{"active": false}` desactiva la cuenta e invalida su sesión sin borrar el historial.
- **Errores de administración:** `401` sin sesión válida; `403` si la cuenta autenticada no es administradora; `404` si la cuenta a editar no existe; `400` si el administrador intenta desactivarse o quitarse su propio rol, o si el cambio dejaría al sistema sin administrador activo.
- **Interfaz:** el panel **Administración** solo se muestra a cuentas con rol `admin` y usa las dos rutas de administración descritas arriba. El backend comprueba el rol independientemente de la interfaz.
- **Límites:** el rol `admin` no permite leer conversaciones ajenas ni gestionar PDF. No existe un rol de Supervisor.

El primer administrador se asigna a una cuenta registrada mediante el [script de administración](../README.md#roles-y-administración-de-cuentas). El campo `profile` de `POST /api/chat` no asigna roles ni concede acceso.

### Ejemplo de `UserOut`

```json
{ "id": 1, "username": "equipo3", "created_at": "2026-12-01T12:32:07.719Z", "role": "admin", "active": true }
```

### Errores de autenticación y administración

| Ruta | HTTP | Motivo |
|---|---|---|
| `POST /api/auth/register` | 409 | El nombre de usuario ya existe. |
| `POST /api/auth/register` | 422 | Usuario de 3 a 50 caracteres sin espacios, o contraseña de menos de 8. Un campo `role` enviado se ignora: la cuenta siempre es `user`. |
| `POST /api/auth/login` | 401 | Usuario o contraseña incorrectos. |
| `POST /api/auth/login` | 403 | Credenciales correctas pero cuenta desactivada. No se crea sesión. |
| Rutas protegidas | 401 | Falta el token o ya no es válido (sesión cerrada, abierta en otro sitio o cuenta desactivada). |
| `/api/admin/users...` | 403 | La cuenta autenticada no tiene rol `admin`. |
| `PATCH /api/admin/users/{user_id}` | 404 | La cuenta indicada no existe. |
| `PATCH /api/admin/users/{user_id}` | 400 | El administrador intenta quitarse su rol o desactivarse, o el cambio dejaría el sistema sin administrador activo. |
| `PATCH /api/admin/users/{user_id}` | 422 | `role` distinto de `user` o `admin`, o `active` no booleano. |

Las operaciones sobre conversaciones ajenas responden `404` también para un administrador: el rol no da acceso a los historiales de otros usuarios.

## POST /api/chat

Envía el cuerpo como `application/json`.

| Campo | Tipo | Requisito |
|---|---|---|
| `conversation_id` | UUID | Obligatorio. Identifica una conversación existente de la cuenta o una nueva. |
| `message_id` | UUID | Obligatorio. Identifica la pregunta. Si la misma pregunta ya tiene respuesta guardada, repetir ambos identificadores devuelve ese intercambio sin duplicarlo. |
| `message` | Texto | Obligatorio. Se rechaza si queda vacío tras quitar espacios al principio y al final. |
| `engine_version` | Texto | Opcional en el backend; por defecto, cadena vacía. La interfaz envía la versión elegida: `V1.0`, `V1.1` o `V2.0`. |
| `profile` | `mechanic` o `user` | Obligatorio. Cambia el estilo de la respuesta, no los permisos. |

El cliente no envía `history`; el backend recupera los mensajes anteriores de la conversación.

La respuesta **200** incluye `message.id`, `message.content` (Markdown) y `conversation` (historial actualizado). También puede incluir:

- `evidence_status`, `documents_consulted` y `sources`: nivel de evidencia, número de documentos y referencias, respectivamente.
- `needs_clarification` y `clarification_kind`: si el asistente pide aclaraciones y de qué tipo. Una aclaración del dominio es una respuesta 200, no un error de validación.
- `safety_alerts`, `steps`, `claim_verification` y `evidence_sufficiency`: avisos de seguridad, fases observables del RAG y resultados de las comprobaciones documentales.

Los campos con valor nulo se omiten en la respuesta del chat. Los metadatos completos y sus tipos se describen en `AnswerMeta` en los modelos enlazados arriba.

### Errores del chat

| HTTP | Motivo |
|---|---|
| 401 | Falta la sesión o el token no es válido. |
| 404 | El identificador de conversación pertenece a otra cuenta. |
| 409 | Consulta cancelada o identificador de mensaje ya en uso. |
| 422 | Cuerpo inválido: por ejemplo, un UUID incorrecto, un mensaje vacío o un perfil no admitido. |
| 429 | El proveedor de IA limita temporalmente las solicitudes. |
| 500 | Error interno al procesar o guardar la consulta. |
| 502 | Otro error del proveedor de IA. |
| 503 | El proveedor no está disponible o no está correctamente configurado. |

Los errores controlados llevan un campo `detail` con texto. En un 422, FastAPI devuelve una lista de errores de validación en ese campo.

## Ejemplos reproducibles

Con el backend local arrancado según el [README](../README.md), ejecuta estos comandos en Bash con `curl` y Python. Usa una instancia de desarrollo: el ejemplo crea una cuenta de prueba y añade una conversación.

```bash
BASE=http://127.0.0.1:8000
CREDENTIALS=$(python -c 'import json, uuid; print(json.dumps({"username": "api-demo-" + uuid.uuid4().hex, "password": "solo-pruebas-locales"}))')

curl -sS -i "$BASE/api/auth/register" \
  -H 'Content-Type: application/json' --data "$CREDENTIALS"

TOKEN=$(curl -fsS "$BASE/api/auth/login" \
  -H 'Content-Type: application/json' --data "$CREDENTIALS" |
  python -c 'import json, sys; print(json.load(sys.stdin)["token"])')

PAYLOAD=$(python -c 'import json, uuid; print(json.dumps({"conversation_id": str(uuid.uuid4()), "message_id": str(uuid.uuid4()), "message": "Que funcion tiene el electroventilador?", "profile": "mechanic"}))')

curl -sS -i "$BASE/api/chat" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' --data "$PAYLOAD"

curl -sS -i "$BASE/api/chat" \
  -H 'Content-Type: application/json' --data "$PAYLOAD"

curl -sS -i "$BASE/api/chat" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' --data '{}'
```

La primera petición de chat devuelve **200** con `message`, `conversation`, `needs_clarification: true` y `clarification_kind: "engine_version"`. La versión se omite deliberadamente para obtener una aclaración local sin llamar a Groq. Las otras peticiones demuestran un **401** sin token y un **422** con un cuerpo incompleto.

### Ejemplo de administración

Requiere una cuenta con rol `admin` (ver el [script de administración](../README.md#roles-y-administración-de-cuentas)). Usa una instancia de desarrollo.

```bash
BASE=http://127.0.0.1:8000
ADMIN_TOKEN=$(curl -fsS "$BASE/api/auth/login" \
  -H 'Content-Type: application/json' \
  --data '{"username": "equipo3", "password": "<contraseña>"}' |
  python -c 'import json, sys; print(json.load(sys.stdin)["token"])')

# Listar cuentas (200)
curl -sS -i "$BASE/api/admin/users" -H "Authorization: Bearer $ADMIN_TOKEN"

# Desactivar la cuenta con id 2: cierra su sesión y conserva su historial (200)
curl -sS -i -X PATCH "$BASE/api/admin/users/2" -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H 'Content-Type: application/json' --data '{"active": false}'

# Reactivarla (200)
curl -sS -i -X PATCH "$BASE/api/admin/users/2" -H "Authorization: Bearer $ADMIN_TOKEN" \
  -H 'Content-Type: application/json' --data '{"active": true}'

# Sin sesión: 401. Con un token de una cuenta sin rol admin: 403.
curl -sS -i "$BASE/api/admin/users"
```

Estos casos están cubiertos por `backend/tests/test_auth_roles.py`.

## Alcance del catálogo documental

La interfaz web permite listar la documentación indexada y abrir sus PDF. La aplicación no permite subir ni eliminar PDF desde la interfaz ni mediante la API. Para cambiar el catálogo, actualiza los PDF del directorio `MANUALS_DIR`, [regenera la base RAG](../README.md#6-sistema-rag-generar-y-regenerar-la-base-documental) y reinicia el backend.

El modo simulado pertenecía al prototipo inicial y no está disponible en la aplicación entregada. Las simulaciones usadas en pruebas no son un modo de ejecución de la aplicación.
