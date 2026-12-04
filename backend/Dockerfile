FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    # Caché del modelo de embeddings dentro de la imagen
    HF_HOME=/opt/hf-cache

WORKDIR /app

# Primero solo requirements.txt para aprovechar la caché de Docker
COPY requirements.txt .

# PyTorch solo CPU (la versión normal trae CUDA y pesa varios GB)
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt

# Modelo de embeddings descargado al construir: el contenedor arranca sin depender de Hugging Face.
# Debe ser el MISMO modelo con el que se generó thermodrive_rag.db (el backend lo comprueba al arrancar).
ARG EMBEDDING_MODEL=intfloat/multilingual-e5-small
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${EMBEDDING_MODEL}')"

# Código del backend (incluye los PDF de los manuales) y la base RAG
COPY backend/ ./backend/
COPY thermodrive_rag.db .

# Usuario sin privilegios. /app/data (usuarios y chats) y backend/logs se montan como volúmenes:
# al crearlos aquí con este propietario, Docker copia los permisos al volumen nuevo.
RUN useradd --create-home --uid 1000 app \
    && mkdir -p /app/data /app/backend/logs \
    && chown -R app:app /app/data /app/backend/logs /opt/hf-cache
USER app

WORKDIR /app/backend

# Dentro del contenedor hay que escuchar en todas las interfaces
ENV API_HOST=0.0.0.0
ENV API_PORT=8000
ENV APP_DB_NAME=/app/data/thermodrive_app.db

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/versions', timeout=4)"

CMD ["python", "main.py"]
