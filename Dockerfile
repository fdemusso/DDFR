FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Runtime libraries needed by OpenCV / ONNX Runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

COPY requirements/base.txt requirements/docker.txt requirements/
RUN pip install -r requirements/docker.txt

COPY app/ ./app/

# Model cache (buffalo_l, ~300 MB) lives in a volume; logs go to stdout + /srv/logs
RUN useradd --create-home ddfr && mkdir -p /srv/logs /home/ddfr/.insightface && chown -R ddfr /srv /home/ddfr
USER ddfr

EXPOSE 8000

# Flat imports (`from config import ...`), so app/ is the import root
CMD ["uvicorn", "main:app", "--app-dir", "app", "--host", "0.0.0.0", "--port", "8000"]
