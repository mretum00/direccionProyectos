# ThermoDrive · Asistente técnico ARSOFT AI
 
Asistente técnico basado en RAG (Retrieval-Augmented Generation) sobre la documentación del sistema ficticio **HTM-240 / ThermoDrive**. El usuario hace preguntas en lenguaje natural; el backend busca los fragmentos relevantes de los manuales, los pasa a un LLM (Groq) y devuelve la respuesta junto con las fuentes consultadas.
 
> **Aviso de uso educativo:** HTM-240 es un sistema ficticio utilizado con fines educativos. Esta aplicación no sustituye a los manuales oficiales ni a la evaluación de un profesional. La interfaz muestra este aviso de forma permanente.
 
- **Frontend:** React + Vite (TypeScript)
- **Backend:** Python + FastAPI
- **RAG:** SQLite (`thermodrive_rag.db`) + embeddings multilingües + LLM de Groq
- **Persistencia de usuarios y chats:** SQLite (`thermodrive_app.db`)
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
cd <nombre del repositorio>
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
| `CORS_ORIGINS` | No | Ver `.env.example` | Orígenes permitidos, separados por comas. La plantilla admite `http://localhost:5173` y `http://127.0.0.1:5173` |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` |
| `DB_NAME` | No | `thermodrive_rag.db` | BD vectorial (ruta relativa a la raíz del repo, o absoluta) |
| `APP_DB_NAME` | No | `thermodrive_app.db` | BD de usuarios, roles e historial (ruta relativa a la raíz del repo, o absoluta). En Docker debe apuntar a un volumen (por ejemplo `/data/thermodrive_app.db`) para conservar los datos al reiniciar o actualizar |
| `MANUALS_DIR` | No | `manual_htm240` | Carpeta de manuales a indexar (relativa a `backend/db/`, o absoluta) |
| `EMBEDDING_MODEL` | No | `paraphrase-multilingual-MiniLM-L12-v2` | Modelo de embeddings. **Debe ser el mismo al generar la BD y al responder** |
| `LLM_MODEL` | No | `openai/gpt-oss-20b` | Modelo de Groq |
| `LLM_TEMPERATURE` | No | `0.1` | Temperatura del LLM |
| `RAG_TOP_K` | No | `5` | Fragmentos que se pasan al LLM |
| `RAG_DICTIONARY_TOP_K` | No | `3` | Términos del glosario usados para reescribir la consulta |
| `RAG_DICTIONARY_MIN_SCORE` | No | `0.3` | Puntuación mínima de los términos del glosario |
| `RAG_CHUNK_SIZE` | No | `600` | Tamaño de los fragmentos al indexar |
| `RAG_CHUNK_OVERLAP` | No | `120` | Solape entre fragmentos al indexar |
| `SOURCE_EXCERPT_CHARS` | No | `700` | Longitud del extracto mostrado en cada fuente |
| `RAG_EVIDENCE_MIN_SCORE` | No | ver `config.py` | Similitud mínima: por debajo, la consulta termina «sin evidencia» y no se llama al generador |
| `RAG_EVIDENCE_HIGH_SCORE` | No | ver `config.py` | Similitud a partir de la cual la evidencia se marca como `high` |
| `RAG_AMBIGUITY_DETECTION_ENABLED` | No | ver `config.py` | R06: pide aclaración ante preguntas técnicas ambiguas («la bomba») |
| `RAG_EVIDENCE_SUFFICIENCY_ENABLED` | No | ver `config.py` | R07: comprueba que los fragmentos contienen los datos pedidos antes de generar |
| `RAG_CLAIM_VERIFICATION_ENABLED` | No | ver `config.py` | Segunda pasada que verifica las afirmaciones de la respuesta frente a los fragmentos |
 
> Los tres interruptores (R06, R07 y verificación) **desactivan esa comprobación si están a `false`**. Para validar el sistema completo deben estar activados; comprueba sus valores en `backend/config.py` y en `.env.example`.
 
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
python backend/db/database_generator.py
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
| `thermodrive_rag.db` | Fragmentos de los manuales con sus embeddings | `backend/db/database_generator.py` | **Sí: el generador la borra y la recrea cada vez** |
| `thermodrive_app.db` | Usuarios (con su sesión) e historial de chats | Se crea sola al arrancar el backend | **Nunca se borra** |
 
### Generar la base RAG
 
```bash
python backend/db/database_generator.py
```
 
El script lee los manuales de `MANUALS_DIR` (por defecto `manual_htm240`, relativa a `backend/db/`), los divide en fragmentos (`RAG_CHUNK_SIZE` / `RAG_CHUNK_OVERLAP`) y calcula sus embeddings con `EMBEDDING_MODEL`.
 
### Cuándo hay que regenerarla
 
- Si `thermodrive_rag.db` no existe.
- Si cambian, se añaden o se eliminan manuales.
- Si cambias `EMBEDDING_MODEL`, `RAG_CHUNK_SIZE` o `RAG_CHUNK_OVERLAP`.
Tras regenerarla, reinicia el backend. **Regenerar la base RAG no afecta a usuarios ni a chats**, que están en `thermodrive_app.db`.
 
### Cómo funciona una consulta
 
El orquestador es `backend/services/rag_pipeline.py` (`armar_respuesta`), llamado desde `POST /api/chat`. Los **avisos de seguridad** son deterministas y se calculan siempre al principio: acompañan a cualquier respuesta, también a las aclaraciones. Después, cada fase puede terminar la consulta antes de tiempo:
 
| Fase | Qué hace | Puede terminar con |
|---|---|---|
| 1. Comprobaciones previas | Versión del selector válida; la pregunta no contradice esa versión ni compara varias; la pregunta no es ambigua (R06). No llama al LLM | Petición de aclaración |
| 2. Preparar la pregunta | Reformula con el historial y la traduce a lenguaje técnico (usa el LLM) | Repetir la aclaración si la respuesta no elige opción |
| 3. Buscar | Búsqueda vectorial de los `RAG_TOP_K` fragmentos más cercanos de la versión elegida | «Sin evidencia» si la mejor similitud no alcanza `RAG_EVIDENCE_MIN_SCORE` |
| 4. Cobertura (R07) | Comprueba que los fragmentos contienen los datos concretos pedidos; al generador solo llegan fragmentos con cita literal validada | «Sin evidencia» (cobertura insuficiente) o respuesta limitada a lo respaldado (cobertura parcial) |
| 5. Generar | Respuesta del LLM de Groq solo con los fragmentos validados | Mensaje preventivo si falla Groq y hay avisos de seguridad |
| 6. Revisar y cerrar | Verifica las afirmaciones (si hay alguna sin respaldo, la respuesta se limita a las que tienen cita literal), construye las fuentes y los pasos | Respuesta final |
 
La respuesta incluye el nivel de evidencia (`high`, `medium` o `insufficient`), las fuentes, el número de documentos consultados, los avisos de seguridad y los **pasos seguidos** (campo `steps`), que la interfaz muestra en «Pasos seguidos». Si no hay evidencia suficiente en los manuales, el asistente lo indica en lugar de inventar la respuesta. Si no se puede comprobar la cobertura (R07), tampoco responde: no genera datos sin verificar.
 
> **Coste en llamadas a Groq:** una sola pregunta puede hacer hasta cinco llamadas (reformular, traducir, cobertura, generar y verificar). Con el plan gratuito esto aumenta la latencia y la probabilidad de error 429.
 
---
 
## 7. Uso de la aplicación
 
1. Abre <http://localhost:5173>.
2. **Primera vez:** pulsa **Regístrate** y crea tu usuario (la contraseña debe tener al menos 8 caracteres). Después inicia sesión.
3. En la cabecera, abre el **selector de motor**, elige la **versión** (`V1.0`, `V1.1` o `V2.0`) y, si procede, el **perfil**.
4. Escribe tu pregunta y envíala. Verás la respuesta y el **panel de evidencia** con las fuentes y los documentos consultados.
5. Gestión de conversaciones: **renombrar**, **marcar como favorita**, **duplicar** y **borrar**.
6. Puedes cancelar una pregunta en curso: no se guardará.
7. Tus conversaciones se guardan en el servidor y se cargan cada vez que inicias sesión, desde cualquier navegador.
### Autenticación y sesiones
 
- Al iniciar sesión, el backend devuelve un **token**; el frontend lo guarda y lo envía en cada petición (`Authorization: Bearer <token>`).
- En la BD solo se guarda su **hash** (`users.token_hash`).
- Cada usuario tiene **una sola sesión activa**, que **no caduca automáticamente**. Se invalida al cerrar sesión, iniciar otra sesión con la misma cuenta o desactivar la cuenta. La cuenta se puede usar desde cualquier dispositivo con las mismas credenciales y el historial es el mismo en todos; si se entra desde un segundo dispositivo, la sesión del primero se cierra y el frontend lo avisa.
- Si el token deja de ser válido, las rutas protegidas responden `401` y el frontend vuelve a la pantalla de login. Al abrir la app, el frontend comprueba el token con `GET /api/auth/me`.
- Las contraseñas se guardan con PBKDF2-SHA256 (600.000 iteraciones) y sal aleatoria; el token es aleatorio y de la BD solo se conserva su hash SHA-256.
**Limitación conocida del prototipo: las sesiones no caducan automáticamente.** Se acepta porque es un prototipo educativo de uso local, con datos ficticios y sin información sensible. En un entorno real habría que añadir una fecha de expiración al token (por ejemplo `token_expires_at`), rechazar los tokens caducados con `401`, limitar los intentos de inicio de sesión y servir la aplicación por HTTPS.

### Roles y administración de cuentas

- **Usuario (`user`):** el registro público crea una cuenta activa con este rol. Puede usar el chat y gestionar su propio historial.
- **Administrador (`admin`):** además, tiene acceso a **Administración** en la cabecera. Desde ese panel puede listar cuentas, cambiar su rol y activarlas o desactivarlas. El backend exige el rol `admin` para estas operaciones. No puede acceder a conversaciones ajenas. Desactivar una cuenta cierra su sesión sin borrar su historial.
- **Perfil de consulta (`mechanic` o `user`):** adapta la respuesta; no cambia el rol ni concede permisos. No existe un rol de Supervisor.

Para asignar el primer administrador, registra primero la cuenta y ejecuta desde la raíz, con el entorno virtual del backend activado y la misma configuración de base de datos:

```bash
python backend/scripts/crear_admin.py nombre_del_usuario
```

El script asigna el rol `admin` y activa la cuenta. Las operaciones de gestión se documentan en el [contrato de la API](docs/API_CONTRACT.md#administración-de-cuentas).

Reglas de la administración:

- El rol nunca se acepta desde la petición de registro: aunque se envíe `"role": "admin"`, la cuenta se crea como `user`. El único camino para crear un administrador es el script anterior o el panel de otro administrador.
- Un administrador **no puede quitarse su propio rol ni desactivar su propia cuenta**, y siempre debe quedar al menos un administrador activo (en ambos casos el backend responde `400`).
- Las cuentas **se desactivan, no se borran**: borrar un usuario eliminaría en cascada sus conversaciones. Una cuenta desactivada pierde su sesión y no puede iniciar sesión (`403`) hasta que un administrador la reactive; su historial se conserva.
- El administrador gestiona cuentas, no contenido: no puede leer, modificar ni borrar las conversaciones de otros usuarios (recibe `404`, igual que cualquier otra cuenta).
- Las bases de datos creadas antes de los roles se actualizan solas al arrancar el backend: se añaden las columnas `role` (por defecto `user`) y `active` (por defecto activa) sin perder usuarios ni conversaciones. Tras la migración, asigna el primer administrador con el script.
 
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

### Comandos

```bash
# Primera vez y tras cada actualización (la primera construcción tarda varios minutos)
docker compose up --build -d

