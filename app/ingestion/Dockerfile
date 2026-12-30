FROM python:3.11-slim

WORKDIR /app

# CPU-only torch build first -- the default PyPI wheel pulls in ~5GB of
# CUDA/GPU dependencies (nvidia-cublas, nvidia-cudnn, triton, ...) that are
# dead weight on minikube's CPU-only nodes.
RUN pip install --no-cache-dir torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir \
    qdrant-client==1.12.1 \
    sentence-transformers==5.6.0

# Run as an unprivileged user with a numeric UID, so Kubernetes can verify
# runAsNonRoot.
RUN useradd --uid 10001 --create-home app
ENV HF_HOME=/app/hf-cache

# Bake the embedding model into the image at build time so Job pods need zero
# internet access and start deterministically fast.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
ENV HF_HUB_OFFLINE=1

COPY scripts/chunking.py /app/chunking.py
COPY app/ingestion/ingest_all.py /app/ingest_all.py

USER 10001

ENTRYPOINT ["python", "/app/ingest_all.py"]
