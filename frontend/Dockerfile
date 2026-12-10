FROM node:22-alpine

WORKDIR /app

# Habilitar pnpm
RUN corepack enable

# Copiar archivos de dependencias
COPY package.json pnpm-lock.yaml ./

# Configurar pnpm para permitir scripts de instalación (necesario para esbuild)
RUN pnpm config set dangerously-allow-all-builds true

# Instalar dependencias
RUN pnpm install --frozen-lockfile

# Copiar el resto del código
COPY . .

EXPOSE 5173

# Arrancar Vite
CMD ["pnpm", "run", "dev", "--host", "0.0.0.0"]