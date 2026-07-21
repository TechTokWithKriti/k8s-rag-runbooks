FROM python:3.11-slim

WORKDIR /app

# CPU-only torch build first -- the default PyPI wheel pulls in ~5GB of
# CUDA/GPU dependencies (nvidia-cublas, nvidia-cudnn, triton, ...) that are
# dead weight on minikube's CPU-only nodes.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu

RUN pip install --no-cache-dir \
    qdrant-client==1.12.1 \
    sentence-transformers==3.3.1

# Bake the embedding model into the image at build time so Job pods need
# zero internet access and start deterministically fast (see phase2.md
# "Embeddings model delivery" decision).
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')"

COPY scripts/chunking.py /app/chunking.py
COPY app/ingestion/ingest_all.py /app/ingest_all.py

ENTRYPOINT ["python", "/app/ingest_all.py"]
