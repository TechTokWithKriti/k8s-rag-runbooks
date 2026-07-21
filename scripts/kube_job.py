"""Shared helper for Phase 2 test scripts: recreate the runbook-docs
ConfigMap from the current contents of docs/runbooks/ and re-run the
ingest-runbooks Job, returning its logs for the caller to parse/assert on."""

import re
import subprocess
from pathlib import Path

NAMESPACE = "project1"
DOCS_DIR = Path(__file__).parent.parent / "docs" / "runbooks"
JOB_MANIFEST = (
    Path(__file__).parent.parent / "manifests" / "02-ingestion-job" / "job.yaml"
)

LOG_LINE_RE = re.compile(
    r"^\s*(\S+): (\d+) chunks total, (\d+) unchanged \(skipped\), "
    r"(\d+) \(re\)embedded, (\d+) orphaned point\(s\) removed$"
)


def run(cmd, **kwargs):
    print(f"$ {' '.join(cmd)}")
    return subprocess.run(cmd, check=True, **kwargs)


def rerun_ingestion_job() -> str:
    """Recreate the ConfigMap, delete + re-apply the Job, wait for
    completion, print and return its logs."""
    apply = run(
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
    logs = run(
        ["kubectl", "logs", "job/ingest-runbooks", "-n", NAMESPACE],
        capture_output=True,
        text=True,
    ).stdout
    print(logs)
    return logs


def parse_per_doc_summary(logs: str) -> dict:
    """Parse ingest_all.py's per-doc summary lines into
    {doc_name: {"total": int, "skipped": int, "reembedded": int, "orphaned": int}}."""
    result = {}
    for line in logs.splitlines():
        m = LOG_LINE_RE.match(line)
        if m:
            doc, total, skipped, reembedded, orphaned = m.groups()
            result[doc] = {
                "total": int(total),
                "skipped": int(skipped),
                "reembedded": int(reembedded),
                "orphaned": int(orphaned),
            }
    return result
