ARG TARGETARCH
ARG TECTONIC_VERSION=0.17.0

FROM node:24-bookworm-slim AS ui
WORKDIR /build
COPY client/package.json client/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY client/index.html client/vite.config.js ./
COPY client/public ./public
COPY client/src ./src
RUN npm run build

FROM python:3.13-slim-trixie AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
RUN groupadd -g 10001 hometex && useradd -u 10001 -g 10001 -M -s /usr/sbin/nologin hometex \
    && install -d -m 0700 -o hometex -g hometex /data /spool
COPY server/common.py /app/common.py

FROM base AS web
COPY server/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir --root-user-action=ignore -r /app/requirements.txt
COPY --from=ui /build/dist /app/static
COPY server/manage.py /app/manage.py
COPY server/hometex /app/hometex
COPY server/editor /app/editor
USER 10001:10001
EXPOSE 8000
CMD ["sh", "-c", "python manage.py migrate --noinput && python manage.py bootstrap && exec gunicorn hometex.wsgi --bind 0.0.0.0:8000 --workers 1 --threads 16 --timeout 60 --worker-tmp-dir /tmp --access-logfile -"]

# Tectonic's static Linux release, checked against the SHA-256 digests GitHub publishes for it.
FROM base AS tectonic-amd64
ARG TECTONIC_VERSION
ADD --checksum=sha256:8533d07f9ccbd7a65824b9e0459041bca34af1eb33daba48f59215593753a3b7 \
    https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40${TECTONIC_VERSION}/tectonic-${TECTONIC_VERSION}-x86_64-unknown-linux-musl.tar.gz /tmp/tectonic.tar.gz

FROM base AS tectonic-arm64
ARG TECTONIC_VERSION
ADD --checksum=sha256:b10954a95404f3ab2328d2fa59a5ebab8e657f893fab096f98be8db7c0c979b8 \
    https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40${TECTONIC_VERSION}/tectonic-${TECTONIC_VERSION}-aarch64-unknown-linux-musl.tar.gz /tmp/tectonic.tar.gz

FROM tectonic-${TARGETARCH} AS compiler
# The compiler runs without a network, so the TeX files Tectonic needs are fetched now and
# cached read-only: what the warm-up documents use, plus whole font families from prefetch.txt.
# Documents can use only what is cached here.
ENV TECTONIC_CACHE_DIR=/opt/tectonic-cache
RUN tar -xzf /tmp/tectonic.tar.gz -C /usr/local/bin tectonic \
    && rm /tmp/tectonic.tar.gz \
    && install -d /etc/fonts \
    && printf '<?xml version="1.0"?>\n<fontconfig><cachedir prefix="xdg">fontconfig</cachedir></fontconfig>\n' > /etc/fonts/fonts.conf
COPY server/tectonic /tmp/warmup
RUN cd /tmp/warmup \
    && for doc in warmup.tex warmup-classic.tex warmup-beamer.tex; do tectonic --chatter minimal "$doc" || exit 1; done \
    && for class in article book letter amsart memoir; do \
         for size in 10pt 11pt 12pt; do \
           printf '\\documentclass[%s]{%s}\n\\begin{document}\nText.\n\\end{document}\n' "$size" "$class" > class.tex \
           && tectonic --chatter minimal class.tex || exit 1; \
         done; \
       done \
    && cut -d ' ' -f 1 "$TECTONIC_CACHE_DIR"/bundles/data/*.index | grep -E -f prefetch.txt > fonts.txt \
    && xargs -P 8 -I {} sh -c 'tectonic -X bundle cat "$1" > /dev/null' _ {} < fonts.txt \
    && cd / && rm -rf /tmp/warmup \
    && chmod -R a+rX,go-w "$TECTONIC_CACHE_DIR"
COPY server/worker.py /app/worker.py
USER 10001:10001
CMD ["python", "/app/worker.py"]
