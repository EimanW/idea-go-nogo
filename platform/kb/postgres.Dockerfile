# Preserve the base PostgreSQL major, point version, distribution and data directory of Phase 1.
FROM postgres:16.13-alpine@sha256:4e6e670bb069649261c9c18031f0aded7bb249a5b6664ddec29c013a89310d50 AS builder
RUN apk add --no-cache build-base curl \
    && curl -fsSL https://codeload.github.com/pgvector/pgvector/tar.gz/refs/tags/v0.8.2 -o /tmp/vector.tar.gz \
    && echo '69f4019389af05dc1c9548deb8628e62878e6e207c03907f2b8af2016472cdaa  /tmp/vector.tar.gz' | sha256sum -c - \
    && mkdir /tmp/vector \
    && tar -xzf /tmp/vector.tar.gz --strip-components=1 -C /tmp/vector \
    && make -j2 -C /tmp/vector with_llvm=no OPTFLAGS="" \
    && make -C /tmp/vector with_llvm=no DESTDIR=/install install

FROM postgres:16.13-alpine@sha256:4e6e670bb069649261c9c18031f0aded7bb249a5b6664ddec29c013a89310d50
RUN apk upgrade --no-cache \
    && apk add --no-cache su-exec \
    && sed -i 's/exec gosu postgres/exec su-exec postgres/' /usr/local/bin/docker-entrypoint.sh \
    && rm /usr/local/bin/gosu
COPY --from=builder /install/usr/local/lib/postgresql/vector.so /usr/local/lib/postgresql/
COPY --from=builder /install/usr/local/share/postgresql/extension/vector* /usr/local/share/postgresql/extension/
# The upstream entrypoint drops to postgres before starting the server.
