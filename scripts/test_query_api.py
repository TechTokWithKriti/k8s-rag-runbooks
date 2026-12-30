"""End-to-end tests for the query API over HTTP.

Usage: kubectl port-forward -n project1 svc/query-api 8000:8000
       python scripts/test_query_api.py http://127.0.0.1:8000
"""

import sys

import requests

CROSS_DOC_CASES = [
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

OUT_OF_CORPUS_QUESTION = "What's the recommended way to configure Kubernetes horizontal pod autoscaling based on custom Prometheus metrics?"


def test_health(base_url: str) -> bool:
    resp = requests.get(f"{base_url}/health", timeout=10)
    ok = resp.status_code == 200
    print(f"Test 1 (health): status={resp.status_code} body={resp.json()!r}")
    print("  PASS" if ok else "  FAIL")
    return ok


def test_single_doc(base_url: str) -> bool:
    case = CROSS_DOC_CASES[0]
    resp = requests.post(f"{base_url}/query", json={"question": case["question"]}, timeout=150)
    data = resp.json()
    sources = [s["source_doc"] for s in data.get("sources", [])]
    ok = (
        resp.status_code == 200
        and case["expected_doc"] in sources
        and len(data.get("answer", "")) > 0
    )
    print(f"Test 2 (single-doc grounded answer): sources={sources}")
    print(f"  answer: {data.get('answer', '')!r}")
    print("  PASS" if ok else "  FAIL")
    return ok


def test_cross_doc(base_url: str) -> bool:
    failures = 0
    for case in CROSS_DOC_CASES:
        resp = requests.post(f"{base_url}/query", json={"question": case["question"]}, timeout=150)
        data = resp.json()
        sources = [s["source_doc"] for s in data.get("sources", [])]
        ok = resp.status_code == 200 and case["expected_doc"] in sources
        print(f"Test 3 (cross-doc) Q: {case['question']!r}")
        print(f"    expected={case['expected_doc']!r} sources={sources}")
        print("    PASS" if ok else "    FAIL")
        if not ok:
            failures += 1
    return failures == 0


def test_out_of_corpus(base_url: str) -> bool:
    resp = requests.post(f"{base_url}/query", json={"question": OUT_OF_CORPUS_QUESTION}, timeout=150)
    data = resp.json()
    answer = data.get("answer", "")
    sources = data.get("sources", [])
    no_sources = len(sources) == 0
    declines = any(
        phrase in answer.lower()
        for phrase in ["don't know", "couldn't find", "not covered", "no information", "not found"]
    )
    ok = resp.status_code == 200 and (no_sources or declines)
    print(f"Test 4 (out-of-corpus grounding): sources={sources}")
    print(f"  answer: {answer!r}")
    print("  PASS" if ok else "  FAIL")
    return ok


def test_input_limit(base_url: str) -> bool:
    resp = requests.post(f"{base_url}/query", json={"question": "x" * 5000}, timeout=10)
    ok = resp.status_code == 422
    print(f"Test 5 (oversized question rejected): status={resp.status_code}")
    print("  PASS" if ok else "  FAIL")
    return ok


def main():
    if len(sys.argv) != 2:
        print("Usage: python scripts/test_query_api.py <base_url>")
        return 1
    base_url = sys.argv[1].rstrip("/")

    results = {
        "Test 1 (health)": test_health(base_url),
        "Test 2 (single-doc)": test_single_doc(base_url),
        "Test 3 (cross-doc)": test_cross_doc(base_url),
        "Test 4 (out-of-corpus)": test_out_of_corpus(base_url),
        "Test 5 (input limit)": test_input_limit(base_url),
    }

    failures = [name for name, ok in results.items() if not ok]
    print()
    if failures:
        print(f"FAILED: {', '.join(failures)}")
        return 1
    print("PASS: all 5 tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
