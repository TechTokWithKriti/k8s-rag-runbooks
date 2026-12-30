# k8s-rag-runbooks

A retrieval layer for incident-response runbooks that runs entirely on a local
Kubernetes cluster. Runbooks are chunked, embedded and stored in a vector
database, ready for natural-language search. No external APIs or API keys.

## Features

- **Persistent vector search.** Qdrant with a persistent volume, so indexed
  data survives pod restarts.
- **Run-to-completion ingestion.** A Kubernetes `Job` loads every Markdown file
  in a ConfigMap.
- **Cheap, correct re-runs.** Unchanged chunks are skipped, edited chunks are
  re-embedded, and removed sections are deleted from the index.
- **Works offline at run time.** The embedding model is built into the image.
- **Health checks and resource limits** on the workloads.

## Architecture

```mermaid
flowchart LR
    DOCS["ConfigMap: runbook-docs"] --> JOB["Job: ingest-runbooks"]
    JOB --> QD["Qdrant (ClusterIP)"]
    QD --> PVC[("PersistentVolumeClaim")]
```

## Run it

You need Docker, minikube and kubectl. Put your own Markdown runbooks in
`docs/runbooks/`; they are not included in this repository.

```bash
minikube start --memory=8192
kubectl config use-context minikube

kubectl apply -f manifests/00-namespace.yaml
kubectl apply -f manifests/01-datastore/
kubectl wait --for=condition=Ready pod -l app=qdrant -n project1 --timeout=120s

minikube image build -t runbooks-ingest:v1 -f app/ingestion/Dockerfile .
kubectl create configmap runbook-docs --from-file=docs/runbooks/ -n project1
kubectl apply -f manifests/02-ingestion-job/job.yaml
kubectl wait --for=condition=complete job/ingest-runbooks -n project1 --timeout=300s
```

## Test it

The scripts in `scripts/` check retrieval quality, idempotent re-runs, targeted
re-embedding and orphan cleanup. Their expected results refer to the original
runbook set, so adapt them to your own documents.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install qdrant-client==1.12.1 sentence-transformers==3.3.1
kubectl port-forward -n project1 svc/qdrant 6333:6333   # in another terminal
python scripts/test_cross_doc_retrieval.py
```
