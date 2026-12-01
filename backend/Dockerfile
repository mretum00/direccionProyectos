FROM python:3.12-slim

WORKDIR /app

# Primero solo requirements.txt para aprovechar la caché de Docker
COPY requirements.txt .

# PyTorch solo CPU (la versión normal trae CUDA y pesa varios GB)
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt

# Código del backend (incluye los PDF de los manuales) y la base RAG
COPY backend/ ./backend/
COPY thermodrive_rag.db .

WORKDIR /app/backend

# Dentro del contenedor hay que escuchar en todas las interfaces
ENV API_HOST=0.0.0.0
ENV API_PORT=8000

EXPOSE 8000

CMD ["python", "main.py"]