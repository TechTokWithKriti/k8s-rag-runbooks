"""Phase 2 Test 5: targeted re-embed on a real edit.

Self-contained: inserts one temporary marker sentence into TARGET_DOC's
Diagnostic Steps (a fallback-split, >800-char section), verifies the
edit's effects, then reverts the file and re-runs the Job again to restore
the pre-test baseline -- so this script leaves no lasting change, and is
safe to re-run.

Asserts:
  - Every doc other than TARGET_DOC shows 0 (re)embedded, 0 orphaned.
  - TARGET_DOC shows >=1 (re)embedded and 0 orphaned (a same-section content
    edit changes chunk content, not chunk count -- see Learnings.md Round 5
    for why more than one sibling chunk can legitimately re-embed when the
    edit falls inside an oversized, character-window-split section).
  - The marker text is actually present in Qdrant's payload for the chunk
    containing the edit, proving the new content -- not just a hash flag --
    made it into the database.
"""

import os
import sys
from pathlib import Path

from qdrant_client import QdrantClient

sys.path.insert(0, str(Path(__file__).parent))
from chunking import chunk_markdown, point_id_for  # noqa: E402
from kube_job import DOCS_DIR, parse_per_doc_summary, rerun_ingestion_job  # noqa: E402

COLLECTION = "runbooks"
TARGET_DOC = "RB-004-rds-connection-pool-exhaustion.md"
TARGET_PATH = DOCS_DIR / TARGET_DOC

ANCHOR = (
    "   SELECT client_addr, count(*) FROM pg_stat_activity GROUP BY client_addr ORDER BY 2 DESC;\n"
    "   ```\n"
)
MARKER_LINE = (
    "   (Test 5 marker: temporary sentence inserted by test_targeted_reembed.py.)\n"
)


def find_marker_chunk_index(text: str) -> int:
    for c in chunk_markdown(text, source_doc=TARGET_DOC):
        if MARKER_LINE.strip() in c["text"]:
            return c["chunk_index"]
    raise AssertionError("marker text not found in any chunk after edit")


def check_no_other_doc_touched(per_doc: dict) -> list:
    problems = []
    for doc, stats in per_doc.items():
        if doc == TARGET_DOC:
            continue
        if stats["reembedded"] != 0 or stats["orphaned"] != 0:
            problems.append(f"{doc} unexpectedly changed: {stats}")
    return problems


def main():
    original = TARGET_PATH.read_text()
    if ANCHOR not in original:
        print(f"FAIL: anchor text not found in {TARGET_DOC} -- doc may have changed")
        return 1

    edited = original.replace(ANCHOR, ANCHOR + MARKER_LINE, 1)
    TARGET_PATH.write_text(edited)
    print(f"Inserted marker sentence into {TARGET_DOC}")

    ok = True
    try:
        marker_chunk_index = find_marker_chunk_index(edited)
        marker_point_id = point_id_for(TARGET_DOC, marker_chunk_index)

        logs = rerun_ingestion_job()
        per_doc = parse_per_doc_summary(logs)

        target_stats = per_doc.get(TARGET_DOC)
        if not target_stats or target_stats["reembedded"] < 1:
            print(f"FAIL: expected {TARGET_DOC} to show >=1 (re)embedded, got {target_stats}")
            ok = False
        elif target_stats["orphaned"] != 0:
            print(f"FAIL: expected 0 orphaned for {TARGET_DOC}, got {target_stats}")
            ok = False

        problems = check_no_other_doc_touched(per_doc)
        if problems:
            for p in problems:
                print(f"FAIL: {p}")
            ok = False

        client = QdrantClient(
        host="localhost", port=6333, api_key=os.environ.get("QDRANT_API_KEY"), https=False
    )
        pts = client.retrieve(
            collection_name=COLLECTION, ids=[marker_point_id], with_payload=True
        )
        if not pts or "Test 5 marker" not in pts[0].payload.get("text", ""):
            print(f"FAIL: marker text not found in Qdrant payload for {marker_point_id}")
            ok = False

        if ok:
            print(
                f"\nPASS: {TARGET_DOC} re-embedded {target_stats['reembedded']} "
                f"chunk(s) (0 orphaned), no other doc touched, marker text "
                f"confirmed in Qdrant at {marker_point_id}"
            )
    finally:
        TARGET_PATH.write_text(original)
        print(f"\nReverted {TARGET_DOC} to its original content; re-running Job to restore baseline...")
        rerun_ingestion_job()

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
