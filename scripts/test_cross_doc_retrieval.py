"""Phase 2 Test 3: cross-document retrieval correctness. Three queries, each
with a known-answer chunk in a different source doc, verifying results aren't
just an RB-001 fluke.

Asserts source_doc + score only, not section_title: same-document sections
often share vocabulary (e.g. a runbook's Symptoms and Verification sections
both naming the same CloudWatch metric), so the model can legitimately rank
a differently-labeled section above the one a human would pick first, while
still being right about which document -- and which underlying fact --
answers the question. See Learnings.md Phase 2 Round 4 for the full
evaluation of why this doesn't threaten Phase 3 answer quality."""

import os
import sys

from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

COLLECTION = "runbooks"

CASES = [
    {
        "question": "What SQL query shows which database connections are idle in a transaction?",
        "expected_doc": "RB-004-rds-connection-pool-exhaustion.md",
    },
    {
        "question": "What causes a Lambda function to run out of concurrency?",
        "expected_doc": "RB-002-lambda-throttling.md",
    },
    {
        "question": "How do I tell whether an IAM permissions boundary is blocking an action?",
        "expected_doc": "RB-011-iam-permission-boundary-denies.md",
    },
]


def main():
    model = SentenceTransformer("all-MiniLM-L6-v2")
    client = QdrantClient(
        host="localhost", port=6333, api_key=os.environ.get("QDRANT_API_KEY"), https=False
    )

    failures = 0
    for case in CASES:
        query_vector = model.encode(case["question"]).tolist()
        results = client.query_points(
            collection_name=COLLECTION, query=query_vector, limit=3
        ).points
        top = results[0]

        print(f"Q: {case['question']!r}")
        for r in results:
            print(
                f"    doc={r.payload['source_doc']!r} "
                f"section={r.payload['section_title']!r} score={r.score:.4f}"
            )

        ok = top.payload["source_doc"] == case["expected_doc"] and top.score > 0.3
        if not ok:
            print(f"  FAIL: expected doc={case['expected_doc']!r}, score>0.3")
            failures += 1
        else:
            print("  PASS")

    if failures:
        print(f"\n{failures}/{len(CASES)} cases FAILED")
        return 1
    print(f"\nPASS: all {len(CASES)} cross-document retrieval cases correct")
    return 0


if __name__ == "__main__":
    sys.exit(main())
