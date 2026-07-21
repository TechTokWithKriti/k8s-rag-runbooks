"""Header-aware markdown chunker. Splits on '## ' section headers; any
section longer than MAX_CHUNK_CHARS is further split with overlap."""

import hashlib
import re
import uuid

MAX_CHUNK_CHARS = 800
OVERLAP_CHARS = 100

# Fixed, arbitrary namespace UUID for this project's point IDs -- must stay
# constant across runs/phases so the same (source_doc, chunk_index) always
# hashes to the same point ID, which is what makes ingestion idempotent.
POINT_ID_NAMESPACE = uuid.UUID("6f1d1b3a-6e3b-4b8a-9c0a-2f8e9d7c5a10")


def point_id_for(source_doc: str, chunk_index: int) -> str:
    """Deterministic point ID: same (source_doc, chunk_index) always yields
    the same UUID, so re-running ingestion upserts in place instead of
    creating duplicates."""
    return str(uuid.uuid5(POINT_ID_NAMESPACE, f"{source_doc}:{chunk_index}"))


def content_hash_for(text: str) -> str:
    """Cheap (non-ML) fingerprint of a chunk's text, stored alongside it in
    Qdrant so a later run can tell 'already embedded, unchanged' apart from
    'already embedded, but this content is stale' without re-embedding to
    check."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def chunk_markdown(text: str, source_doc: str):
    sections = re.split(r"(?m)^## ", text)
    preamble, *rest = sections

    raw_sections = []
    if preamble.strip():
        title_match = re.match(r"(?m)^# (.+)$", preamble)
        title = title_match.group(1).strip() if title_match else "Preamble"
        raw_sections.append((title, preamble.strip()))

    for section in rest:
        lines = section.split("\n", 1)
        title = lines[0].strip()
        body = lines[1].strip() if len(lines) > 1 else ""
        raw_sections.append((title, body))

    chunks = []
    chunk_index = 0
    for title, body in raw_sections:
        if len(body) <= MAX_CHUNK_CHARS:
            chunks.append(
                {
                    "source_doc": source_doc,
                    "section_title": title,
                    "chunk_index": chunk_index,
                    "text": body,
                }
            )
            chunk_index += 1
        else:
            start = 0
            part = 1
            while start < len(body):
                end = start + MAX_CHUNK_CHARS
                piece = body[start:end]
                chunks.append(
                    {
                        "source_doc": source_doc,
                        "section_title": f"{title} (part {part})",
                        "chunk_index": chunk_index,
                        "text": piece,
                    }
                )
                chunk_index += 1
                part += 1
                start = end - OVERLAP_CHARS

    return chunks
