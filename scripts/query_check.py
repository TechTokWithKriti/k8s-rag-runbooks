"""Phase 1 test-only script: run a similarity query against the 'runbooks'
collection and print the top results. Used for both the initial retrieval
test and the post-restart persistence re-check (same query, same expected
result = proof the data survived).
"""

import os
import sys

from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

COLLECTION = "runbooks"
QUESTION = "What AWS CLI command shows target group health status?"
EXPECTED_SECTION = "Diagnostic Steps"


def main():
    model = SentenceTransformer("all-MiniLM-L6-v2")
    client = QdrantClient(
        host="localhost", port=6333, api_key=os.environ.get("QDRANT_API_KEY"), https=False
    )

    info = client.get_collection(COLLECTION)
    print(f"points_count in '{COLLECTION}': {info.points_count}")

    query_vector = model.encode(QUESTION).tolist()
    results = client.query_points(
        collection_name=COLLECTION, query=query_vector, limit=3
    ).points

    print(f"\nQuery: {QUESTION!r}")
    for r in results:
        print(
            f"  score={r.score:.4f} section={r.payload['section_title']!r} "
            f"chunk_index={r.payload['chunk_index']}"
        )

    top = results[0]
    assert top.payload["section_title"].startswith(EXPECTED_SECTION), (
        f"Expected top section starting with {EXPECTED_SECTION!r}, got {top.payload['section_title']!r}"
    )
    assert top.score > 0.3, f"Top score {top.score} below sanity threshold 0.3"
    print(f"\nPASS: top result is {EXPECTED_SECTION!r} with score {top.score:.4f}")


if __name__ == "__main__":
    sys.exit(main())
