# Keep the compiler, package managers and unused Python extensions out of the runtime.
ARG PYTHON_IMAGE=python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

FROM ${PYTHON_IMAGE} AS builder
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    build-essential cmake libgomp1 zlib1g libffi8 libbz2-1.0 liblzma5 libssl3t64 libzstd1 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY services/scorer/requirements.txt services/scorer/prepare_runtime.py ./
ENV CMAKE_ARGS="-DGGML_NATIVE=OFF -DGGML_METAL=OFF -DGGML_CUDA=OFF" FORCE_CMAKE=1 CMAKE_BUILD_PARALLEL_LEVEL=4
RUN python -m venv /opt/venv && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt \
    && /opt/venv/bin/pip check \
    && /opt/venv/bin/python prepare_runtime.py \
    && /opt/venv/bin/pip uninstall -y pip setuptools wheel

RUN set -eu; \
    mkdir -p /runtime/usr/local/bin /runtime/usr/local/lib /runtime/var/lib/dpkg/status.d; \
    cp -a /usr/local/bin/python /usr/local/bin/python3 /usr/local/bin/python3.12 /runtime/usr/local/bin/; \
    cp -a /usr/local/lib/libpython3.12.so.1.0 /usr/local/lib/python3.12 /runtime/usr/local/lib/; \
    rm -rf /runtime/usr/local/lib/python3.12/site-packages /runtime/usr/local/lib/python3.12/ensurepip \
           /runtime/usr/local/lib/python3.12/sqlite3; \
    rm -f /runtime/usr/local/lib/python3.12/lib-dynload/_sqlite3*.so \
          /runtime/usr/local/lib/python3.12/lib-dynload/_curses*.so \
          /runtime/usr/local/lib/python3.12/lib-dynload/readline*.so \
          /runtime/usr/local/lib/python3.12/lib-dynload/_uuid*.so \
          /runtime/usr/local/lib/python3.12/lib-dynload/_gdbm*.so \
          /runtime/usr/local/lib/python3.12/lib-dynload/_dbm*.so \
          /runtime/usr/local/lib/python3.12/lib-dynload/_tkinter*.so; \
    for package in libgomp1 zlib1g libffi8 libbz2-1.0 liblzma5 libssl3t64 libzstd1; do \
        dpkg-query -L "$package" | sed -n '\|^/usr/lib/[^/]*/[^/]*\.so\(\.[0-9.]*\)\?$|p' | \
            while IFS= read -r library; do cp -a --parents "$library" /runtime; done; \
        dpkg-query -s "$package" > "/runtime/var/lib/dpkg/status.d/$package"; \
        install -D -m 0644 "/usr/share/doc/$package/copyright" "/runtime/usr/share/licenses/$package"; \
    done

FROM gcr.io/distroless/cc-debian13:nonroot@sha256:46bae1955087b0be4992274c775bbc94896c664fad4a45c0ab0cbbb6d4cf47ea
COPY --from=builder /runtime /
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY shared/schemas/schemas /app/shared/schemas/schemas
COPY jobs/finetune/src/core.py /app/jobs/finetune/src/core.py
COPY jobs/finetune/src/hosted.py /app/jobs/finetune/src/hosted.py
COPY services/scorer/app.py /app/services/scorer/app.py
ENV PATH=/opt/venv/bin:$PATH MODEL_PATH=/models/m10-rubric.gguf MODEL_BACKEND=gguf PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
ENTRYPOINT []
EXPOSE 8000
CMD ["/opt/venv/bin/python", "-m", "uvicorn", "app:app", "--app-dir", "/app/services/scorer", "--host", "0.0.0.0", "--port", "8000"]
