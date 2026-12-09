# BUG-IA · Asistente técnico ThermoDrive
 
Asistente técnico del proyecto educativo ARSOFT AI basado en RAG (Retrieval-Augmented Generation) sobre la documentación del sistema ficticio **HTM-240 / ThermoDrive**. El usuario hace preguntas en lenguaje natural; el backend busca los fragmentos relevantes de los manuales, los pasa a un LLM (Groq) y devuelve la respuesta junto con las fuentes consultadas.
 
> **Aviso de uso educativo:** HTM-240 es un sistema ficticio utilizado con fines educativos. Esta aplicación no sustituye a los manuales oficiales ni a la evaluación de un profesional. La interfaz muestra este aviso de forma permanente.
 
- **Frontend:** React + Vite (TypeScript)
- **Backend:** Python + FastAPI
- **RAG:** SQLite (`thermodrive_rag.db`) + embeddings multilingües + LLM de Groq
- **Persistencia de usuarios y chats:** SQLite (`thermodrive_app.db`)

> **Inicio rápido con Docker** (solo necesitas Docker y una clave de Groq):
>
> ```bash
> git clone https://github.com/mretum00/direccionProyectos.git && cd direccionProyectos
> copy .env.example .env          # Linux/macOS: cp .env.example .env
> # Edita .env y pon tu GROQ_API_KEY
> docker compose up --build -d
> ```
>
> Abre <http://localhost:5173>, regístrate y pregunta. Detalles en la [sección 8](#8-ejecución-con-docker).
---
 
## Índice
 
