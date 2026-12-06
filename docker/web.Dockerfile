# syntax=docker/dockerfile:1
FROM node:22-bookworm-slim AS build
WORKDIR /app
ENV NODE_USE_ENV_PROXY=1
RUN --mount=type=secret,id=proxy_ca,required=true \
    export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca GIT_SSL_CAINFO=/run/secrets/proxy_ca && \
    corepack enable && corepack prepare pnpm@12.21.0 --activate
RUN --mount=type=secret,id=proxy_ca,required=true \
    apt-get update && apt-get install -y --no-install-recommends git ca-certificates && \
    rm -rf /var/lib/apt/lists/*
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY apps ./apps
COPY packages ./packages
RUN --mount=type=secret,id=proxy_ca,required=true \
    export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca GIT_SSL_CAINFO=/run/secrets/proxy_ca && \
    pnpm install --frozen-lockfile
COPY tsconfig.base.json ./
ARG VITE_API_BASE_URL=/sightline-api
ARG VITE_BASE=/vision/
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
ENV VITE_BASE=${VITE_BASE}
RUN pnpm --filter @mehtama1234/sightline-web run build

FROM nginx:1.27-alpine
COPY --from=build /app/apps/web/dist /usr/share/nginx/html
COPY docker/static-web.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
