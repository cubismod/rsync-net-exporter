FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /bin/uv

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY README.md ./
COPY rsync_net_exporter/ ./rsync_net_exporter/
RUN uv sync --locked --no-dev \
    && useradd --create-home --uid 10001 exporter \
    && chown -R exporter:exporter /app

ENV PATH="/app/.venv/bin:$PATH"
USER exporter
EXPOSE 8000

CMD ["rsync-net-exporter"]
