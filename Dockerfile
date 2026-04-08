FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN python -m venv /app/venv && \
    /app/venv/bin/pip install --no-cache-dir -r requirements.txt && \
    rm -rf /root/.cache/pip

COPY app/ /app/app/
COPY .env /app/.env

CMD ["/app/venv/bin/python", "-m", "app.main"]
