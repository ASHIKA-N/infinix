FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home trayline
COPY app app
COPY alembic alembic
COPY alembic.ini .
USER trayline
ENV APP_ENV=production PYTHONDONTWRITEBYTECODE=1
CMD ["sh","-c","exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
