FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    TZ=Asia/Jakarta

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

VOLUME ["/app/data"]

EXPOSE 8000

# Render/Railway memberi variabel PORT; lokal tetap 8000.
CMD ["sh", "-c", "python app.py --host 0.0.0.0 --port ${PORT:-8000} --no-browser"]
