#!/bin/sh
set -eu

API_BASE_URL=${API_BASE_URL-/api}
GATEWAY_UPSTREAM=${GATEWAY_UPSTREAM:-http://gateway:8000}
DNS_RESOLVER=$(awk '/^nameserver / { print $2; exit }' /etc/resolv.conf)

# Runtime values are inserted into JavaScript and nginx configuration.
for value in "$API_BASE_URL" "$GATEWAY_UPSTREAM"; do
    case "$value" in
        *[!a-zA-Z0-9:/._-]*) echo "Invalid runtime URL" >&2; exit 1 ;;
    esac
done
case "$GATEWAY_UPSTREAM" in
    http://?*|https://?*) ;;
    *) echo "GATEWAY_UPSTREAM requires an HTTP(S) origin" >&2; exit 1 ;;
esac
case "$DNS_RESOLVER" in
    *:*) DNS_RESOLVER="[$DNS_RESOLVER]" ;;
    '') echo "No DNS resolver configured" >&2; exit 1 ;;
esac

printf 'window.__CONFIG__ = { API_BASE_URL: "%s" };\n' "$API_BASE_URL" \
    > /usr/share/nginx/html/config.js
export GATEWAY_UPSTREAM DNS_RESOLVER
envsubst '${GATEWAY_UPSTREAM} ${DNS_RESOLVER}' < /etc/nginx/app.conf.template \
    > /etc/nginx/conf.d/default.conf

exec "$@"
