FROM node:20-bookworm-slim AS dependencies

WORKDIR /app
RUN apt-get update \
	&& apt-get upgrade -y \
	&& rm -rf /var/lib/apt/lists/*
COPY package.json package-lock.json ./
RUN npm ci

FROM node:20-bookworm-slim AS builder

WORKDIR /app
RUN apt-get update \
	&& apt-get upgrade -y \
	&& rm -rf /var/lib/apt/lists/*
COPY --from=dependencies /app/node_modules ./node_modules
COPY . .
ARG NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_BASE_URL=${NEXT_PUBLIC_API_BASE_URL}
RUN npm run build

FROM node:20-bookworm-slim AS runner

WORKDIR /app
ENV NODE_ENV=production
RUN apt-get update \
	&& apt-get upgrade -y \
	&& rm -rf /var/lib/apt/lists/*
RUN npm install --global npm@latest

COPY --from=builder /app/package.json ./package.json
COPY package-lock.json ./package-lock.json
RUN npm ci --omit=dev
RUN npm cache clean --force
COPY --from=builder /app/.next ./.next

USER node
EXPOSE 3000

CMD ["npm", "run", "start"]