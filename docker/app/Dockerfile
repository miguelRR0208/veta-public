# syntax=docker/dockerfile:1.7
# VETA · imagen de la aplicación (ADR-020, ADR-022)
# Fases:
#   spa         compila la SPA (Vite) con Node 26 y pnpm; solo deja dist/
#   tippecanoe  compila Tippecanoe (solo lo usa el trabajador)
#   pmtiles     baja el programa pmtiles fijado por versión y huella (mapa base, ADR-042)
#   base        Python 3.13 + GDAL/GEOS/PROJ del sistema (GeoDjango) + dependencias fijadas con uv
#   web         base + código + SPA compilada; gunicorn. No carga Chromium ni Tippecanoe
#   worker      web + Tippecanoe + pmtiles + Playwright con Chromium (exportaciones, PMTiles) + PostgreSQL 18
#               con PostGIS y age (respaldos y prueba de restauración, E6)
#   dev         worker + dependencias de desarrollo (pruebas y verificación local)

ARG PYTHON_IMAGE=python:3.13.18-slim-trixie@sha256:ae14d4ce8771606477a81446e7ef429edd6762305fc50c84507c1041fa8285d1
ARG TIPPECANOE_VERSION=2.79.0
ARG PMTILES_VERSION=1.31.2
ARG PMTILES_SHA256=3ed7dbf4ec2e6dfe5e25b6f70d1ffc932729f93c86db353bf514dd71010a312f
ARG UV_VERSION=0.13.6
ARG NODE_IMAGE=node:26.13.0-trixie-slim@sha256:e4db4c914bf8ad241bd24804fc25d272d89bad97e68cdc8a1414862790a02c39

# ----------------------------------------------------------------------- spa
FROM ${NODE_IMAGE} AS spa
RUN npm install -g pnpm@12.16.1 && npm cache clean --force
WORKDIR /frontend
COPY frontend/package.json frontend/pnpm-lock.yaml frontend/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY frontend/ ./
RUN pnpm build

# ---------------------------------------------------------------- tippecanoe
FROM ${PYTHON_IMAGE} AS tippecanoe
ARG TIPPECANOE_VERSION
RUN apt-get update \
 && apt-get install -y --no-install-recommends build-essential libsqlite3-dev zlib1g-dev curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN curl -fsSL "https://github.com/felt/tippecanoe/archive/refs/tags/${TIPPECANOE_VERSION}.tar.gz" -o tippecanoe.tar.gz \
 && tar -xzf tippecanoe.tar.gz --strip-components=1 \
 && make -j"$(nproc)" \
 && make install PREFIX=/opt/tippecanoe

# ------------------------------------------------------------------- pmtiles
FROM ${PYTHON_IMAGE} AS pmtiles
ARG PMTILES_VERSION
ARG PMTILES_SHA256
RUN apt-get update  && apt-get install -y --no-install-recommends curl ca-certificates  && rm -rf /var/lib/apt/lists/*
WORKDIR /src
RUN curl -fsSL "https://github.com/protomaps/go-pmtiles/releases/download/v${PMTILES_VERSION}/go-pmtiles_${PMTILES_VERSION}_Linux_x86_64.tar.gz" -o pmtiles.tar.gz  && echo "${PMTILES_SHA256}  pmtiles.tar.gz" | sha256sum -c -  && tar -xzf pmtiles.tar.gz pmtiles  && install -m 0755 pmtiles /usr/local/bin/pmtiles

# ---------------------------------------------------------------------- base
FROM ${PYTHON_IMAGE} AS base
ARG UV_VERSION
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/opt/venv/bin:${PATH}"
# GeoDjango necesita las bibliotecas de GDAL, GEOS y PROJ del sistema; procps para el chequeo de salud;
# tesseract-ocr con el español: OCR de estudios e imágenes de encuestas (E8).
RUN apt-get update \
 && apt-get install -y --no-install-recommends gdal-bin procps tesseract-ocr tesseract-ocr-spa \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir "uv==${UV_VERSION}" \
 && groupadd --gid 1000 veta && useradd --uid 1000 --gid veta --create-home veta \
 && mkdir -p /datos/bronce /datos/tiles /datos/exportaciones /datos/respaldos \
 && chown -R veta:veta /datos
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# ----------------------------------------------------------------------- web
FROM base AS web
COPY --chown=veta:veta backend/ ./
COPY --from=spa --chown=veta:veta /frontend/dist/ ./spa/
RUN DJANGO_SETTINGS_MODULE=config.settings.base DJANGO_SECRET_KEY=solo-para-construir \
    python manage.py collectstatic --noinput
USER veta
EXPOSE 8000

# -------------------------------------------------------------------- worker
FROM web AS worker
USER root
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright
COPY --from=tippecanoe /opt/tippecanoe/bin/ /usr/local/bin/
COPY --from=pmtiles /usr/local/bin/pmtiles /usr/local/bin/pmtiles
# E10 (ADR-034): yt-dlp necesita un motor de JavaScript para YouTube; se usa el node de la etapa spa (imagen
# fijada por huella), sin bajar binarios nuevos. Los metadatos de la bandeja se traen en el worker.
COPY --from=spa /usr/local/bin/node /usr/local/bin/node
RUN playwright install --with-deps chromium \
 && apt-get install -y --no-install-recommends libatomic1 \
 && rm -rf /var/lib/apt/lists/* \
 && chown -R veta:veta /opt/playwright
# E6 (ADR-032): respaldos. age cifra; pg_dump y pg_restore de la misma versión mayor que la base (18), y el
# servidor con PostGIS para la prueba de restauración en un clúster temporal (sin socket de Docker). El
# repositorio de PostgreSQL se verifica por la huella de su llave; no se crea ningún clúster al instalar.
ARG PGDG_HUELLA=B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8
RUN apt-get update \
 && apt-get install -y --no-install-recommends age curl ca-certificates gnupg \
 && install -d /usr/share/postgresql-common/pgdg /etc/postgresql-common \
 && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
 && gpg --show-keys --with-colons /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc | grep -q "^fpr:::::::::${PGDG_HUELLA}:" \
 && echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt trixie-pgdg main" > /etc/apt/sources.list.d/pgdg.list \
 && echo "create_main_cluster = false" > /etc/postgresql-common/createcluster.conf \
 && apt-get update \
 && apt-get install -y --no-install-recommends postgresql-18 postgresql-18-postgis-3 \
 && apt-get purge -y gnupg && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/*
USER veta

# -------------------------------------------------------------- transcriptor
# E10 (IC-10, ADR-034): segundo clúster de Django-Q2 (Q_CLUSTER_NAME=transcriptor) con yt-dlp y faster-whisper
# (grupo `transcripcion` de pyproject). Sin ffmpeg: faster-whisper decodifica con PyAV. El modelo vive en el
# volumen /datos/modelos y lo baja una sola vez `manage.py descargar_modelo_whisper`.
FROM web AS transcriptor
USER root
COPY --from=spa /usr/local/bin/node /usr/local/bin/node
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
 && rm -rf /var/lib/apt/lists/* \
 && uv sync --frozen --no-dev --group transcripcion --no-install-project \
 && mkdir -p /datos/modelos && chown veta:veta /datos/modelos
USER veta

# ----------------------------------------------------------------------- dev
FROM worker AS dev
USER root
RUN uv sync --frozen --no-install-project
USER veta
