FROM node:22-alpine AS build

WORKDIR /app

COPY package.json pnpm-lock.yaml /app/
RUN corepack enable && pnpm install --frozen-lockfile

COPY index.html /app/
COPY tsconfig.json vite.config.ts /app/
COPY src /app/src

ARG VITE_CART_TITAN_API_URL=https://orders.buybetter.ng/api
ENV VITE_CART_TITAN_API_URL=${VITE_CART_TITAN_API_URL}

RUN pnpm build

FROM nginx:1.27-alpine

COPY deploy/hetzner/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80