# Ver registros
docker compose logs -f

# Estado de los contenedores
docker compose ps

# Parar (conserva los datos)
docker compose down
```

URLs: frontend en <http://localhost:5173> y backend en <http://localhost:8000>.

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
- `.dockerignore` deja fuera de las imágenes `.env`, la BD de usuarios, los registros, las pruebas, la documentación y los entornos locales.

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
python backend/db/database_generator.py
 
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
- **Backend:** `routers/` (endpoints HTTP) → `services/` (lógica: `auth.py`, `rag_pipeline.py`…) y `db/repositories/` (el único sitio con consultas a la BD) → `db/models.py`.
---
 
## 11. API

La documentación interactiva está en <http://localhost:8000/docs>. El [contrato de la API](docs/API_CONTRACT.md) detalla las peticiones, las respuestas, los errores y los ejemplos reproducibles.

| Método | Ruta | Sesión | Qué hace |
|---|---|---|---|
| `POST` | `/api/auth/register` | no | Crea una cuenta activa con rol `user` (`username`, `password` ≥ 8 caracteres) |
| `POST` | `/api/auth/login` | no | Devuelve `token` y `user` |
| `POST` | `/api/auth/logout` | sí | Invalida el token |
| `GET` | `/api/auth/me` | sí | Usuario de la sesión actual |
| `GET` | `/api/admin/users` | sí, rol `admin` | Lista las cuentas |
| `PATCH` | `/api/admin/users/{user_id}` | sí, rol `admin` | Cambia el rol o el estado activo de una cuenta |
| `POST` | `/api/chat` | sí | Pregunta al asistente y la guarda (`conversation_id`, `message_id`, `message`, `engine_version`, `profile`) |
| `POST` | `/api/chat/{message_id}/cancel` | sí | Cancela la pregunta; si ya estaba guardada, se borra con su respuesta |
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
python -m pip install -r requirements-dev.txt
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

- La autenticación, los roles y el aislamiento de historiales se comprueban con varias cuentas en `backend/tests/test_auth_roles.py` (8 pruebas): la contraseña no se guarda en claro, el registro ignora un rol enviado, el cierre de sesión invalida el token, un usuario no puede leer, renombrar, duplicar ni borrar conversaciones de otro, un usuario normal recibe `403` en las rutas de administración, un administrador puede desactivar y reactivar cuentas, no puede quitarse su rol y no ve conversaciones ajenas.
- El registro de consultas fallidas ([sección 13](#13-registro-de-auditoría-de-consultas)) se valida en `backend/tests/test_chat_registro.py` y `backend/tests/test_registro.py`.
- El alcance de solo lectura de la documentación ([sección 17](#17-estado-del-proyecto-alcance-y-validación)) se valida en `backend/tests/test_documents_solo_lectura.py`.

### Pruebas de la interfaz web (Playwright)

Están en `frontend/tests/e2e/`. La web se compila y habla con un **backend simulado dentro del navegador** (`frontend/tests/e2e/support/fakeBackend.ts`), que responde como la API real: no hace falta Python, Groq ni Docker y los resultados son siempre los mismos. Cada prueba se ejecuta en escritorio (Chrome) y en móvil (Pixel 7).

```bash
cd frontend
npx playwright install chromium   # solo la primera vez
npm run test:e2e
```

Cubren: inicio de sesión, registro y sus validaciones, cierre y caducidad de la sesión, panel de administración solo para `admin`; consulta con selección de versión y perfil, referencias y detalle de la fuente, historial que se conserva al recargar, aclaraciones, respuestas sin evidencia y avisos de seguridad; errores 429, 500 y 503, sin conexión, reintento sin duplicar la pregunta y cancelación; navegación, catálogo de documentos con enlace al PDF, avisos cuando el backend no responde y ausencia de scroll horizontal en móvil.

El informe HTML queda en `frontend/playwright-report/` (`npx playwright show-report`).

**Prueba de humo contra la aplicación desplegada** (backend, RAG y Groq reales; crea una cuenta de prueba):

```powershell
docker compose up -d
cd frontend
$env:E2E_REAL_URL = 'http://localhost:5173'; npm run test:e2e:real
```

### Integración continua (GitHub Actions)

Está preparado un workflow (`.github/workflows/pruebas.yml`) que se ejecutaría en cada `push` a `main` y en cada pull request: pruebas unitarias y de integración del backend, y en el frontend tipos, lint, build y Playwright, con el informe de Playwright como artefacto. No usa la clave de Groq ni ningún otro secreto.

**Pendiente:** aún no está en el repositorio. GitHub solo acepta ficheros de `.github/workflows/` si el token de quien los sube tiene el permiso `workflow`. Debe subirlo alguien con ese permiso (o crearlo desde la web de GitHub).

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
requirements-dev.txt          Dependencias de desarrollo y pruebas
thermodrive_rag.db            BD vectorial (la genera backend/db/database_generator.py)
thermodrive_app.db            Usuarios y chats (se crea sola; no se versiona)
frontend/                     Interfaz React + Vite
  src/config.ts               Única lectura de variables VITE_*
  src/pages/, components/     Vistas (AdminPage.tsx: administración de cuentas)
  src/hooks/                  useChat, useConversations
  src/auth.tsx                Sesión
  src/services/api.ts         Único punto de llamada al backend
backend/                      API FastAPI
  config.py                   Única lectura de variables de entorno
  main.py                     Arranque, CORS y registro de rutas
  routers/                    Endpoints HTTP (auth.py, admin.py, chat.py...)
  scripts/                    crear_admin.py: asigna el rol de administrador
  services/                   Lógica
    auth.py                   Registro, login, sesiones (PBKDF2 + token con hash)
    rag_pipeline.py           Orquestador del RAG (armar_respuesta)
    safety.py                 Avisos de seguridad deterministas
    coherencia_version.py     Versión de la pregunta frente a la del selector
    ambiguedad.py             Preguntas técnicas ambiguas (R06)
    llm.py                    Reformular, traducir y llamar a Groq
    retrieval.py              Búsqueda de fragmentos
    suficiencia_evidencia.py  Cobertura documental (R07)
    prompts.py                Construcción del prompt final
    verificacion.py           Verificación de afirmaciones
    pasos.py, respuestas.py   Pasos visibles y formato único de respuesta
  db/                         Generador de la BD vectorial, modelos y repositorios
  logs/                       Registro de auditoría (no se versiona)
docs/                         API_CONTRACT.md
```
 
