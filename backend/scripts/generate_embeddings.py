import argparse
import logging
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from ..artwork.sources import SOURCES
from ..database import database, initialize
from ..image_ai.clip_encoder import CLIPEncoder
from ..image_ai.settings import MODEL_NAME, MODEL_REVISION, TAG_COUNT, TAG_PROMPTS, TAG_SET_ID
from ..image_ai.vectors import cosine_scores, normalize_vectors

PUBLIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "public"
logger = logging.getLogger(__name__)


def local_image_bytes(url, public_dir):
    if not url.startswith("/") or url.startswith("//"):
        raise ValueError("Expected a local gallery URL.")
    root = public_dir.resolve()
    path = (root / url.removeprefix("/")).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Image path is outside the gallery.")
    return path.read_bytes()


def generate_embeddings(public_dir=PUBLIC_DIR, encoder_factory=CLIPEncoder, imported_source=None):
    initialize()
    with database() as db:
        images = db.execute("""
            SELECT i.id, i.title, i.url, e.image_fingerprint, e.tag_set_id
            FROM images i LEFT JOIN image_embeddings e
              ON e.image_id = i.id AND e.model_name = ? AND e.model_revision = ?
            WHERE ? IS NULL OR EXISTS (
                SELECT 1 FROM artwork_imports a WHERE a.image_id = i.id AND a.source = ?
            )
            ORDER BY i.position, i.id
        """, (MODEL_NAME, MODEL_REVISION, imported_source, imported_source)).fetchall()

    counts = Counter(updated=0, skipped=0, failed=0)
    encoder = None
    for image in images:
        try:
            content = local_image_bytes(image["url"], public_dir)
            fingerprint = sha256(content).hexdigest()
            if fingerprint == image["image_fingerprint"] and image["tag_set_id"] == TAG_SET_ID:
                counts["skipped"] += 1
                continue

            with Image.open(BytesIO(content)) as original:
                rgb = ImageOps.exif_transpose(original).convert("RGB")
        except (OSError, ValueError) as error:
            logger.warning("Could not read %s (ID %s): %s", image["title"], image["id"], error)
            counts["failed"] += 1
            continue

        if encoder is None:
            encoder = encoder_factory()

        vector = normalize_vectors(encoder.encode_image(rgb))
        scores = cosine_scores(encoder.tag_vectors, vector)
        top_tags = sorted(range(len(scores)), key=lambda index: -scores[index])[:TAG_COUNT]

        with database() as db:
            db.execute("""
                INSERT INTO image_embeddings (
                    image_id, model_name, model_revision, image_fingerprint, tag_set_id, vector
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(image_id) DO UPDATE SET
                    model_name = excluded.model_name, model_revision = excluded.model_revision,
                    image_fingerprint = excluded.image_fingerprint,
                    tag_set_id = excluded.tag_set_id, vector = excluded.vector
            """, (image["id"], MODEL_NAME, MODEL_REVISION, fingerprint, TAG_SET_ID, vector.tobytes()))
            db.execute("DELETE FROM image_ai_tags WHERE image_id = ?", (image["id"],))
            db.executemany("""
                INSERT INTO image_ai_tags (image_id, tag, score) VALUES (?, ?, ?)
            """, [(image["id"], TAG_PROMPTS[index][0], float(scores[index])) for index in top_tags])
        counts["updated"] += 1
        logger.info("Encoded %s", image["title"])

    return counts


def main():
    parser = argparse.ArgumentParser(description="Generate CLIP embeddings and tags for the local gallery.")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--source", choices=SOURCES, help="Limit generation to imported artwork from a museum.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        counts = generate_embeddings(encoder_factory=lambda: CLIPEncoder(device=args.device), imported_source=args.source)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        logger.error("Embedding generation stopped: %s", error)
        return 1
    logger.info("Updated %d · Skipped %d · Failed %d", counts["updated"], counts["skipped"], counts["failed"])
    return int(counts["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
