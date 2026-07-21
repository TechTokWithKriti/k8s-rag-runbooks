"""Header-aware markdown chunker. Splits on '## ' section headers; any
section longer than MAX_CHUNK_CHARS is further split with overlap."""

import re

MAX_CHUNK_CHARS = 800
OVERLAP_CHARS = 100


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
