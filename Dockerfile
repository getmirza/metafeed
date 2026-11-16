FROM oven/bun:1 AS web
WORKDIR /web
COPY web/package.json web/bun.lock ./
RUN bun install --frozen-lockfile
COPY web ./
# Served under getmirza.ir/feed/ so the Mirza sign-in cookie (host getmirza.ir) reaches the API.
ARG METAFEED_WEB_BASE=/feed/
RUN bun run build --base=$METAFEED_WEB_BASE

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir uv==0.7.10 \
    && useradd --create-home --uid 10001 metafeed

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY src ./src
COPY seeds ./seeds
COPY tests ./tests
COPY --from=web /web/dist ./web/dist
RUN uv sync --frozen

USER metafeed
CMD ["metafeed", "worker"]
