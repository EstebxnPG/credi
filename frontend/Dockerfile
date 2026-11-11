FROM node:20-alpine

WORKDIR /app

# URL del API que Next.js incrusta en el bundle al compilar
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL

# Copia dependencias primero (mejor uso de caché de Docker)
COPY package.json package-lock.json* ./
RUN npm ci

# Copia el resto del código
COPY . .

RUN npm run build

EXPOSE 3000

CMD ["npm", "run", "start:prod"]
