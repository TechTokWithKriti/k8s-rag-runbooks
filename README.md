# k8s-rag-runbooks

Ask questions about your incident-response runbooks and get answers that cite
their sources, from a service that runs entirely on a local Kubernetes cluster.
No external APIs or API keys.

## Features

- **Grounded, cited answers.** A query API retrieves the most relevant runbook
  sections and asks a local Llama 3.2 3B to answer from them alone.
- **Says when it doesn't know.** Weak matches are rejected without calling the
  model.
- **Guarded API.** Question length limit, a cap on concurrent generations,
  prompt delimiting against injection, and no internal details in errors.
- **Locked-down serving.** The API and model server run as non-root with no
  added privileges or cluster token, stay internal to the cluster, and only the
  API may call the model (needs a network plugin that enforces NetworkPolicy).
- **Protected datastore.** Qdrant requires an API key held in a Kubernetes
  Secret, and only the query API and ingestion Job may reach it. All workloads
  run as non-root.
- **Least-privilege access.** The query API holds a read-only key, and no other
  pod can call it.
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
    USER["You (port-forward)"] --> API["query-api (ClusterIP)"]
    API --> QD
    API --> OL["Ollama (ClusterIP)"]
    QD --> PVC[("PersistentVolumeClaim")]
```

## Security fixes

- **Non-root containers:** a compromised process gets no root or added privileges.
- **No cluster token:** workloads cannot call the Kubernetes API.
- **Internal services only:** nothing is exposed outside the cluster.
- **Datastore API key:** reading or changing the index requires a key.
- **Network rules:** each service accepts traffic only from the pods that need it.
- **Read-only query key:** the query API cannot change or delete indexed runbooks.
- **Input limits:** long questions and too many concurrent requests are rejected.
- **Prompt escaping:** question and runbook text cannot break out of their tags.
- **Safe errors:** internal details are logged, not returned to callers.
- **Patched dependencies:** libraries with known advisories were upgraded.

## Run it

You need Docker, minikube and kubectl. Put your own Markdown runbooks in
`docs/runbooks/`; they are not included in this repository.

```bash
minikube start --memory=8192 --cni=calico
kubectl config use-context minikube

kubectl apply -f manifests/00-namespace.yaml
kubectl create secret generic qdrant-api-key -n project1 \
  --from-literal=api-key="$(openssl rand -hex 32)" \
  --from-literal=read-only-api-key="$(openssl rand -hex 32)"
kubectl apply -f manifests/01-datastore/
kubectl wait --for=condition=Ready pod -l app=qdrant -n project1 --timeout=120s

minikube image build -t runbooks-ingest:v1 -f app/ingestion/Dockerfile .
kubectl create configmap runbook-docs --from-file=docs/runbooks/ -n project1
kubectl apply -f manifests/02-ingestion-job/job.yaml
kubectl wait --for=condition=complete job/ingest-runbooks -n project1 --timeout=300s

kubectl apply -f manifests/03-query-api/ollama-pvc.yaml \
  -f manifests/03-query-api/ollama-deployment.yaml \
  -f manifests/03-query-api/ollama-service.yaml \
  -f manifests/03-query-api/networkpolicy.yaml
kubectl wait --for=condition=Ready pod -l app=ollama -n project1 --timeout=180s
kubectl exec deploy/ollama -n project1 -- ollama pull llama3.2:3b   # ~2 GB, once

minikube image build -t query-api:v1 -f app/query-api/Dockerfile .
kubectl apply -f manifests/03-query-api/api-deployment.yaml \
  -f manifests/03-query-api/api-service.yaml \
  -f manifests/03-query-api/networkpolicy-query-api.yaml
kubectl wait --for=condition=Ready pod -l app=query-api -n project1 --timeout=180s
```

If you created `qdrant-api-key` before it had a `read-only-api-key` entry, add
one and re-apply the manifests:

```bash
kubectl patch secret qdrant-api-key -n project1 \
  -p "{\"stringData\":{\"read-only-api-key\":\"$(openssl rand -hex 32)\"}}"
kubectl rollout restart deployment/qdrant deployment/query-api -n project1
```

## Ask a question

```bash
kubectl port-forward -n project1 svc/query-api 8000:8000   # in another terminal
curl -s http://127.0.0.1:8000/query -H 'content-type: application/json' \
  -d '{"question": "Why would a Lambda function be throttled?"}'
```

The API has no authentication, so keep it internal to the cluster.

## Test it

The scripts in `scripts/` check retrieval quality, idempotent re-runs, targeted
re-embedding and orphan cleanup. Their expected results refer to the original
runbook set, so adapt them to your own documents.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install qdrant-client==1.12.1 sentence-transformers==5.6.0
export QDRANT_API_KEY="$(kubectl get secret qdrant-api-key -n project1 \
  -o jsonpath='{.data.api-key}' | base64 -d)"
kubectl port-forward -n project1 svc/qdrant 6333:6333   # in another terminal
python scripts/test_cross_doc_retrieval.py
pip install requests==2.34.2
python scripts/test_query_api.py http://127.0.0.1:8000
```