---
 
## 15. Resolución de problemas frecuentes
 
| Problema | Causa probable | Solución |
|---|---|---|
| `python` no se reconoce | Python no instalado o no está en el PATH | Instala Python 3.10+ y marca «Add to PATH». Prueba `python3` o `py` |
| `pip install` falla | Versión antigua de Python o falta de entorno virtual | Usa Python 3.10+, crea el entorno virtual (paso 1) y ejecuta `python -m pip install --upgrade pip` |
| `npm install` falla | Node demasiado antiguo o sin conexión | Actualiza a Node 18+/20 LTS; borra `frontend/node_modules` y reintenta |
| Las consultas devuelven un error interno y falta la BD vectorial | `thermodrive_rag.db` no existe (el backend arranca igualmente, pero no puede buscar) | `python backend/db/database_generator.py` y reinicia el backend |
| Error por falta de `GROQ_API_KEY` | `.env` sin clave, mal ubicado o backend sin reiniciar | Comprueba que `.env` está en la **raíz**, que la clave es correcta, y reinicia el backend |
| Error 401/403 de Groq | Clave inválida, revocada o mal copiada (espacios o comillas) | Genera otra clave en console.groq.com y reemplázala |
| Error 429 o respuestas que fallan a ratos | Límite de uso del plan gratuito de Groq. Cada pregunta puede hacer hasta cinco llamadas | Espera unos minutos y reintenta con el botón de reintento (no duplica la pregunta). Evita enviar preguntas seguidas |
| La respuesta dice que no pudo comprobar la documentación | Falló la comprobación de cobertura (R07) o Groq no estaba disponible | Es el comportamiento seguro previsto: no se inventa la respuesta. Reintenta más tarde |
| Una pregunta recibe una petición de aclaración en vez de respuesta | La versión del selector no coincide con la de la pregunta, se comparan varias versiones o la pregunta es ambigua | Elige la versión correcta en el selector, pregunta por una sola versión o concreta el componente |
| `Address already in use` / puerto ocupado | Otro proceso usa el 8000 o el 5173 | Cierra el proceso o cambia `API_PORT` (y `VITE_API_URL` y `CORS_ORIGINS` en consecuencia) |
| El frontend dice que no puede conectar | `VITE_API_URL` incorrecta o servicios sin reiniciar | Revisa `VITE_API_URL`, comprueba que el backend responde en `/api/versions` y reinicia `npm run dev` |
| Error de CORS en la consola del navegador | `CORS_ORIGINS` no incluye el origen del frontend | Añade el origen (p. ej. `http://localhost:5173`) y reinicia el backend |
| Te devuelve siempre al login | Sesión cerrada o abierta en otro navegador (401) | Inicia sesión de nuevo; solo hay una sesión activa por usuario |
| «Cuenta desactivada. Contacta con un administrador» al iniciar sesión (403) | Un administrador desactivó la cuenta | Pide a un administrador que la active desde **Administración** |
| No aparece el botón **Administración** | La cuenta no tiene rol `admin`, o la sesión se abrió antes de asignarlo | Asigna el rol con `python backend/scripts/crear_admin.py usuario`, cierra sesión y vuelve a entrar |
| `403` en `/api/admin/...` | La cuenta no es administradora | Usa una cuenta con rol `admin` |
| Pantalla en blanco tras iniciar sesión | Error de ejecución del frontend; Vite no recogió un cambio (frecuente en WSL con OneDrive) | Abre la consola del navegador (F12), reinicia `npm run dev` y recarga con Ctrl + Shift + R |
| «El servicio de IA no está disponible por un problema de configuración» | Falta `GROQ_API_KEY` o no es válida. No afecta al login, a los roles ni al historial | Revisa la clave en `.env` (sección 3) y reinicia el backend |
| La primera consulta tarda mucho | Descarga del modelo de embeddings | Es normal la primera vez; necesita internet. Las siguientes son más rápidas |
| La descarga del modelo falla | Sin internet, proxy o firewall | Comprueba la conexión y reintenta; en redes restringidas, permite el acceso a huggingface.co |
| Los cambios del `.env` no se aplican | Servicios no reiniciados | Reinicia backend y frontend |
| Respuestas distintas o sin resultados tras cambiar de modelo de embeddings | La BD se generó con otro modelo | Regenera la BD RAG con el mismo `EMBEDDING_MODEL` |
| `copy` o `cp` no funciona | Comando de otro sistema operativo | Windows: `copy`; Linux/macOS: `cp` |
| `python -m pytest` no encuentra pytest | Faltan dependencias de desarrollo | `python -m pip install -r requirements-dev.txt` |
 
