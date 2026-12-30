"""Phase 2 Test 4: idempotent re-run on an unchanged corpus.

Re-runs the ingest-runbooks Job against docs/runbooks/ as they currently
stand (no edits made by this script) and asserts:
  - points_count is unchanged.
  - every doc's log line shows 100% skipped, 0% (re)embedded, 0 orphaned --
    proof the content-hash check is actually skipping work, not just that
    IDs happen to collide.
"""

import os
import sys
from pathlib import Path

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path(__file__).parent))
from kube_job import parse_per_doc_summary, rerun_ingestion_job  # noqa: E402

COLLECTION = "runbooks"


def main():
    client = QdrantClient(
        host="localhost", port=6333, api_key=os.environ.get("QDRANT_API_KEY"), https=False
    )

    before = client.get_collection(COLLECTION).points_count
    print(f"points_count before: {before}")

    logs = rerun_ingestion_job()
    per_doc = parse_per_doc_summary(logs)

    after = client.get_collection(COLLECTION).points_count
    print(f"points_count after: {after}")

    ok = True
    if after != before:
        print(f"FAIL: expected points_count unchanged, got {before} -> {after}")
        ok = False
    if not per_doc:
        print("FAIL: couldn't parse any per-doc summary lines from the Job's logs")
        ok = False

    for doc, stats in per_doc.items():
        if stats["reembedded"] != 0 or stats["skipped"] != stats["total"] or stats["orphaned"] != 0:
            print(f"FAIL: {doc} was not fully skipped: {stats}")
            ok = False

    if not ok:
        return 1
    print(
        f"\nPASS: points_count unchanged at {after}, all {len(per_doc)} docs "
        f"100% skipped / 0% (re)embedded / 0 orphaned"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
