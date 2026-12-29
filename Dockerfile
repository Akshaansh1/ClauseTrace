# The website and the API in one image, for hosts that run a single container (see render.yaml).
# Docker Compose does not use this file: it builds backend/ and frontend/ separately.

FROM node:26-alpine AS website
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend .
RUN npm run build

FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UPLOAD_DIR=/data/uploads
WORKDIR /srv
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall --yes pip
COPY backend/alembic.ini .
COPY backend/alembic alembic
COPY backend/app app
COPY --from=website /app/dist website

RUN useradd --uid 10001 --no-create-home app && mkdir -p /data/uploads && chown app /data/uploads
USER 10001

EXPOSE 8000
# Update the tables, then start. "exec" lets the server receive the host's stop signal.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn --factory app.site:from_image --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]