Si el problema persiste, ejecuta el backend con `LOG_LEVEL=DEBUG` en el `.env` y revisa la salida de la terminal.
 
---
 
## 16. Seguridad
 
- Nunca subas `.env`, claves ni `thermodrive_app.db` a Git.
- No pongas secretos en variables con prefijo `VITE_`: llegan al navegador.
- No subas registros reales de `backend/logs/`.
- La clave de Groq va solo en `.env`, nunca en `.env.example`.

---

## 17. Estado del proyecto, alcance y validación

### Gestión documental (alcance decidido)

La gestión de documentos desde la web es **de solo lectura**:

| Acción | Desde la web | Cómo se hace |
|---|---|---|
| Listar los documentos indexados | Sí | `GET /api/documents` |
| Abrir un PDF | Sí | `GET /api/documents/{filename}/file` |
| Subir, sustituir o eliminar documentos | **No** (fuera de alcance) | Añadir o quitar los PDF en `MANUALS_DIR` y [regenerar la base RAG](#6-sistema-rag-generar-y-regenerar-la-base-documental) |

No existe ningún endpoint de escritura sobre documentos. La variable `VITE_ENABLE_DOCUMENT_UPLOAD` está reservada y debe quedar en `false`. Ampliar este alcance requiere aprobación previa e implementar los endpoints con validación de archivos, permisos y pruebas.

Validación: `backend/tests/test_documents_solo_lectura.py`.

### Registro de consultas fallidas (decidido)

Las consultas fallidas no se guardan en el historial, para permitir reintentos sin duplicados, y sí se registran en el registro de auditoría con su estado y código de error. Detalle en la [sección 13](#13-registro-de-auditoría-de-consultas).

Validación: `backend/tests/test_chat_registro.py` y `backend/tests/test_registro.py`.

### Autenticación, roles e historial personalizado (tarea 8)

**2 de diciembre de 2026.** Implementado y validado el sistema multiusuario.

| Requisito | Estado | Dónde |
|---|---|---|
| Registro, inicio y cierre de sesión con credenciales propias | Hecho | [Sección 7](#autenticación-y-sesiones) |
| Contraseñas seguras | Hecho: PBKDF2-SHA256 con sal; del token solo se guarda su hash | Sección 7 |
| Historial asociado a cada usuario; nadie accede al de otro | Hecho: el acceso a una conversación ajena responde `404` en todas las operaciones | Sección 7 y `test_auth_roles.py` |
| Roles administrador y usuario | Hecho: `role` y `active` en la tabla `users`, panel **Administración** y rutas `/api/admin/users` | [Sección 7](#roles-y-administración-de-cuentas) |
| Persistencia tras reiniciar o actualizar | Hecho en ejecución local: `thermodrive_app.db` no se borra y se migra sola | [Sección 9](#9-actualizar-la-aplicación-conservando-los-datos) |
| Compatibilidad con Docker | Hecho: `docker-compose.yml` guarda `thermodrive_app.db` en el volumen `app_data` (`APP_DB_NAME=/app/data/thermodrive_app.db`) | [Sección 8](#8-ejecución-con-docker) |
| Política de privacidad | Hecho: página pública `/privacidad`, enlazada desde el inicio de sesión y desde el historial | [`docs/POLITICA_PRIVACIDAD.md`](docs/POLITICA_PRIVACIDAD.md) |
| Pruebas con diferentes cuentas | Hecho: 8 pruebas automáticas y comprobación manual en el navegador con varias cuentas (administrador y usuarios), verificando que cada una ve solo su historial | `backend/tests/test_auth_roles.py` |

Decisiones de alcance:

- El administrador **solo gestiona cuentas** (listar, cambiar rol, activar y desactivar); no accede a conversaciones ajenas, para proteger la privacidad de los técnicos.
- Las cuentas se desactivan en lugar de borrarse, para no perder historiales por accidente.
- Se mantiene **una sesión activa por cuenta**. La cuenta es utilizable desde cualquier dispositivo, pero entrar en otro cierra la sesión anterior. Admitir sesiones simultáneas requeriría una tabla de sesiones con caducidad y queda como mejora.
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

### Pendiente

- Sesiones simultáneas en varios dispositivos (mejora de la tarea 8).
- Caducidad de las sesiones (limitación conocida, [sección 7](#autenticación-y-sesiones)).
