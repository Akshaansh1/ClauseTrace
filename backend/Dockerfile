FROM python:3.14-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 UPLOAD_DIR=/data/uploads
WORKDIR /srv

# Installed before the code is copied, so a code change does not reinstall every package.
# pip is removed afterwards: the API does not need it, and it carries old code of its own.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall --yes pip

COPY alembic.ini .
COPY alembic alembic
COPY app app

# Run as a user without root rights. It can only write to the upload folder.
RUN useradd --uid 10001 --no-create-home app && mkdir -p /data/uploads && chown app /data/uploads
USER 10001

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
