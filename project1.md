# Exercise 1: RAG Service on Kubernetes
## Scenario

A customer wants to ask natural-language questions over a small internal document set (e.g., policy docs, product specs, runbooks — 10-20 runbooks). Build a retrieval-augmented service that answers questions grounded in those documents, running entirely on your local cluster.

## Setup

- minikube or k3s running.
- An LLM API you can call (your real Claude Code coding-tool endpoint is separate from this — you need a *callable* LLM/embeddings API for the app itself, e.g. an OpenAI-compatible endpoint, a local embedding model, or Anthropic's API if you have a key. Decide this before you start; don't burn practice time on it mid-exercise.)
- A set of 10-20 short text/markdown documents to ingest.

## The Five Sub-Exercises

**1. Stand up a vector-capable datastore in-cluster.**
Deploy something that can store and search embeddings (Qdrant, Chroma, or pgvector-on-Postgres all work) via a Deployment, Service, and PersistentVolumeClaim. Confirm it survives a pod restart with data intact.

**2. Build an ingestion job.**
Write a job (Kubernetes Job, not a long-running pod) that chunks the documents, generates embeddings, and loads them into the datastore. Run it to completion against your document set.

**3. Build a query API.**
A small service (FastAPI/Flask/Express/whatever) that: takes a question, embeds it, retrieves top-k relevant chunks, and calls the LLM to generate a grounded answer citing which document(s) it used. Deploy as a Deployment + Service, expose via `kubectl port-forward` or a NodePort, and confirm you can `curl` it and get a sensible grounded answer.

**4. Harden it.**
Add: liveness/readiness probes, resource requests/limits, a Secret for the API key (not hardcoded), a ConfigMap for tunable settings (top-k, model name). No plaintext secrets in manifests or git.

**5. Extended Feature.**
Add a feature, such as multi-turn conversation memory or a `/health` endpoint that also checks datastore connectivity.

## What "done" looks like

A running, curl-able endpoint that answers a real question grounded in your document set, backed by a datastore that persists across restarts, with no secrets in plaintext
