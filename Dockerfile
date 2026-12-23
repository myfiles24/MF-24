FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ghostscript tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
# A build proxy can supply a trusted CA bundle without baking it into the image.
RUN --mount=type=secret,id=pip_ca \
    if [ -f /run/secrets/pip_ca ]; then export PIP_CERT=/run/secrets/pip_ca; fi; \
    pip install --no-cache-dir -r requirements.txt && pip check
COPY app.py limits.py word.py catalog.py ./
COPY templates/ templates/
COPY static/ static/
RUN chmod -R a+rX /app
ENV OMP_THREAD_LIMIT=1 OPENBLAS_NUM_THREADS=1 PORT=8080 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOME=/tmp
USER 65534:65534
EXPOSE 8080
CMD ["sh", "-c", "exec gunicorn --bind 0.0.0.0:$PORT --worker-class sync --timeout 120 --max-requests 200 --max-requests-jitter 20 app:app"]
