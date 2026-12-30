"""Phase 1 test-only script: embed and store ONE runbook doc into Qdrant.
Run locally against a port-forwarded Qdrant (localhost:6333).
Not the ingestion Job (that's Phase 2) -- this only validates the datastore.
"""

import os
import sys
from pathlib import Path

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
from sentence_transformers import SentenceTransformer

from chunking import chunk_markdown

DOC_PATH = Path(__file__).parent.parent / "docs" / "runbooks" / "RB-001-alb-elevated-5xx-errors.md"
COLLECTION = "runbooks"
VECTOR_SIZE = 384

def main():
    text = DOC_PATH.read_text()
    chunks = chunk_markdown(text, source_doc=DOC_PATH.name)

    print(f"Chunked {DOC_PATH.name} into {len(chunks)} chunks:")
    for c in chunks:
        print(f"  [{c['chunk_index']}] {c['section_title']} ({len(c['text'])} chars)")

    model = SentenceTransformer("all-MiniLM-L6-v2")
    client = QdrantClient(
        host="localhost", port=6333, api_key=os.environ.get("QDRANT_API_KEY"), https=False
    )

    if not client.collection_exists(COLLECTION):
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )
        print(f"Created collection '{COLLECTION}'")
    else:
        print(f"Collection '{COLLECTION}' already exists")

    texts = [c["text"] for c in chunks]
    embeddings = model.encode(texts, show_progress_bar=False)

    points = [
        PointStruct(
            id=i,
            vector=embeddings[i].tolist(),
            payload=chunks[i],
        )
        for i in range(len(chunks))
    ]
    client.upsert(collection_name=COLLECTION, points=points)

    info = client.get_collection(COLLECTION)
    print(f"\npoints_count in '{COLLECTION}': {info.points_count}")
    assert info.points_count == len(chunks), (
        f"Expected {len(chunks)} points, found {info.points_count}"
    )
    print("PASS: points_count matches expected chunk count")


if __name__ == "__main__":
    sys.exit(main())
