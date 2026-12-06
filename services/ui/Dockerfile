FROM node:22.22.3-alpine3.23@sha256:968df39aedcea65eeb078fb336ed7191baf48f972b4479711397108be0966920 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY index.html tsconfig.json vite.config.ts ./
COPY src ./src
COPY public ./public
RUN npm run build

FROM alpine:3.24.2@sha256:294b683cb724975bec92580e1e685676bd4b50bda910ddb8c51d4cabeaec77e6
RUN apk upgrade --no-cache \
    && apk add --no-cache 'nginx>=1.30.8-r1' gettext-envsubst \
    && addgroup -S -g 10001 web \
    && adduser -S -D -H -u 10001 -G web web \
    && mkdir -p /usr/share/nginx/html
COPY --from=build --chown=0:0 /app/dist /usr/share/nginx/html
COPY --chown=0:0 --chmod=0444 nginx.conf.template /etc/nginx/app.conf.template
COPY --chown=0:0 --chmod=0444 nginx-main.conf /etc/nginx/platform.conf
COPY --chown=0:0 --chmod=0444 docker-entrypoint.sh /entrypoint.sh
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/bin/sh", "/entrypoint.sh"]
CMD ["nginx", "-c", "/etc/nginx/platform.conf", "-g", "daemon off;"]
