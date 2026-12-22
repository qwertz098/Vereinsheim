# One image for Vereinsheim: API and the built web app. Multi-stage (Konventionen, section 3): Node, uv and build
# tools stay in the build stages, the runtime image holds only the virtual environment, the code and the web files.

# The web app is the same for every platform: built once on the build machine's own platform (no emulation when
# the arm64 image is built on amd64).
FROM --platform=$BUILDPLATFORM node:lts-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3-slim AS build
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /src
COPY backend/pyproject.toml backend/uv.lock ./
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN uv sync --frozen --no-dev --no-cache
COPY scripts/check_licenses.py /src/check_licenses.py
# Licences of everything the server runs with (a failure stops the build).
RUN /opt/venv/bin/python /src/check_licenses.py

# The documentation site as the app's help (/help): the server's packages (API reference, templates) plus the docs
# tools, in this stage only; the runtime image gets the built HTML.
FROM build AS docs
RUN uv sync --frozen --no-dev --group docs --no-cache \
 && /opt/venv/bin/python /src/check_licenses.py --docs
WORKDIR /repo
COPY .env.example mkdocs.yml ./
COPY backend/app backend/app
COPY docs docs
COPY scripts/build_docs.py scripts/docs_hooks.py scripts/
COPY frontend/public/favicon.svg frontend/public/favicon.svg
RUN /opt/venv/bin/python scripts/build_docs.py --in-app /help

FROM python:3-slim AS runtime
# ssh (OpenSSH, BSD licence): only for pushing backups to a Git repository over SSH (backupgit.py)
RUN apt-get update \
 && apt-get install -y --no-install-recommends openssh-client \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --system --uid 10001 --home /data vereinsheim \
 && mkdir -p /data && chown vereinsheim /data \
 # shared with the VPN's container (compose.vpn.yaml): written by this user, read there by the folder's group (0)
 && mkdir -p /vpn/config /vpn/state && chown vereinsheim:0 /vpn/config && chmod 2750 /vpn/config
COPY --from=build /opt/venv /opt/venv
COPY LICENSE /usr/share/doc/vereinsheim/
COPY backend/app /app/app
COPY --from=web /web/dist /app/web
COPY --from=docs /help /app/web/help
ENV PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 VH_DATA_DIR=/data VH_WEB_DIR=/app/web
WORKDIR /app
USER vereinsheim
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"]
# Forwarded headers (the client's address) are trusted only from FORWARDED_ALLOW_IPS: Caddy's fixed address.
# No access log: personal links carry their token in the address, which must not end up in `docker logs`.
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--no-access-log"]
