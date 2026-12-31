FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=80 \
    FLASK_DEBUG=false

WORKDIR /app

# Apply latest OS security updates (including OpenSSL)
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for better layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip "setuptools>=78.1.1" wheel && \
    pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY app.py imageencryptor.py truenas_api.py init.sh ./
COPY templates/ ./templates/

RUN mkdir -p /app/static/uploads

EXPOSE 80

CMD ["python", "-u", "app.py"]

