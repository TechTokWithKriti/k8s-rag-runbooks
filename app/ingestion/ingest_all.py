"""Phase 2 ingestion Job: chunk, embed, and upsert every runbook under the
mounted docs volume into the 'runbooks' Qdrant collection. Run-to-completion,
not a long-running pod.

Per doc:
  1. Chunk it (cheap, no ML) and compute each chunk's deterministic point ID
     (chunking.point_id_for) and content hash (chunking.content_hash_for).
  2. Look up any existing points for those IDs. A chunk whose stored
     content_hash still matches is skipped entirely -- no re-embedding.
     Only new or changed chunks get embedded and upserted.
  3. Reconcile: any existing point tagged with this source_doc whose ID is
     no longer in the current chunk set (e.g. a section was deleted) is
     removed, so shrinking a doc doesn't leave orphaned vectors behind.

This makes the whole Job safe and cheap to re-run on an unchanged corpus,
and correct (not just faster) when a doc is edited or shortened.
"""

import os
import sys
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
    PointIdsList,
)
from sentence_transformers import SentenceTransformer

from chunking import chunk_markdown, point_id_for, content_hash_for

DOCS_DIR = Path(os.environ.get("DOCS_DIR", "/app/docs"))
QDRANT_HOST = os.environ.get("QDRANT_HOST", "qdrant")
QDRANT_PORT = int(os.environ.get("QDRANT_PORT", "6333"))
COLLECTION = os.environ.get("QDRANT_COLLECTION", "runbooks")
VECTOR_SIZE = 384


def process_doc(client, model, doc_path):
    text = doc_path.read_text()
    chunks = chunk_markdown(text, source_doc=doc_path.name)

    # id -> (chunk dict, freshly computed content hash)
    expected = {
        point_id_for(doc_path.name, c["chunk_index"]): (c, content_hash_for(c["text"]))
        for c in chunks
    }
    expected_ids = list(expected.keys())

    existing = client.retrieve(collection_name=COLLECTION, ids=expected_ids, with_payload=True)
    existing_hashes = {str(p.id): p.payload.get("content_hash") for p in existing}

    to_embed = [
        (pid, chunk, new_hash)
        for pid, (chunk, new_hash) in expected.items()
        if existing_hashes.get(pid) != new_hash
    ]
    skipped = len(chunks) - len(to_embed)

    if to_embed:
        texts = [chunk["text"] for _, chunk, _ in to_embed]
        embeddings = model.encode(texts, show_progress_bar=False)
        points = [
            PointStruct(
                id=pid,
                vector=embeddings[i].tolist(),
                payload={**chunk, "content_hash": new_hash},
            )
            for i, (pid, chunk, new_hash) in enumerate(to_embed)
        ]
        client.upsert(collection_name=COLLECTION, points=points)

    # Reconcile: drop any point for this doc that's no longer in the
    # current chunk set (covers deleted sections shrinking the doc).
    existing_for_doc, _ = client.scroll(
        collection_name=COLLECTION,
        scroll_filter=Filter(
            must=[FieldCondition(key="source_doc", match=MatchValue(value=doc_path.name))]
        ),
        with_payload=False,
        limit=1000,
    )
    existing_ids_for_doc = {str(p.id) for p in existing_for_doc}
    orphaned = existing_ids_for_doc - set(expected_ids)
    if orphaned:
        client.delete(
            collection_name=COLLECTION,
            points_selector=PointIdsList(points=list(orphaned)),
        )

    print(
        f"  {doc_path.name}: {len(chunks)} chunks total, "
        f"{skipped} unchanged (skipped), {len(to_embed)} (re)embedded, "
        f"{len(orphaned)} orphaned point(s) removed"
    )
    return len(chunks)


def main():
    doc_paths = sorted(DOCS_DIR.glob("*.md"))
    if not doc_paths:
        print(f"FAIL: no .md files found under {DOCS_DIR}")
        return 1

    print(f"Found {len(doc_paths)} docs under {DOCS_DIR}")

    model = SentenceTransformer("all-MiniLM-L6-v2")
    client = QdrantClient(
        host=QDRANT_HOST,
        port=QDRANT_PORT,
        api_key=os.environ.get("QDRANT_API_KEY"),
        https=False,
    )

    if not client.collection_exists(COLLECTION):
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )
        print(f"Created collection '{COLLECTION}'")
    else:
        print(f"Collection '{COLLECTION}' already exists")

    total_chunks = sum(process_doc(client, model, doc_path) for doc_path in doc_paths)

    info = client.get_collection(COLLECTION)
    print(f"\nTotal chunks expected across all docs: {total_chunks}")
    print(f"points_count in '{COLLECTION}': {info.points_count}")

    assert info.points_count == total_chunks, (
        f"Expected {total_chunks} points, found {info.points_count} "
        "-- collection may hold stale points from a previous doc set/ID scheme."
    )
    print("PASS: points_count matches total chunk count across all docs")
    return 0


if __name__ == "__main__":
    sys.exit(main())
