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

FROM base AS compiler
RUN apt-get update \
    && apt-get install -y --no-install-recommends texlive-latex-base texlive-latex-recommended texlive-latex-extra lmodern \
    && rm -rf /var/lib/apt/lists/*
COPY server/worker.py /app/worker.py
USER 10001:10001
CMD ["python", "/app/worker.py"]
