# Contrato de la API de ARSOFT

La API REST de FastAPI se sirve por defecto en `http://localhost:8000`. La referencia generada por el backend está en [Swagger UI](http://localhost:8000/docs) y en [OpenAPI JSON](http://localhost:8000/openapi.json).

Los modelos del servidor están en [`backend/models/schemas.py`](../backend/models/schemas.py). El cliente usa los tipos de [chat y fuentes](../frontend/src/types/chat.ts), [conversaciones](../frontend/src/types/conversation.ts), [cuentas](../frontend/src/types/user.ts) y [documentos](../frontend/src/types/document.ts), y llama a la API mediante [`services/api.ts`](../frontend/src/services/api.ts).

> ThermoDrive HTM-240 es ficticio y se utiliza con fines educativos. Las respuestas y los manuales del proyecto no deben usarse para reparar un vehículo real.

## Conexión y formato

- **Dirección:** el backend escucha por defecto en `127.0.0.1:8000` (`API_HOST` y `API_PORT`). El frontend toma la URL de `VITE_API_URL` en el `.env` de la raíz.
- **Formato:** los cuerpos de la API son JSON (`application/json`), excepto los PDF (`application/pdf`). Las respuestas `204` no tienen cuerpo.
- **CORS:** FastAPI admite todos los métodos y cabeceras para los orígenes de `CORS_ORIGINS`. La plantilla [`.env.example`](../.env.example) permite `http://localhost:5173` y `http://127.0.0.1:5173`. Si cambias la dirección del frontend, añade su origen y reinicia el backend.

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

`GET /api/versions` permite comprobar que la API responde, pero no verifica Groq ni la base documental. No existen `GET /api/health`, `POST /api/conversations` ni `GET /api/sources/{id}`. El chat crea la conversación al guardar el primer intercambio, y los extractos de las fuentes llegan en `sources[].excerpt`.

Las cuentas y los historiales se guardan en la base de la aplicación (`thermodrive_app.db` por defecto), separada de la base documental. El navegador conserva la sesión en `localStorage`, pero no almacena ahí las conversaciones.

## Administración de cuentas

`UserOut` incluye `id`, `username`, `created_at`, `role` (`user` o `admin`) y `active` (booleano). Este objeto se devuelve al registrar una cuenta, al consultar la sesión y en las operaciones de administración. En el login aparece dentro de `user`.

- **Registro y login:** el registro público asigna siempre `role: "user"` y `active: true`. El login devuelve `401` si las credenciales son incorrectas o `403` si son correctas pero la cuenta está desactivada.
- **Cambios de cuenta:** envía a `PATCH /api/admin/users/{user_id}` uno o ambos campos: `role` (`"user"` o `"admin"`) y `active` (`true` o `false`). Los campos omitidos no cambian. Por ejemplo, `{"active": false}` desactiva la cuenta e invalida su sesión sin borrar el historial.
- **Errores de administración:** `401` sin sesión válida; `403` si la cuenta autenticada no es administradora; `404` si la cuenta a editar no existe; `400` si el administrador intenta desactivarse o quitarse su propio rol, o si el cambio dejaría al sistema sin administrador activo.
- **Interfaz:** el panel **Administración** solo se muestra a cuentas con rol `admin` y usa las dos rutas de administración descritas arriba. El backend comprueba el rol independientemente de la interfaz.
- **Límites:** el rol `admin` no permite leer conversaciones ajenas ni gestionar PDF. No existe un rol de Supervisor.

El primer administrador se asigna a una cuenta registrada mediante el [script de administración](../README.md#roles-y-administración-de-cuentas). El campo `profile` de `POST /api/chat` no asigna roles ni concede acceso.

## POST /api/chat

Envía el cuerpo como `application/json`.

| Campo | Tipo | Requisito |
|---|---|---|
| `conversation_id` | UUID | Obligatorio. Identifica una conversación existente de la cuenta o una nueva. |
| `message_id` | UUID | Obligatorio. Identifica la pregunta. Si la misma pregunta ya tiene respuesta guardada, repetir ambos identificadores devuelve ese intercambio sin duplicarlo. |
| `message` | Texto | Obligatorio. Se rechaza si queda vacío tras quitar espacios al principio y al final. |
| `engine_version` | Texto | Opcional en el backend; por defecto, cadena vacía. Admite `V1.0`, `V1.1` o `V2.0`, sin distinguir mayúsculas ni espacios. Si falta o no se reconoce, devuelve una aclaración sin llamar al modelo. |
| `profile` | `mechanic` o `user` | Obligatorio. Cambia el estilo de la respuesta, no los permisos. |

El cliente no envía `history`. El servidor recupera de la conversación hasta `CHAT_HISTORY_LIMIT` mensajes anteriores (6 por defecto) para el contexto. Al preparar el prompt, recorta cada mensaje del historial a 500 caracteres de texto, más puntos suspensivos si se recortó. Eso no altera el historial guardado. `engine`, `system` y `vehicle` tampoco son campos de la petición.

### Formato de la respuesta

La respuesta **200** incluye `message.id`, `message.content` (Markdown) y `conversation` (historial actualizado). También puede incluir:

- `evidence_status`: `high`, `medium` o `insufficient`. `documents_consulted` cuenta los documentos distintos de los fragmentos entregados como contexto, no solo los citados. `sources` recoge esos fragmentos.
- `needs_clarification` y `clarification_kind`: si el asistente pide aclaraciones y de qué tipo (`engine_version`, `technical`, `version_mismatch` o `version_comparison`). Una aclaración o una respuesta sin evidencia devuelve `200`, no un error de validación.
- `safety_alerts`, `steps`, `claim_verification` y `evidence_sufficiency`: avisos de seguridad, fases observables del RAG y resultados de las comprobaciones documentales.

El objeto superior `message` no incluye `role`; en `conversation.messages` sí se distingue entre `user` y `assistant`. El texto puede incluir encabezados Markdown como `### RESUMEN`, `### SEGURIDAD` o `### FUENTE`; no conviene asumir que todos están presentes. Los avisos de seguridad calculados por el backend llegan también en `safety_alerts`.

Los campos nulos se omiten en la respuesta del chat; `0`, `false` y `[]` sí se conservan. Los campos completos están en `AnswerMeta`. No forman parte del contrato campos como `confidence`, `interpreted_query`, `detected_dtc`, `sections`, `clarification` o `discarded_sources`; usa los campos estructurados de la tabla y los modelos actuales.

### Fuentes y nivel de evidencia

| Campo de `Source` | Significado |
|---|---|
| `id`, `document` | Identificador del fragmento (`<archivo>.pdf_<n>`) y nombre del archivo. |
| `source_type` | `manual`, `dtc_catalog`, `decision_tree`, `historical_case`, `safety_manual` o `glossary`. Se deduce del código documental; si no se reconoce, se usa `manual`. |
| `section`, `page` | Código documental y, cuando existe, sección del fragmento; página inicial del fragmento en el PDF. Pueden omitirse. |
| `engine_version` | Versiones a las que aplica el fragmento, no necesariamente solo la seleccionada. |
| `excerpt` | Extracto del texto, recortado según `SOURCE_EXCERPT_CHARS` (700 por defecto). |
| `citation_status` | `retrieved`: contexto recuperado; `cited`: citado en el texto; `verified`: cita literal validada por el backend. No todas las fuentes recuperadas son citas. |

Una fuente no incluye los campos `engine`, `system` ni `url`. Para abrir el manual se usa el nombre de archivo que figura en `document` y la ruta de PDF del catálogo.

Si la similitud del mejor fragmento no alcanza `RAG_EVIDENCE_MIN_SCORE` (0,3 por defecto), el backend devuelve una respuesta sin evidencia y no genera una respuesta técnica. Si pasa ese filtro, la comprobación de cobertura documental (R07, cuando está activada) puede solicitar abstención o limitar la respuesta a los datos respaldados. La cobertura parcial se marca como `medium`; para una respuesta generada sin cobertura parcial, un resultado que indica falta de evidencia se marca como `insufficient`, y si no, se usa `high` desde `RAG_EVIDENCE_HIGH_SCORE` (0,5 por defecto) o `medium` por debajo. Estos niveles no son porcentajes de confianza.

### Errores del chat

| HTTP | Motivo | Comportamiento del frontend |
|---|---|---|
| Sin respuesta HTTP utilizable | Servidor inaccesible, problema de red o bloqueo del navegador por CORS. | «No se ha podido conectar con el servidor». |
| 401 | Falta la sesión o el token no es válido. | Si había un token en la aplicación, limpia la sesión y vuelve al login. |
| 404 | El identificador de conversación pertenece a otra cuenta. | Muestra «Conversación no encontrada». |
| 409 | Consulta cancelada o identificador de mensaje ya en uso. | Muestra el detalle si llega como error; al cancelar desde la interfaz, se informa de que la consulta no se guardó. |
| 422 | Cuerpo inválido: por ejemplo, un UUID incorrecto, un mensaje vacío o un perfil no admitido. | El chat muestra un error de la ruta; el detalle por campo se puede consultar en la respuesta HTTP. |
| 429 | El proveedor de IA limita temporalmente las solicitudes. | Muestra el mensaje del servidor. |
| 500 | Error interno al procesar o guardar la consulta. | «Se ha producido un error interno. Inténtalo de nuevo». |
| 502 | Otro error del proveedor de IA. | Muestra el mensaje del servidor. |
| 503 | El proveedor no está disponible o no está correctamente configurado. | Muestra el mensaje del servidor. |

Los errores controlados llevan un campo `detail` con texto. En un `422`, FastAPI devuelve una lista de errores de validación en ese campo, con `loc`, `msg` y `type`, entre otros datos. Cuando el chat muestra un error de envío, ofrece **Reintentar**.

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

### Ejemplos de respuestas del chat

Ejemplo ilustrativo de **200 con fuentes**. Se omiten los metadatos de verificación y los pasos del RAG para facilitar la lectura; los identificadores, el texto y las páginas no son resultados de una consulta real.

```json
{
  "message": {
    "id": "550e8400-e29b-41d4-a716-446655440002",
    "content": "### RESUMEN\nEl catálogo reúne los códigos de diagnóstico documentados.\n\n### FUENTE\n- [F1] HTM240-DTC-001, pág. 1."
  },
  "evidence_status": "high",
  "needs_clarification": false,
  "documents_consulted": 1,
  "sources": [
    {
      "id": "HTM240-DTC-001_Catalogo_DTC.pdf_0",
      "document": "HTM240-DTC-001_Catalogo_DTC.pdf",
      "source_type": "dtc_catalog",
      "section": "HTM240-DTC-001",
      "page": 1,
      "engine_version": "V2.0",
      "excerpt": "Extracto ilustrativo del catálogo.",
      "citation_status": "cited"
    }
  ],
  "conversation": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "title": "¿Qué recoge el catálogo de códigos DTC?",
    "created_at": "2026-12-02T10:00:00Z",
    "updated_at": "2026-12-02T10:00:01Z",
    "favorite": false,
    "engine_version": "V2.0",
    "profile": "mechanic",
    "messages": [
      {
        "id": "550e8400-e29b-41d4-a716-446655440001",
        "role": "user",
        "content": "¿Qué recoge el catálogo de códigos DTC?",
        "created_at": "2026-12-02T10:00:00Z",
        "engine_version": "V2.0",
        "profile": "mechanic"
      },
      {
        "id": "550e8400-e29b-41d4-a716-446655440002",
        "role": "assistant",
        "content": "### RESUMEN\nEl catálogo reúne los códigos de diagnóstico documentados.\n\n### FUENTE\n- [F1] HTM240-DTC-001, pág. 1.",
        "created_at": "2026-12-02T10:00:01Z",
        "engine_version": "V2.0",
        "profile": "mechanic",
        "response": {"evidence_status": "high", "documents_consulted": 1}
      }
    ]
  }
}
```

Cuando el asistente **se abstiene sin fuentes**, estos son los campos relevantes del `200`:

```json
{
  "evidence_status": "insufficient",
  "needs_clarification": false,
  "documents_consulted": 0,
  "sources": []
}
```

Si **falta la versión** o la API no la reconoce, también devuelve `200`. En vez de interpretar la evidencia como una respuesta definitiva, el cliente debe mostrar la aclaración:

```json
{
  "evidence_status": "insufficient",
  "needs_clarification": true,
  "clarification_kind": "engine_version",
  "documents_consulted": 0,
  "sources": []
}
```

Los dos últimos bloques muestran solo los metadatos relevantes; la respuesta real incluye también `message` y `conversation`.

## Alcance del catálogo documental

La interfaz web permite listar la documentación indexada y abrir sus PDF. La aplicación no permite subir ni eliminar PDF desde la interfaz ni mediante la API. Para cambiar el catálogo, actualiza los PDF del directorio `MANUALS_DIR`, [regenera la base RAG](../README.md#6-sistema-rag-generar-y-regenerar-la-base-documental) y reinicia el backend.

### Versiones y metadatos de documentos

`GET /api/versions` devuelve `{"versions": ["V1.0", "V1.1", "V2.0"]}` a partir de `ENGINE_VERSIONS` en [`backend/config.py`](../backend/config.py).

`GET /api/documents` devuelve el catálogo en este formato (valores ilustrativos):

```json
{
  "documents": [
    {
      "id": "HTM240-DTC-001_Catalogo_DTC.pdf",
      "filename": "HTM240-DTC-001_Catalogo_DTC.pdf",
      "type": "dtc_catalog",
      "engine_version": "Todas las versiones",
      "pages": 12,
      "uploaded_at": "2026-12-02T09:00:00+00:00",
      "status": "processed"
    }
  ]
}
```

El catálogo se reconstruye agrupando los fragmentos de `rag_documents` por archivo. `id` y `filename` son el nombre del archivo; `type` se deduce del código documental. `engine_version` reúne las versiones cubiertas por esos fragmentos; `pages` es la mayor página registrada, no necesariamente el total de páginas del PDF (vale 0 si no hay páginas registradas). `uploaded_at` es la fecha de modificación de la base documental, **no la fecha de subida del PDF**. El catálogo devuelve `status: "processed"` porque solo lista contenido ya indexado.

`GET /api/documents/{filename}/file` abre el PDF con `Content-Disposition: inline`. Solo devuelve un archivo existente en el directorio de manuales configurado. Si no lo encuentra, responde `404` con `{"detail": "Documento no encontrado"}`.

El modo simulado pertenecía al prototipo inicial y no está disponible en la aplicación entregada. Las simulaciones usadas en pruebas no son un modo de ejecución de la aplicación.

### Comprobaciones y exportación de OpenAPI

```bash
BASE=http://127.0.0.1:8000
curl -fsS "$BASE/api/versions"
curl -fsS "$BASE/api/documents"
curl -sS -i "$BASE/api/documents/no_existe.pdf/file"
curl -fsS "$BASE/openapi.json" -o openapi.json
```

La última orden guarda una copia local del esquema para compararla con este documento. No hace falta versionarla: FastAPI la genera a partir del código.
