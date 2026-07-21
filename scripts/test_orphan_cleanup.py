"""Phase 2 Test 6: orphan cleanup on a shrinking doc.

Assumes a section has already been deleted from TARGET_DOC (see phase2.md
Test 6) so the doc's chunk count has dropped by one. This script:
  1. Records points_count before the re-run.
  2. Recreates the runbook-docs ConfigMap and re-runs the ingest-runbooks Job
     via kubectl (subprocess), waiting for completion.
  3. Asserts: points_count dropped by exactly the expected amount, and the
     specific old point ID that fell out of the doc's new chunk set is gone
     from Qdrant.

Does not revert the deletion -- that's a separate, deliberate step (see
phase2.md Test 6, step 15) so a failed run doesn't silently restore state
before it's been inspected.
"""

import subprocess
import sys
from pathlib import Path

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path(__file__).parent))
from chunking import chunk_markdown, point_id_for  # noqa: E402

NAMESPACE = "project1"
COLLECTION = "runbooks"
DOCS_DIR = Path(__file__).parent.parent / "docs" / "runbooks"
JOB_MANIFEST = (
    Path(__file__).parent.parent / "manifests" / "02-ingestion-job" / "job.yaml"
)

TARGET_DOC = "RB-013-elasticache-redis-failover.md"
# Point ID that existed before the deletion (old chunk_index=13, "Related
# Runbooks" under the pre-deletion numbering) and should no longer be
# reachable under any current chunk_index once the doc has shrunk by one.
ORPHANED_CHUNK_INDEX = 13


def run(cmd):
    print(f"$ {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def main():
    client = QdrantClient(host="localhost", port=6333)

    before = client.get_collection(COLLECTION).points_count
    print(f"points_count before: {before}")

    current_chunks = chunk_markdown(
        (DOCS_DIR / TARGET_DOC).read_text(), source_doc=TARGET_DOC
    )
    current_total = len(current_chunks)
    print(f"{TARGET_DOC} now chunks to {current_total} pieces")

    orphaned_id = point_id_for(TARGET_DOC, ORPHANED_CHUNK_INDEX)
    still_expected = any(
        point_id_for(TARGET_DOC, c["chunk_index"]) == orphaned_id
        for c in current_chunks
    )
    if still_expected:
        print(
            f"FAIL: chunk_index={ORPHANED_CHUNK_INDEX} is still part of the "
            f"current chunk set -- doc wasn't actually shrunk, nothing to test"
        )
        return 1

    apply = subprocess.run(
        [
            "kubectl",
            "create",
            "configmap",
            "runbook-docs",
            f"--from-file={DOCS_DIR}",
            "-n",
            NAMESPACE,
            "--dry-run=client",
            "-o",
            "yaml",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["kubectl", "apply", "-f", "-"], input=apply.stdout, text=True, check=True
    )
    run(["kubectl", "delete", "job", "ingest-runbooks", "-n", NAMESPACE])
    run(["kubectl", "apply", "-f", str(JOB_MANIFEST)])
    run(
        [
            "kubectl",
            "wait",
            "--for=condition=complete",
            "job/ingest-runbooks",
            "-n",
            NAMESPACE,
            "--timeout=180s",
        ]
    )

    logs = subprocess.run(
        ["kubectl", "logs", "job/ingest-runbooks", "-n", NAMESPACE],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    print(logs)

    after = client.get_collection(COLLECTION).points_count
    print(f"points_count after: {after}")

    orphan_lookup = client.retrieve(
        collection_name=COLLECTION, ids=[orphaned_id], with_payload=False
    )

    ok = True
    if after != before - 1:
        print(f"FAIL: expected points_count to drop by 1 ({before} -> {before - 1}), got {after}")
        ok = False
    if orphan_lookup:
        print(f"FAIL: orphaned point {orphaned_id} still present in Qdrant")
        ok = False

    if not ok:
        return 1
    print(
        f"\nPASS: points_count dropped {before} -> {after}, "
        f"orphaned point {orphaned_id} confirmed removed from Qdrant"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
