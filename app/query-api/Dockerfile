FROM python:3.11-slim

WORKDIR /app

# CPU-only torch build first -- the default PyPI wheel pulls in ~5GB of
# CUDA/GPU dependencies (nvidia-cublas, nvidia-cudnn, triton, ...) that are
# dead weight on minikube's CPU-only nodes.
RUN pip install --no-cache-dir torch==2.16.0 --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir \
    fastapi==0.170.8 \
    uvicorn==0.58.0 \
    qdrant-client==1.12.1 \
    sentence-transformers==5.6.0 \
    requests==2.34.2

# Run as an unprivileged user with a numeric UID, so Kubernetes can verify
# runAsNonRoot.
RUN useradd --uid 10001 --create-home app
ENV HF_HOME=/app/hf-cache

# Bake the embedding model into the image at build time so pods need zero
# internet access and start deterministically fast (same as the ingestion image).
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"
ENV HF_HUB_OFFLINE=1

COPY app/query-api/main.py /app/main.py

USER 10001

ENTRYPOINT ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
