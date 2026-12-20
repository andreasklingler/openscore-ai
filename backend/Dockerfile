# Image for the backend API and the job worker; docker-compose.yml starts both from it.
# Build from backend/: docker build -t openscore-ai-backend backend

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /srv/backend

# Step 1: install the dependencies only, so this slow layer is rebuilt when pyproject.toml
# changes and not on every code change. Hatchling needs the package folder to exist, so an
# empty placeholder stands in for the code.
COPY pyproject.toml README.md ./
RUN mkdir app && touch app/__init__.py \
    && pip install . \
    && rm -rf app

# Step 2: install the application code itself, without touching the dependencies again.
# uvicorn and `python -m` import ./app from the working directory, but the `alembic` command
# doesn't put the working directory on the import path, so its env.py imports the installed
# copy (the same code).
COPY alembic.ini ./
COPY app ./app
RUN pip install --no-deps --force-reinstall .

# Step 3: run as an unprivileged user that owns the data folder. A new named volume mounted
# at /data takes over this ownership.
RUN useradd --system --uid 10001 --no-create-home openscore \
    && mkdir /data \
    && chown openscore /data
USER openscore

# Defaults for the container; docker-compose.yml sets them again so a copied .env can't
# point them elsewhere.
ENV OPENSCORE_DATA_DIRECTORY=/data/files \
    OPENSCORE_DATABASE_URL=sqlite:////data/openscore.db \
    OPENSCORE_LOG_FORMAT=json

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
