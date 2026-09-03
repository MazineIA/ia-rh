FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

RUN useradd --create-home --uid 10001 agent
WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:0.12.7 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-editable

COPY agent.py ./
COPY voice_agent ./voice_agent

USER agent
CMD ["/app/.venv/bin/python", "agent.py", "start"]
