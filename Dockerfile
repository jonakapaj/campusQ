# syntax=docker/dockerfile:1
# Production image. Build: docker build -t campusq .

# --- Build: dependencies, Tailwind CSS, translations, static files ----------
FROM ghcr.io/astral-sh/uv:0.9-python3.13-bookworm-slim AS build
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
RUN apt-get update \
 && apt-get install -y --no-install-recommends gettext curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project

COPY . .
# Settings need these to import; nothing connects to a database at build time.
ENV DJANGO_SECRET_KEY=build-only DATABASE_URL=postgres://build@localhost/build DJANGO_DEBUG=false
RUN ./scripts/tailwind.sh \
 && uv run --no-dev python manage.py compilemessages --ignore='.venv/*' \
 && uv run --no-dev python manage.py collectstatic --noinput

# --- Runtime -----------------------------------------------------------------
FROM python:3.13-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
RUN useradd --create-home --uid 1000 app && mkdir -p /data/media && chown app:app /data/media
WORKDIR /app
COPY --from=build --chown=app:app /app /app
RUN rm -rf /app/.bin /app/assets /app/tests
USER app
EXPOSE 8000
CMD ["gunicorn", "config.wsgi", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-", "--forwarded-allow-ips", "*"]