1. [Requisitos del sistema](#1-requisitos-del-sistema)
2. [Obtener el código](#2-obtener-el-código)
3. [Configuración de servicios externos (Groq)](#3-configuración-de-servicios-externos-groq)
4. [Variables de entorno](#4-variables-de-entorno)
5. [Instalación y ejecución paso a paso](#5-instalación-y-ejecución-paso-a-paso)
6. [Sistema RAG: generar y regenerar la base documental](#6-sistema-rag-generar-y-regenerar-la-base-documental)
7. [Uso de la aplicación](#7-uso-de-la-aplicación)
8. [Ejecución con Docker](#8-ejecución-con-docker)
9. [Actualizar la aplicación conservando los datos](#9-actualizar-la-aplicación-conservando-los-datos)
10. [Arquitectura y flujo de datos](#10-arquitectura-y-flujo-de-datos)
11. [API](#11-api)
12. [Pruebas automatizadas](#12-pruebas-automatizadas)
13. [Registro de auditoría de consultas](#13-registro-de-auditoría-de-consultas)
14. [Estructura del repositorio](#14-estructura-del-repositorio)
15. [Resolución de problemas frecuentes](#15-resolución-de-problemas-frecuentes)
16. [Seguridad](#16-seguridad)
17. [Estado del proyecto, alcance y validación](#17-estado-del-proyecto-alcance-y-validación)
---
 
## 1. Requisitos del sistema
 
### Software
 
| Componente | Versión mínima recomendada | Comprobar con |
|---|---|---|
| Python | 3.10 o superior | `python --version` (o `python3 --version`) |
| pip | Incluido con Python | `python -m pip --version` |
| Node.js | 18 o superior (recomendado 20 LTS) | `node --version` |
| npm | Incluido con Node.js | `npm --version` |
| Git | Cualquiera reciente | `git --version` |
 
> En Linux/macOS el comando suele ser `python3` en lugar de `python`. En Windows, si `python` no se reconoce, prueba `py`.
 
### Hardware y red
 
- **RAM:** 4 GB mínimo (8 GB recomendado; el modelo de embeddings se carga en memoria).
- **Disco:** unos 3 GB libres (dependencias de Python, `node_modules` y modelo de embeddings).
- **Internet:** necesario para instalar dependencias, **descargar el modelo de embeddings la primera vez** y llamar a la API de Groq en cada consulta.
- **Puertos libres:** `8000` (backend) y `5173` (frontend).
### Sistemas operativos
 
Windows 10/11, Linux y macOS. Los comandos se indican para ambos tipos de consola cuando difieren.
 
---
 
## 2. Obtener el código
 
```bash
git clone --branch main https://github.com/mretum00/direccionProyectos.git
cd direccionProyectos
```
 
Todos los comandos de este documento se ejecutan desde la **raíz del repositorio** salvo que se indique lo contrario.
 
---
 
## 3. Configuración de servicios externos (Groq)
 
El backend usa la API de **Groq** para generar respuestas técnicas. Puedes arrancar la aplicación y comprobar el registro, el historial y las aclaraciones locales sin configurar una clave, como se indica en el paso 4.
 
1. Crea una cuenta gratuita en <https://console.groq.com>.
2. Entra en **API Keys** y pulsa **Create API Key**.
3. Copia la clave (empieza por `gsk_...`) y guárdala; solo se muestra una vez.
4. Pégala en tu archivo `.env` como `GROQ_API_KEY` (ver sección 4).
Notas:
 
- El plan gratuito tiene límites de peticiones y de tokens por minuto/día. Si se superan, las consultas fallan temporalmente (ver [Resolución de problemas](#15-resolución-de-problemas-frecuentes)).
- El modelo usado se configura con `LLM_MODEL` (por defecto `openai/gpt-oss-20b`).
- `GET /api/versions` comprueba la conexión al backend, no la clave de Groq.

---
 
## 4. Variables de entorno
 
El archivo `.env` vive en la **raíz del repositorio** (no dentro de `frontend/` ni de `backend/`) y lo leen los dos lados:
 
- **Frontend (Vite):** `frontend/vite.config.ts` apunta a la carpeta padre con `envDir`. Solo las variables con prefijo `VITE_` llegan al navegador, por lo que **nunca pongas secretos con ese prefijo**. El código las lee únicamente en `frontend/src/config.ts`.
- **Backend (FastAPI):** `backend/config.py` carga `../.env` de forma explícita, sin depender del directorio desde el que se lance. Es el único módulo que lee variables de entorno.
Crea tu `.env` a partir de la plantilla:
 
```bash
# Windows (CMD o PowerShell)
copy .env.example .env
 
# Linux / macOS
cp .env.example .env
```
 
Conserva `VITE_API_URL` con la dirección local del backend. Rellena `GROQ_API_KEY` solo si vas a probar la generación con Groq:
 
```env
GROQ_API_KEY=tu_clave_de_groq
VITE_API_URL=http://localhost:8000
```
 
> **Importante:** nunca subas el `.env` ni tu clave a Git. Pon la clave solo en `.env`, nunca en `.env.example`. Tras cambiar el `.env`, **reinicia el backend y el frontend**.
 
### 4.1 Frontend
 
| Variable | Obligatoria | Por defecto | Descripción |
|---|---|---|---|
| `VITE_API_URL` | Sí | — | URL del backend, p. ej. `http://localhost:8000` |
 
### 4.2 Backend
 
| Variable | Obligatoria | Por defecto | Descripción |
|---|---|---|---|
| `GROQ_API_KEY` | Solo para generar respuestas con Groq | — | Clave de Groq (secreto) |
| `API_HOST` | No | `127.0.0.1` | Interfaz en la que escucha `python main.py` |
| `API_PORT` | No | `8000` | Puerto del backend |
| `SESSION_TTL_HOURS` | No | `8` | Horas de validez del token desde el inicio de sesión. Debe ser un entero positivo. |
| `CORS_ORIGINS` | No | Ver `.env.example` | Orígenes permitidos, separados por comas. La plantilla admite `http://localhost:5173` y `http://127.0.0.1:5173` |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `DB_NAME` | No | `thermodrive_rag.db` | BD vectorial (ruta relativa a la raíz del repo, o absoluta) |
| `APP_DB_NAME` | No | `thermodrive_app.db` | BD de usuarios, roles e historial (ruta relativa a la raíz del repo, o absoluta). En Docker debe apuntar a un volumen (`docker-compose.yml` usa `/app/data/thermodrive_app.db`) para conservar los datos al reiniciar o actualizar |
| `CHAT_HISTORY_LIMIT` | No | `6` | Mensajes previos de la conversación que se envían al RAG para entender preguntas de seguimiento |
| `MANUALS_DIR` | No | `manual_htm240` | Carpeta de manuales a indexar (relativa a `backend/db/`, o absoluta) |
| `EMBEDDING_MODEL` | No | `intfloat/multilingual-e5-small` | Modelo de embeddings. **Debe ser el mismo al generar la BD y al responder**: la BD guarda el modelo con el que se generó y el backend se niega a usarla con otro |
| `LLM_MODEL` | No | `openai/gpt-oss-20b` | Modelo de Groq |
| `STT_MODEL` | No | `whisper-large-v3-turbo` | Modelo de Groq que pasa a texto el dictado por voz |
| `LLM_TEMPERATURE` | No | `0.1` | Temperatura del LLM |
| `LLM_MAX_TOKENS` | No | `2048` | Tokens máximos de la respuesta (incluye el razonamiento de gpt-oss) |
| `LLM_REASONING_EFFORT` | No | `low` | Esfuerzo de razonamiento de gpt-oss: `low`, `medium` o `high`. Déjalo vacío si usas un modelo que no razona |
| `RAG_CHUNK_MAX_CHARS` / `RAG_CHUNK_OVERLAP` | No | `1400` / `150` | Tamaño máximo y solape de los fragmentos de búsqueda al indexar |
| `RAG_PARENT_MAX_CHARS` | No | `3500` | Los documentos más cortos (procedimientos, boletines) se entregan enteros al modelo |
| `RAG_TOP_K` | No | `6` | Fragmentos que devuelve la búsqueda |
| `RAG_MAX_CHUNKS_PER_DOCUMENT` | No | `2` | Máximo de fragmentos de un mismo documento (diversidad) |
| `RAG_CONTEXT_MAX_CHARS` | No | `9000` | Caracteres de documentación que recibe el modelo |
| `RAG_QUERY_ANALYSIS_ENABLED` | No | `true` | Llamada que reformula preguntas de seguimiento y traduce términos coloquiales con el glosario |
| `RAG_AMBIGUITY_DETECTION_ENABLED` | No | `true` | Aclaración ante un componente del que hay varios («la bomba», «el radiador») |
| `RAG_PRELOAD_MODEL` | No | `true` | Comprueba la BD del RAG y carga el modelo de embeddings al arrancar |
| `SOURCE_EXCERPT_CHARS` | No | `700` | Longitud del extracto mostrado en cada fuente |
 
---
 
## 5. Instalación y ejecución paso a paso
 
Hacen falta **dos terminales**: una para el backend y otra para el frontend.
 
### Paso 0. Configurar el `.env` (una sola vez)
 
Ver [sección 4](#4-variables-de-entorno).
 
### Paso 1. (Recomendado) Entorno virtual de Python
 
Desde la raíz del repositorio:
 
```bash
# Windows
python -m venv .venv
.venv\Scripts\activate
 
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
```
 
### Paso 2. Backend (terminal 1)
 
Desde la raíz del repositorio, con el entorno virtual activado, instala las dependencias. En Linux x86-64 sin GPU puedes instalar primero la variante CPU de PyTorch para evitar descargar las dependencias de CUDA:

```bash
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch
```

Después, tanto si usaste ese paso opcional como si no:
 
```bash
python -m pip install -r requirements.txt
python -m pip check
```
 
El repositorio incluye `thermodrive_rag.db`. Si **no existe** en la raíz o cambian los manuales, genérala (ver [sección 6](#6-sistema-rag-generar-y-regenerar-la-base-documental)):
 
```bash
cd backend
python -m rag.ingestion.build_index
```
 
Arranca el servidor:
 
```bash
cd backend
python main.py
```
 
Alternativa con recarga automática (desarrollo):
 
```bash
cd backend
uvicorn main:app --reload --port 8000
```
 
El backend queda en `http://localhost:8000`.
 
Comprobaciones:

- Conexión con el backend: <http://localhost:8000/api/versions>.
- Documentación interactiva: <http://localhost:8000/docs>.
> La primera vez que se carga el modelo de embeddings se descarga de internet (puede tardar unos minutos). Las siguientes veces se usa la caché local.
 
### Paso 3. Frontend (terminal 2)
 
Abre una nueva consola y, desde la raíz del repositorio:
 
```bash
cd frontend
npm ci
npm run dev
```
 
El frontend queda en <http://localhost:5173>.
 
### Paso 4. Comprobación final

1. <http://localhost:8000/api/versions> responde con la lista de versiones.
2. Abre <http://localhost:5173>, crea una cuenta de prueba e inicia sesión.
3. **Sin clave de Groq:** en el chat, selecciona `V2.0` y el perfil Mecánico. Envía «¿Qué función tiene el electroventilador en V1.1?». Debe aparecer una aclaración de versión. Recarga la página y vuelve a abrir la conversación desde el historial para comprobar que se guardó.
4. En **Documentación**, comprueba que aparecen los manuales indexados y que puedes abrir un PDF.
5. **Con clave de Groq:** elige la versión correspondiente a la pregunta y comprueba que el asistente devuelve una respuesta técnica y sus fuentes cuando hay evidencia suficiente.
### Resumen de comandos (después de la primera instalación)
 
| Terminal | Comandos |
|---|---|
| 1 (backend) | `cd backend` → `python main.py` |
| 2 (frontend) | `cd frontend` → `npm run dev` |
 
---
 
## 6. Sistema RAG: generar y regenerar la base documental
 
El RAG usa dos bases de datos SQLite en la raíz del repositorio:
 
| Archivo | Contenido | Quién la crea | ¿Se borra? |
|---|---|---|---|
| `thermodrive_rag.db` | Documentos, bloques, fragmentos con sus embeddings y metadatos del índice | `python -m rag.ingestion.build_index` (desde `backend/`) | **Sí: se borra y se recrea cada vez** |
| `thermodrive_app.db` | Usuarios (con su sesión) e historial de chats | Se crea sola al arrancar el backend | **Nunca se borra** |
 
### Generar la base RAG
 
```bash
cd backend
python -m rag.ingestion.build_index
```
 
El script lee los manuales de `MANUALS_DIR`, los limpia, detecta su estructura (entradas del catálogo, códigos DTC, casos de servicio, apartados de procedimientos) y los trocea según su tipo. Después calcula los embeddings con `EMBEDDING_MODEL`, comprueba el resultado (vectores, versiones, totales declarados por cada documento) y guarda los parámetros usados. Si la comprobación falla, borra la BD en lugar de dejar una a medias.
 
### Cuándo hay que regenerarla
 
- Si `thermodrive_rag.db` no existe.
- Si cambian, se añaden o se eliminan manuales.
- Si cambias `EMBEDDING_MODEL`, `RAG_CHUNK_MAX_CHARS`, `RAG_CHUNK_OVERLAP` o `RAG_PARENT_MAX_CHARS`. El backend detecta al arrancar si la BD se generó con otro modelo y lo indica en el registro; el chat responde 503 hasta que se regenera.
 
Si el backend está en marcha, recarga la BD nueva en la siguiente consulta, sin reiniciar. **Regenerar la base RAG no afecta a usuarios ni a chats**, que están en `thermodrive_app.db`.
 
### Cómo funciona una consulta
 
El orquestador es `backend/rag/pipeline.py` (`responder`), llamado desde `POST /api/chat`. Los **avisos de seguridad** son deterministas y se calculan siempre al principio: acompañan a cualquier respuesta, también a las aclaraciones, y nunca bloquean la consulta. Después, cada fase puede terminar la consulta antes de tiempo:
 
| Fase | Qué hace | Puede terminar con |
|---|---|---|
| 1. Comprobaciones previas | Versión del selector válida y coherente con la pregunta (si menciona varias versiones y una es la seleccionada, se responde con esa). No llama al LLM | Petición de aclaración |
| 2. Preparar la pregunta | Una llamada al LLM reformula con el historial y añade términos técnicos del glosario | — |
| 3. Ambigüedad (R06) | Si la pregunta nombra un componente del que hay varios en el catálogo («la bomba», «el radiador»), pide elegir. No llama al LLM | Petición de aclaración |
| 4. Buscar | Búsqueda vectorial en la BD de los `RAG_TOP_K` fragmentos más cercanos de la versión elegida, con prioridad a los códigos exactos y a los procedimientos a los que remiten. Al LLM se le entrega el bloque completo de cada fragmento. Nada se guarda en memoria entre consultas: cada búsqueda lee la BD | «Sin evidencia» si no hay fragmentos |
| 5. Generar | Segunda llamada al LLM: respuesta en JSON con una cita literal de la documentación para cada afirmación | Mensaje preventivo si falla Groq y hay avisos de seguridad |
| 6. Revisar y cerrar (R07) | El backend comprueba cada cita en su fragmento, sin otra llamada al LLM. Si ninguna es válida, no responde; si menos de la mitad lo son, la respuesta se limita a las afirmaciones con cita. Construye las fuentes y los pasos | Respuesta final o «sin evidencia» |
 
La respuesta incluye el nivel de evidencia (`high`, `medium` o `insufficient`), las fuentes, el número de documentos consultados, los avisos de seguridad y los **pasos seguidos** (campo `steps`), que la interfaz muestra en «Pasos seguidos». Si no hay evidencia suficiente en los manuales, el asistente lo indica en lugar de inventar la respuesta.
 
> **Coste en llamadas a Groq:** dos llamadas por pregunta (unos 4.000 tokens en total); las aclaraciones no llaman al LLM. Con el plan gratuito (8.000 tokens por minuto) caben unas dos preguntas por minuto.
 
---
 
## 7. Uso de la aplicación
 
1. Abre <http://localhost:5173>.
2. **Primera vez:** pulsa **Regístrate**, crea tu usuario (la contraseña debe tener al menos 8 caracteres). Después inicia sesión.
3. En la cabecera, abre el **selector de motor**, elige la **versión** (`V1.0`, `V1.1` o `V2.0`) y, si procede, el **perfil**.
4. Escribe tu pregunta y envíala. Verás la respuesta y el **panel de evidencia** con las fuentes y los documentos consultados. También puedes **dictarla**: pulsa el micrófono, habla (hasta un minuto) y vuelve a pulsarlo (ahora un cuadrado) para terminar; el texto aparece en el cuadro para que lo revises antes de enviarlo. El audio se transcribe con Whisper en Groq y no se guarda.
5. Gestión de conversaciones: **renombrar**, **marcar como favorita**, **duplicar** y **borrar**.
6. Puedes cancelar una pregunta en curso: no se guardará.
7. Tus conversaciones se guardan en el servidor y se cargan cada vez que inicias sesión, desde cualquier navegador.

El botón de sol o luna del acceso y de la cabecera alterna entre tema claro y oscuro. La aplicación cambia el logo con el tema y recuerda la elección en ese navegador.

### Autenticación y sesiones
 
- Al iniciar sesión, el backend devuelve un **token**; el frontend lo guarda y lo envía en cada petición (`Authorization: Bearer <token>`).
- En la BD solo se guarda su **hash** (`users.token_hash`).
- Cada usuario tiene **una sola sesión activa**, que **vence a las 8 horas por defecto** desde el inicio de sesión. `SESSION_TTL_HOURS` modifica ese plazo para las sesiones nuevas. Cerrar sesión, desactivar la cuenta o iniciar sesión de nuevo invalida el token anterior. El historial sigue asociado a la misma cuenta.
- Si el token deja de ser válido, las rutas protegidas responden `401` y el frontend vuelve a la pantalla de login. Al abrir la app, el frontend comprueba el token con `GET /api/auth/me`.
- Las contraseñas se guardan con PBKDF2-SHA256 (600.000 iteraciones) y sal aleatoria; el token es aleatorio y de la BD solo se conserva su hash SHA-256.
Al actualizar desde una versión anterior, la migración conserva las cuentas y conversaciones. Los tokens previos a la introducción de la caducidad dejan de ser válidos y hay que iniciar sesión de nuevo.

### Roles y administración de cuentas

- **Usuario (`user`):** puede usar el chat y gestionar su propio historial.
- **Administrador (`admin`):** además, tiene acceso a **Administración** en la cabecera. Desde ese panel puede listar cuentas, cambiar su rol y activarlas o desactivarlas. El backend exige el rol `admin` para estas operaciones. No puede acceder a conversaciones ajenas. Desactivar una cuenta cierra su sesión sin borrar su historial.
- **Perfil de consulta (`mechanic` o `user`):** adapta la respuesta; no cambia el rol ni concede permisos. No existe un rol de Supervisor.

El registro público crea cuentas de usuario. Para asignar el primer administrador, registra primero la cuenta y ejecuta desde la raíz con el entorno virtual activado:

```bash
python backend/scripts/crear_admin.py nombre_de_usuario
```

Si usas Docker, ejecuta `docker compose exec backend python scripts/crear_admin.py nombre_de_usuario`. El comando usa la base de usuarios configurada para ese entorno. Después, una cuenta administradora puede asignar el rol a otras cuentas desde **Administración**. Las operaciones de gestión están en la [sección 11](#11-api).

Reglas de la administración:

- Un administrador **no puede quitarse su propio rol ni desactivar su propia cuenta**, y siempre debe quedar al menos un administrador activo (en ambos casos el backend responde `400`).
- Las cuentas **se desactivan, no se borran**: borrar un usuario eliminaría en cascada sus conversaciones. Una cuenta desactivada pierde su sesión y no puede iniciar sesión (`403`) hasta que un administrador la reactive; su historial se conserva.
- El administrador gestiona cuentas, no contenido: no puede leer, modificar ni borrar las conversaciones de otros usuarios (recibe `404`, igual que cualquier otra cuenta).
- Las bases de datos creadas antes de los roles se actualizan solas al arrancar el backend: se añaden las columnas `role` (por defecto `user`) y `active` (por defecto activa) sin perder usuarios ni conversaciones. Si actualizas una instalación previa, revisa los roles activos en **Administración** y retira el rol a las cuentas que no estén autorizadas.
 
### Notas sobre el comportamiento de los chats
 
- El backend es la única fuente de verdad: `POST /api/chat` lee el historial de la BD, ejecuta el RAG y guarda pregunta y respuesta juntas. **Si la consulta falla, no se guarda en el historial de la conversación**, para que el frontend pueda reintentar la misma pregunta sin duplicarla. El fallo sí queda anotado en el registro de auditoría (ver [sección 13](#13-registro-de-auditoría-de-consultas)).
- Un chat nuevo no existe en el backend hasta que se envía su primera pregunta.
- Reenviar el mismo `message_id` devuelve la respuesta ya guardada sin duplicarla.
---
 
## 8. Ejecución con Docker

La aplicación completa (backend + RAG y frontend) se arranca con un único comando mediante Docker Compose. No hace falta instalar Python ni Node.js en el equipo.

### Archivos

```
backend/Dockerfile        Imagen del backend (Python 3.12 + FastAPI + RAG, PyTorch solo CPU)
frontend/Dockerfile       Imagen del frontend en dos etapas: build de Vite con Node y servidor NGINX
frontend/nginx.conf       Configuración de NGINX (redirige las rutas /login y /register a index.html)
docker-compose.yml        Orquestación de ambos servicios, puertos y volúmenes
.dockerignore             Excluye .env, venv, node_modules y las BD locales de las imágenes
```

### Requisitos

- Docker Desktop (Windows/macOS) o Docker Engine + Docker Compose v2 (Linux).
- El archivo `.env` creado como en la [sección 4](#4-variables-de-entorno), con `GROQ_API_KEY`.

La clave de Groq **no se copia en ninguna imagen**: el contenedor del backend la lee del `.env` al arrancar (`env_file`). El `.env` está excluido tanto en `.gitignore` como en `.dockerignore`.

### Puesta en marcha paso a paso

**1. Instala Docker.** Docker Desktop en Windows y macOS; Docker Engine con el plugin Compose v2 en Linux. Ábrelo y espera a que indique que está en marcha. Compruébalo con:

```bash
docker --version
docker compose version
```

**2. Crea el `.env` en la raíz del repositorio** y pon tu clave de Groq (sección 3):

```bash
# Windows (PowerShell o CMD)
copy .env.example .env

# Linux / macOS
cp .env.example .env
```

```env
GROQ_API_KEY=tu_clave_de_groq
```

El resto de valores de `.env.example` sirven tal cual. Docker no necesita entorno virtual, `pip` ni `npm`.

**3. Construye y arranca** desde la raíz del repositorio (donde está `docker-compose.yml`):

```bash
docker compose up --build -d
```

La primera vez tarda varios minutos: descarga Python, PyTorch (solo CPU), Node y el modelo de embeddings. Las siguientes reutilizan la caché.

**4. Espera a que el backend esté listo:**

```bash
docker compose ps
```

Cuando `backend` aparece como `healthy` (hasta un minuto), arranca el frontend. Si tarda, mira los registros con `docker compose logs -f backend`.

**5. Abre la aplicación** en <http://localhost:5173>:

1. Pulsa **Regístrate**, elige usuario y contraseña (8 caracteres o más).
2. Inicia sesión, elige la versión del motor y el perfil, y escribe una pregunta.

El backend y su documentación interactiva están en <http://localhost:8000> y <http://localhost:8000/docs>.

**6. Comandos habituales:**

| Para | Comando |
|---|---|
| Ver los registros | `docker compose logs -f` |
| Ver el estado | `docker compose ps` |
| Parar (conserva usuarios y chats) | `docker compose down` |
| Volver a arrancar sin reconstruir | `docker compose up -d` |
| Aplicar cambios de código o de `.env` | `docker compose up --build -d` |

Si cambias `GROQ_API_KEY`, basta con `docker compose up -d --force-recreate backend`; si cambias `VITE_API_URL`, hay que reconstruir el frontend (`--build`).

### Variables que Docker Compose sobrescribe

Dentro de Docker, `docker-compose.yml` sustituye algunos valores del `.env` (fuera de Docker no cambia nada):

| Variable | Valor en Docker | Motivo |
|---|---|---|
| `API_HOST` | `0.0.0.0` | Con `127.0.0.1` el backend no sería accesible desde fuera del contenedor |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Origen desde el que NGINX sirve el frontend |
| `APP_DB_NAME` | `/app/data/thermodrive_app.db` | Guarda usuarios y chats en un volumen persistente |
| `VITE_API_URL` (build del frontend) | `http://localhost:8000` | Vite la incluye en el código al compilar; la usa el navegador |

`CORS_ORIGINS` y `VITE_API_URL` se pueden cambiar en el `.env`. Para usar la aplicación desde otro equipo de la red, pon `VITE_API_URL=http://<IP-del-servidor>:8000`, añade `http://<IP-del-servidor>:5173` a `CORS_ORIGINS` y vuelve a ejecutar `docker compose up --build -d`.

### Datos persistentes (volúmenes)

| Volumen | Ruta en el contenedor | Contenido |
|---|---|---|
| `app_data` | `/app/data` | `thermodrive_app.db` (usuarios, sesiones y chats) |
| `app_logs` | `/app/backend/logs` | Registro de auditoría de consultas |

La base RAG (`thermodrive_rag.db`), los PDF de los manuales y el modelo de embeddings van dentro de la imagen del backend: el modelo se descarga al construirla (argumento `EMBEDDING_MODEL`), así que el contenedor arranca sin conexión a Hugging Face. Si se regenera la base RAG o se cambia de modelo, basta con volver a ejecutar `docker compose up --build -d`.

> `docker compose down -v` **elimina los volúmenes y, con ellos, los usuarios y los chats**. No lo uses salvo que quieras empezar de cero.

### Comprobación de salud y seguridad del contenedor

- El backend define un `HEALTHCHECK` sobre `GET /api/versions`. `docker compose ps` lo muestra como `healthy` cuando está listo, y el frontend no arranca hasta entonces.
- El backend se ejecuta con un usuario sin privilegios (`app`), no como `root`.
- `.dockerignore` deja fuera de las imágenes `.env`, la BD de usuarios, los registros, las pruebas, la evaluación y los entornos locales. Los PDF de los manuales sí entran, para poder abrirlos desde *Documentación*.

### Copia de seguridad de los datos

```bash
# Copia la BD de usuarios y chats del contenedor al equipo
docker compose cp backend:/app/data/thermodrive_app.db ./thermodrive_app.db.bak
```
 
---
 
## 9. Actualizar la aplicación conservando los datos
 
Los datos del usuario están en `thermodrive_app.db` (y los registros en `backend/logs/`). El código se puede actualizar sin tocarlos.
 
### 9.1 Copia de seguridad (antes de actualizar)
 
Con el backend **parado**, copia el archivo:
 
```bash
# Windows
copy thermodrive_app.db thermodrive_app.db.bak
 
# Linux / macOS
cp thermodrive_app.db thermodrive_app.db.bak
```
 
### 9.2 Actualización (ejecución local)
 
```bash
# 1. Parar backend y frontend (Ctrl + C en cada terminal)
 
# 2. Descargar los cambios
git pull
 
# 3. Reinstalar dependencias
python -m pip install -r requirements.txt
cd frontend && npm install && cd ..
 
# 4. Comparar .env con .env.example por si hay variables nuevas
 
# 5. Regenerar la base RAG SOLO si cambiaron manuales o parámetros (sección 6)
cd backend && python -m rag.ingestion.build_index && cd ..
 
# 6. Arrancar de nuevo (sección 5)
```
 
### 9.3 Actualización (Docker)
 
```bash
git pull
docker compose up --build -d
```
 
Los volúmenes mantienen los datos.
 
### 9.4 Restaurar una copia de seguridad
 
Con el backend parado, sustituye `thermodrive_app.db` por la copia (`thermodrive_app.db.bak`) y vuelve a arrancar.
 
### 9.5 Qué se conserva y qué se regenera
 
| Elemento | Al actualizar |
|---|---|
| `thermodrive_app.db` (usuarios y chats) | Se conserva |
| `thermodrive_rag.db` | Se regenera solo si ejecutas el generador |
| `.env` | Se conserva (no está en Git) |
| `backend/logs/` | Se conserva (no está en Git) |

**Migración automática de `thermodrive_app.db`:** al arrancar, el backend añade las columnas que falten (por ejemplo `role` y `active` de los usuarios) y conserva los datos existentes. Aun así, haz la copia de seguridad de la sección 9.1 antes de actualizar.
 
---
 
## 10. Arquitectura y flujo de datos
 
Las capas van siempre en el mismo sentido, de la vista a la base de datos:
 
- **Frontend:** vistas (`pages/`, `components/`) → hooks (`useChat`, `useConversations`) y sesión (`auth.tsx`) → `services/api.ts`, el único sitio que llama al backend.
- **Backend:** `api/routers/` (endpoints HTTP) → `core/` (autenticación y registro) y `rag/` (lógica del RAG; `rag/pipeline.py` orquesta) y `db/repositories/` (el único sitio con consultas a la BD) → `db/models.py`.
---
 
## 11. API

La documentación interactiva (Swagger), con los modelos de cada petición y respuesta, está en <http://localhost:8000/docs>.

| Método | Ruta | Sesión | Qué hace |
|---|---|---|---|
| `POST` | `/api/auth/register` | no | Crea una cuenta activa de rol `user` (`username`, `password` ≥ 8 caracteres). Si se envía `role`, solo se admite `user`. Cualquier otro valor devuelve `422` |
| `POST` | `/api/auth/login` | no | Devuelve `token` y `user` |
| `POST` | `/api/auth/logout` | sí | Invalida el token |
| `GET` | `/api/auth/me` | sí | Usuario de la sesión actual |
| `GET` | `/api/admin/users` | sí, rol `admin` | Lista las cuentas |
| `PATCH` | `/api/admin/users/{user_id}` | sí, rol `admin` | Cambia el rol o el estado activo de una cuenta |
| `POST` | `/api/chat` | sí | Pregunta al asistente y la guarda (`conversation_id`, `message_id`, `message`, `engine_version`, `profile`) |
| `POST` | `/api/chat/{message_id}/cancel` | sí | Cancela la pregunta; si ya estaba guardada, se borra con su respuesta |
| `POST` | `/api/voice/transcribe` | sí | Dictado por voz: recibe la grabación como formulario `multipart/form-data` en el campo `file` (`audio/webm`, `audio/mp4`, `audio/ogg`...; máx. 8 MiB) y devuelve `{"text": ...}`. No guarda el audio |
| `GET` | `/api/conversations` | sí | Chats del usuario con sus mensajes |
| `GET` | `/api/conversations/{id}` | sí | Consulta un chat del usuario con sus mensajes |
| `PATCH` | `/api/conversations/{id}` | sí | Renombrar (`title`) o marcar favorita (`favorite`) |
| `POST` | `/api/conversations/{id}/duplicate` | sí | Duplica el chat |
| `DELETE` | `/api/conversations/{id}` | sí | Borra el chat y sus mensajes |
| `GET` | `/api/versions`, `/api/documents` | no | Versiones del motor y documentación indexada |
| `GET` | `/api/documents/{filename}/file` | no | Abre el PDF original |

La documentación web es de solo lectura: permite listar y abrir los PDF indexados, no subirlos ni eliminarlos. Los cambios se aplican [regenerando la base RAG](#6-sistema-rag-generar-y-regenerar-la-base-documental). La aplicación no ofrece un modo simulado.

---
 
## 12. Pruebas automatizadas
 
Instala las dependencias de desarrollo desde la raíz:
 
```bash
python -m pip install pytest
```
 
Pruebas unitarias (las de integración se excluyen por defecto):
 
```bash
python -m pytest -v
```
 
Pruebas de integración (consultan la base documental y cargan el modelo de embeddings; pueden necesitar una primera descarga del modelo):
 
```bash
python -m pytest -o addopts= -m integration -v
```

Pruebas que validan decisiones de alcance:

- La autenticación, los roles y el aislamiento de historiales se comprueban con varias cuentas en `backend/tests/api/test_auth_roles.py` (13 pruebas): la contraseña no se guarda en claro, el registro solo crea cuentas de usuario y rechaza el rol administrador y los roles desconocidos, el cierre de sesión invalida el token, un usuario no puede leer, renombrar, duplicar ni borrar conversaciones de otro, un usuario normal recibe `403` en las rutas de administración, un administrador puede desactivar y reactivar cuentas, no puede quitarse su rol y no ve conversaciones ajenas.
- El registro de consultas fallidas ([sección 13](#13-registro-de-auditoría-de-consultas)) se valida en `backend/tests/api/test_chat_audit.py` y `backend/tests/unit/test_audit_log.py`.
- El alcance de solo lectura de la documentación ([sección 17](#17-estado-del-proyecto-alcance-y-validación)) se valida en `backend/tests/api/test_documents.py`.

Evaluación del RAG con la batería de `backend/evaluation/datasets/benchmark.json` (los resultados se guardan en `backend/evaluation/resultados/`):

```bash
cd backend
python -m evaluation.run_benchmark --modo recuperacion   # sin LLM ni coste
python -m evaluation.run_benchmark --modo completo --pausa 40
python -m evaluation.evaluar_riesgo                      # nivel de riesgo, sin LLM ni coste
```

**Nivel de riesgo.** Cada respuesta lleva un nivel de riesgo (bajo, medio o alto) calculado con reglas fijas en `backend/rag/riesgo.py`, sin el LLM, a partir de la pregunta y de datos de la propia documentación: severidad de los DTC, perfil autorizado de los procedimientos, prioridad de los boletines, componentes de alta tensión del catálogo y la guía de testigos. El frontend lo muestra como una etiqueta encima de la respuesta que se despliega con los motivos. `evaluar_riesgo` lo compara con los niveles esperados de `backend/evaluation/datasets/riesgo.json`, etiquetados a mano.

---
 
## 13. Registro de auditoría de consultas
 
El backend añade una línea JSONL por cada intento procesado en `backend/logs/consultas.jsonl`. Cada línea incluye un `attempt_id` único, la relación con usuario, conversación y mensaje (cuando está disponible), versión, perfil, estado, evidencia, documentos y duración. Los reintentos de una misma pregunta pueden compartir `message_id`, pero cada ejecución tiene un `attempt_id` distinto.
 
El historial completo de preguntas y respuestas permanece en `thermodrive_app.db`; el JSONL es un registro de auditoría complementario.

### Consultas fallidas

Las consultas fallidas **no se guardan en el historial** de la conversación, pero **sí se registran** en `consultas.jsonl`. El campo `estado` indica el resultado de cada intento:

| `estado` | Cuándo se registra | Campo `error` |
|---|---|---|
| `completada` | La respuesta se generó y se guardó en el historial | Vacío |
| `error` | Falló el pipeline RAG o el servicio de IA (Groq) | Código del error del servicio de IA o tipo de excepción |
| `error_persistencia` | La respuesta se generó pero no se pudo guardar en el historial | Tipo de excepción |

El campo `error` solo guarda un código o el nombre de la excepción, no el mensaje completo ni la traza, para no registrar datos internos. El detalle técnico se escribe en el log del servidor.

No se registran como fallo:

- **Las preguntas canceladas** por el usuario: responden `409` y no generan entrada.
- **Los reintentos** de una pregunta ya respondida: devuelven la respuesta guardada sin volver a ejecutar el RAG ni añadir una entrada nueva.

Si falla la escritura del propio registro, el chat no se interrumpe: el error se anota en el log del servidor.
 
Los archivos de `backend/logs/` están excluidos de Git porque pueden contener texto introducido por usuarios e identificadores. **No subas registros reales al repositorio.**
 
---
 
## 14. Estructura del repositorio
 
```
.env.example                  Plantilla de variables de entorno (se versiona)
.env                          Variables reales (NO se versiona)
requirements.txt              Dependencias de Python del backend
thermodrive_rag.db            BD del RAG (la genera `python -m rag.ingestion.build_index`)
thermodrive_app.db            Usuarios y chats (se crea sola; no se versiona)
frontend/                     Interfaz React + Vite
  src/config.ts               Única lectura de variables VITE_*
  src/pages/, components/     Vistas (AdminPage.tsx: administración de cuentas)
  src/hooks/                  useChat, useConversations
  src/auth.tsx                Sesión
  src/services/api.ts         Único punto de llamada al backend
  src/assets/logo_bugia/      Originales del logo de BUG-IA (SVG y PNG, versión clara y oscura)
  public/                     Logos que sirve la web (bug-ia-dark.png y bug-ia-light.png según el tema; favicon: bug-ia-favicon.png)
backend/                      API FastAPI
  config.py                   Única lectura de variables de entorno
  main.py                     Arranque, CORS, registro de rutas y comprobación de la BD del RAG
  api/                        Contrato HTTP
    schemas.py                Modelos Pydantic de la API
    routers/                  Endpoints (auth, admin, chat, conversations, documents: incluye /api/versions; voice: dictado)
  core/                       auth.py (PBKDF2 + token con hash), audit_log.py (registro JSONL con traza)
  rag/                        Asistente RAG
    pipeline.py               Flujo completo de una consulta (responder)
    responses.py              Formato único de respuesta y pasos visibles
    safety.py                 Avisos de seguridad deterministas
    riesgo.py                 Nivel de riesgo de la consulta (bajo, medio, alto) con reglas fijas
    texto.py, embeddings.py   Normalización compartida y modelo e5
    ingestion/                catalog.py, loader.py, chunking.py, build_index.py
    retrieval/                store.py (lectura de la BD), search.py (vectores + códigos), context.py
    query/                    version.py, ambiguity.py (desde el catálogo), analyzer.py (LLM)
    generation/               llm_client.py (Groq), prompts.py, grounding.py (citas validadas)
  db/                         Modelos Peewee, repositorios y manuales (manual_htm240/)
  evaluation/                 run_benchmark.py, evaluar_riesgo.py y datasets/ (benchmark.json, riesgo.json)
  tests/                      unit/, api/, integration/ (marca integration)
  logs/                       Registro de consultas (no se versiona)
```
 
---
 
## 15. Resolución de problemas frecuentes
 
| Problema | Causa probable | Solución |
|---|---|---|
| `python` no se reconoce | Python no instalado o no está en el PATH | Instala Python 3.10+ y marca «Add to PATH». Prueba `python3` o `py` |
| `pip install` falla | Versión antigua de Python o falta de entorno virtual | Usa Python 3.10+, crea el entorno virtual (paso 1) y ejecuta `python -m pip install --upgrade pip` |
| `npm install` falla | Node demasiado antiguo o sin conexión | Actualiza a Node 18+/20 LTS; borra `frontend/node_modules` y reintenta |
| El chat responde «La documentación técnica no está disponible» (503) | `thermodrive_rag.db` no existe o se generó con otro modelo de embeddings (el registro del backend indica cuál) | `cd backend` y `python -m rag.ingestion.build_index` (el backend la carga en la siguiente consulta) |
| Error por falta de `GROQ_API_KEY` | `.env` sin clave, mal ubicado o backend sin reiniciar | Comprueba que `.env` está en la **raíz**, que la clave es correcta, y reinicia el backend |
| Error 401/403 de Groq | Clave inválida, revocada o mal copiada (espacios o comillas) | Genera otra clave en console.groq.com y reemplázala |
| Error 429 o respuestas que fallan a ratos | Límite de uso del plan gratuito de Groq (8.000 tokens por minuto). Cada pregunta hace dos llamadas, unos 4.000 tokens | Espera unos minutos y reintenta con el botón de reintento (no duplica la pregunta). Evita enviar preguntas seguidas |
| La respuesta dice que no hay información suficiente | La documentación no contiene el dato, o ninguna cita del modelo se encontró en los fragmentos (R07) | Es el comportamiento seguro previsto: no se inventa la respuesta. «Pasos seguidos» muestra qué se buscó y qué falta |
| Una pregunta recibe una petición de aclaración en vez de respuesta | La versión del selector no coincide con la de la pregunta, o la pregunta nombra un componente del que hay varios («la bomba») | Elige la versión correcta en el selector o responde con el componente (código o nombre) |
| `Address already in use` / puerto ocupado | Otro proceso usa el 8000 o el 5173 | Cierra el proceso o cambia `API_PORT` (y `VITE_API_URL` y `CORS_ORIGINS` en consecuencia) |
| El frontend dice que no puede conectar | `VITE_API_URL` incorrecta o servicios sin reiniciar | Revisa `VITE_API_URL`, comprueba que el backend responde en `/api/versions` y reinicia `npm run dev` |
| Error de CORS en la consola del navegador | `CORS_ORIGINS` no incluye el origen del frontend | Añade el origen (p. ej. `http://localhost:5173`) y reinicia el backend |
| Te devuelve siempre al login | Sesión caducada, cerrada o abierta en otro navegador (401) | Inicia sesión de nuevo; solo hay una sesión activa por usuario |
| «Cuenta desactivada. Contacta con un administrador» al iniciar sesión (403) | Un administrador desactivó la cuenta | Pide a un administrador que la active desde **Administración** |
| No aparece el botón **Administración** | La cuenta no tiene rol `admin`, o la sesión se abrió antes de asignarlo | Pide a un administrador que cambie tu rol o usa el comando local de la sección 7. Después, cierra sesión y vuelve a entrar |
| `403` en `/api/admin/...` | La cuenta no es administradora | Usa una cuenta con rol `admin` |
| Pantalla en blanco tras iniciar sesión | Error de ejecución del frontend; Vite no recogió un cambio (frecuente en WSL con OneDrive) | Abre la consola del navegador (F12), reinicia `npm run dev` y recarga con Ctrl + Shift + R |
| «No hay ningún micrófono activo» al dictar | Windows no ofrece ningún micrófono: en portátiles suele estar desactivado el interno («Varios micrófonos» o «Matriz de micrófonos») | Actívalo en Configuración > Sistema > Sonido > Todos los dispositivos de sonido (o en Panel de control > Sonido > Grabación, con «Mostrar dispositivos deshabilitados») y vuelve a pulsar el micrófono |
| «El navegador no permite grabar audio en esta página» al dictar | El navegador solo permite grabar en `localhost` o con HTTPS | Abre la aplicación desde `localhost` o publícala con HTTPS |
| «El servicio de IA no está disponible por un problema de configuración» | Falta `GROQ_API_KEY` o no es válida. No afecta al login, a los roles ni al historial | Revisa la clave en `.env` (sección 3) y reinicia el backend |
| La primera consulta tarda mucho | Descarga del modelo de embeddings | Es normal la primera vez; necesita internet. Las siguientes son más rápidas |
| La descarga del modelo falla | Sin internet, proxy o firewall | Comprueba la conexión y reintenta; en redes restringidas, permite el acceso a huggingface.co |
| Los cambios del `.env` no se aplican | Servicios no reiniciados | Reinicia backend y frontend |
| Respuestas distintas o sin resultados tras cambiar de modelo de embeddings | La BD se generó con otro modelo | Regenera la BD RAG con el mismo `EMBEDDING_MODEL` |
| `copy` o `cp` no funciona | Comando de otro sistema operativo | Windows: `copy`; Linux/macOS: `cp` |
| `python -m pytest` no encuentra pytest | Faltan dependencias de desarrollo | `python -m pip install pytest` |
 
Si el problema persiste, ejecuta el backend con `LOG_LEVEL=DEBUG` en el `.env` y revisa la salida de la terminal.
 
---
 
## 16. Seguridad
 
- Nunca subas `.env`, claves ni `thermodrive_app.db` a Git.
- No pongas secretos en variables con prefijo `VITE_`: llegan al navegador.
- No subas registros reales de `backend/logs/`.
- La clave de Groq va solo en `.env`, nunca en `.env.example`.
- La página **Privacidad del prototipo** (`/privacidad`) está enlazada desde el acceso y desde **Sistema**. Explica los datos almacenados, el uso de Groq y la conservación actual. Las conversaciones se pueden borrar desde el historial. Las cuentas y los registros técnicos se conservan hasta que los elimina la persona responsable de la instalación.

### Comprobación de permisos y credenciales

**Corrección 3-33.** Se comprobaron los permisos, la caducidad en el límite del plazo y la migración de SQLite con una base temporal. Las cuentas antiguas pudieron volver a autenticarse y recuperar su historial. En Edge, con la API real, se verificó que el aviso de privacidad es accesible con y sin sesión y que, al recargar con un token caducado, el navegador elimina la sesión y vuelve al acceso.


**Corrección 3-27.** Las 11 pruebas de API pasaron en una base temporal, incluida la comprobación de que el registro rechaza el rol administrador y de que una cuenta normal no puede cambiar su propio rol. En Edge, con el frontend compilado y la API real, se comprobó el registro sin selector de rol, la asignación del primer administrador con el comando local, el acceso al panel solo con rol administrador y el cambio de rol desde el panel. El historial de la cuenta normal se mostró solo en su propia sesión.


**7 de diciembre de 2026 · commit revisado: `9070653`.**

- **Permisos.** Pasaron las 10 pruebas de `backend/tests/api/test_auth_roles.py` en una base temporal. Se comprobó el aislamiento de conversaciones, el rechazo a cuentas sin rol administrativo en Administración, la desactivación de cuentas y la invalidación de sesiones al cerrar sesión. La versión revisada permitía elegir el rol administrador al registrarse. La corrección posterior limita el alta pública a cuentas de usuario.
- **Credenciales.** Git ignora `.env` y la base de usuarios. Las contraseñas se almacenan con PBKDF2-SHA256 y sal aleatoria. El backend guarda el hash SHA-256 del token de sesión, y el navegador conserva el token en `localStorage`. En el commit revisado, la sesión carecía de caducidad automática. Una compilación de Vite con un valor de prueba en `GROQ_API_KEY` confirmó que ese valor no aparecía en el JavaScript generado.
- **Alcance del escaneo.** Se revisaron 839 objetos de texto del historial accesible de `origin/main` y `origin/frontend` mediante patrones de Groq, GitHub, OpenAI, AWS, Stripe y claves privadas PEM. No se encontraron coincidencias. La revisión excluyó archivos binarios, otros servicios y credenciales que no encajan en esos patrones.

Para repetir la comprobación de permisos, activa el entorno virtual y ejecuta desde la raíz:

```bash
python -m pip install pytest
python -m pytest -q backend/tests/api/test_auth_roles.py
```

---

## 17. Estado del proyecto, alcance y validación

### Gestión documental (alcance decidido)

La gestión de documentos desde la web es **de solo lectura**:

| Acción | Desde la web | Cómo se hace |
|---|---|---|
| Listar los documentos indexados | Sí | `GET /api/documents` |
| Abrir un PDF | Sí | `GET /api/documents/{filename}/file` |
| Subir, sustituir o eliminar documentos | **No** (fuera de alcance) | Añadir o quitar los PDF en `MANUALS_DIR` y [regenerar la base RAG](#6-sistema-rag-generar-y-regenerar-la-base-documental) |

No existe ningún endpoint de escritura sobre documentos. Ampliar este alcance requiere aprobación previa e implementar los endpoints con validación de archivos, permisos y pruebas.

Validación: `backend/tests/api/test_documents.py`.

### Registro de consultas fallidas (decidido)

Las consultas fallidas no se guardan en el historial, para permitir reintentos sin duplicados, y sí se registran en el registro de auditoría con su estado y código de error. Detalle en la [sección 13](#13-registro-de-auditoría-de-consultas).

Validación: `backend/tests/api/test_chat_audit.py` y `backend/tests/unit/test_audit_log.py`.

### Autenticación, roles e historial personalizado (tarea 8)

**2 de diciembre de 2026.** Implementado el sistema multiusuario. La comprobación de la restricción del alta pública está documentada en la [sección 16](#16-seguridad).

| Requisito | Estado | Dónde |
|---|---|---|
| Registro, inicio y cierre de sesión con credenciales propias | Hecho | [Sección 7](#autenticación-y-sesiones) |
| Contraseñas seguras | Hecho: PBKDF2-SHA256 con sal; del token solo se guarda su hash | Sección 7 |
| Historial asociado a cada usuario; nadie accede al de otro | Hecho: el acceso a una conversación ajena responde `404` en todas las operaciones | Sección 7 y `test_auth_roles.py` |
| Roles administrador y usuario | Hecho: `role` y `active` en la tabla `users`, panel **Administración** y rutas `/api/admin/users` | [Sección 7](#roles-y-administración-de-cuentas) |
| Persistencia tras reiniciar o actualizar | Hecho en ejecución local: `thermodrive_app.db` no se borra y se migra sola | [Sección 9](#9-actualizar-la-aplicación-conservando-los-datos) |
| Compatibilidad con Docker | Hecho: `docker-compose.yml` guarda `thermodrive_app.db` en el volumen `app_data` (`APP_DB_NAME=/app/data/thermodrive_app.db`) | [Sección 8](#8-ejecución-con-docker) |
| Pruebas con diferentes cuentas | Hecho: pruebas automáticas y comprobación en el navegador con varias cuentas (administrador y usuarios), verificando que cada una ve solo su historial | `backend/tests/api/test_auth_roles.py` |

Decisiones de alcance:

- El administrador **solo gestiona cuentas** (listar, cambiar rol, activar y desactivar); no accede a conversaciones ajenas, para proteger la privacidad de los técnicos.
- Las cuentas se desactivan en lugar de borrarse, para no perder historiales por accidente.
- Se mantiene **una sesión activa por cuenta**. Entrar desde otro dispositivo invalida la sesión anterior. La caducidad se aplica desde el inicio de sesión.
- No existe un rol de Supervisor: el perfil de consulta (`mechanic` o `user`) solo adapta la respuesta y no concede permisos.

### Instalación limpia (A-251)

**1 de diciembre de 2026.** Validada en una copia nueva del commit `2b593d8` en Linux (WSL2, x86-64), con Python 3.12.3, PyTorch 2.15.0+cpu, Node.js 18.19.1 y npm 9.2.0. Se creó un entorno virtual nuevo y se usó la base documental incluida, sin regenerarla.

- Instalación: `pip install -r requirements.txt`, `pip check` sin conflictos, y `npm ci` desde el archivo de bloqueo. El frontend pasó `npm run typecheck` y `npm run build`.
- Prueba en Chromium: alta e inicio de sesión, consulta con aclaración de versión, recuperación del chat tras recargar, listado de 31 documentos y acceso a un PDF.
- La prueba local no usó una clave de Groq. No valida la generación de respuestas técnicas con Groq ni la instalación en Windows o macOS.

La entrega reproducible es el repositorio con este README, `requirements.txt`, `frontend/package-lock.json` y `.env.example`. Un enlace a una demo puede acompañarla, pero no sustituye al código ni a las instrucciones.

### Ejecución con Docker (A-276)

**1 de diciembre de 2026.** Validada en Windows con Docker Desktop, en la rama `feature/docker`, con `docker compose up --build -d`.

- Construcción: imágenes del backend (Python 3.12, PyTorch CPU) y del frontend (Vite + NGINX) generadas sin errores; la clave de Groq se lee del `.env` al arrancar y no se incluye en ninguna imagen.
- Prueba en navegador: `GET /api/versions` responde desde el contenedor, registro e inicio de sesión, consulta completa con respuesta de Groq, fuente citada (HTM240-PRC-002) y evidencia alta, listado de documentos y apertura de un PDF desde *Documentación*.
- Persistencia: tras recrear los contenedores (`docker compose up -d --force-recreate`), el usuario y la conversación se conservan en el volumen `app_data`.

**3 de diciembre de 2026.** Revalidada en Windows con Docker Desktop tras unir `feature/docker` a `main` y añadir el modelo de embeddings en la imagen, el `HEALTHCHECK` y el usuario sin privilegios:

- Construcción de ambas imágenes sin errores; el backend aparece como `healthy` y el frontend espera a que lo esté.
- `GET /api/versions`, frontend en el puerto 5173 (incluida la ruta `/login`), `VITE_API_URL` incrustada en el build y cabecera CORS para `http://localhost:5173`.
- Registro, inicio de sesión, `GET /api/auth/me`, historial propio, listado de 31 documentos y descarga de un PDF.
- Una consulta a `POST /api/chat` recorrió la recuperación RAG dentro del contenedor (con el modelo incluido en la imagen) y llegó a Groq, que rechazó la clave del `.env` de esa máquina (`provider_authentication`, respuesta `503`). La generación con Groq quedó validada el 1/12 y debe repetirse con una clave válida.
- El contenedor se ejecuta como el usuario `app`, y la imagen no contiene `.env` ni las pruebas.
- Persistencia: tras `docker compose down` y `docker compose up -d`, la cuenta de prueba sigue existiendo en `app_data` y el registro de auditoría se conserva en `app_logs`.

