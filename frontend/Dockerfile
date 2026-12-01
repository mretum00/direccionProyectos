# ---------- Etapa 1: compilar la web con Node ----------
    FROM node:20-alpine AS build

    WORKDIR /app/frontend
    
    # Primero las dependencias (caché de Docker)
    COPY frontend/package.json frontend/package-lock.json ./
    RUN npm ci
    
    # Después el código
    COPY frontend/ ./
    
    # Vite mete la URL del backend en el código al compilar
    ARG VITE_API_URL=http://localhost:8000
    ENV VITE_API_URL=$VITE_API_URL
    
    RUN npm run build
    
    # ---------- Etapa 2: servir la web con NGINX ----------
    FROM nginx:alpine
    
    COPY frontend/nginx.conf /etc/nginx/conf.d/default.conf
    COPY --from=build /app/frontend/dist /usr/share/nginx/html
    
    EXPOSE 80