"""Load licensed guide sections and refresh the small SQLite vector index."""
from hashlib import sha256
import json
from pathlib import Path
import re

from .embeddings import LEXICAL, SEMANTIC, lexical_vector, sentence_encoder

ROOT = Path(__file__).parent
GUIDE_URL = "https://github.com/Maple483/VibeBoard-AI/blob/main/backend/coach/guides.md"
LICENSE = "CC BY 4.0"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
STYLES = ("Sketching", "Line Art", "Architectural Drawing")


def source_files():
    return (ROOT / "sources.json").read_bytes(), (ROOT / "guides.md").read_bytes()


def source_sections(files):
    manifest, guide = files
    headings = re.split(r"^## (.+)$", guide.decode("utf-8-sig"), flags=re.M)
    chapters = dict(zip(headings[1::2], headings[2::2]))
    for entry in json.loads(manifest):
        source = dict(entry)
        sections = source.pop("sections", None)
        if sections is None:
            fragment = re.sub(r"[^a-z0-9 -]", "", source["title"].lower()).replace(" ", "-")
            source.update(source_url=f"{GUIDE_URL}#{fragment}", attribution="VibeBoard AI contributors")
            sections = re.split(r"^### .+$", chapters[source["title"]], flags=re.M)
        for index, text in enumerate(sections, start=1):
            yield {
                **source, "id": f"{source['id']}-{index}", "document_id": source["id"],
                "text": text.strip(), "license": LICENSE, "license_url": LICENSE_URL,
            }


def ingest(db, *, semantic=False, force=False):
    files = source_files()
    stamp = sha256(b"\n".join(files) + LEXICAL.encode()).hexdigest()
    db.execute("""CREATE TABLE IF NOT EXISTS coach_chunks (
        id TEXT PRIMARY KEY, stamp TEXT NOT NULL, source TEXT NOT NULL,
        lexical BLOB NOT NULL, semantic_model TEXT, semantic BLOB
    )""")
    def current_count():
        row = db.execute("SELECT stamp, semantic_model FROM coach_chunks LIMIT 1").fetchone()
        if row and row["stamp"] == stamp and (not semantic or row["semantic_model"] == SEMANTIC):
            return db.execute("SELECT count(*) FROM coach_chunks").fetchone()[0]
        return None

    if not force and (count := current_count()) is not None:
        return count

    sections = list(source_sections(files))
    documents = [f"{s['title']} {s['terms']} {s['text']}" for s in sections]
    vectors = sentence_encoder(False).encode(documents, normalize_embeddings=True) if semantic else [None] * len(sections)
    db.execute("BEGIN IMMEDIATE")
    # An explicit semantic ingestion may finish while a first request builds the lexical index.
    if not force and (count := current_count()) is not None:
        return count
    db.execute("DELETE FROM coach_chunks")
    db.executemany("INSERT INTO coach_chunks VALUES (?, ?, ?, ?, ?, ?)", [
        (section["id"], stamp, json.dumps(section), lexical_vector(text).tobytes(),
         SEMANTIC if semantic else None, vector.astype("<f4").tobytes() if semantic else None)
        for section, text, vector in zip(sections, documents, vectors)
    ])
    return len(sections)
