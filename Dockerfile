FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATA_DIR=/app/data

WORKDIR /app

RUN adduser --system --group --no-create-home app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# collected here so the admin keeps its stylesheets with DEBUG off
RUN SECRET_KEY=build python manage.py collectstatic --noinput \
    && mkdir -p /app/data/media \
    && chown -R app:app /app

USER app

EXPOSE 8000

# a verify step waits for the reference APIs and can run for minutes, so the
# worker timeout has to be far above the gunicorn default of 30 seconds
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn assistant.wsgi:application \
     --bind 0.0.0.0:8000 \
     --workers ${WEB_WORKERS:-2} \
     --threads ${WEB_THREADS:-4} \
     --timeout 1800 \
     --graceful-timeout 30 \
     --access-logfile - \
     --error-logfile -"]
