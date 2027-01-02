import argparse
import logging
from collections import Counter
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from ..artwork.local_files import local_image_bytes
from ..artwork.sources import SOURCES
from ..database import database, initialize
from ..image_ai.clip_encoder import CLIPEncoder
from ..image_ai.settings import MODEL_NAME, MODEL_REVISION, TAG_COUNT, TAG_PROMPTS, TAG_SET_ID
from ..image_ai.storage import write_embedding
from ..image_ai.vectors import cosine_scores, normalize_vectors

PUBLIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "public"
logger = logging.getLogger(__name__)


def generate_embeddings(public_dir=PUBLIC_DIR, encoder_factory=CLIPEncoder, imported_source=None,
                        community_only=False, watercolor_only=False):
    initialize()
    with database() as db:
        images = db.execute("""
            SELECT i.id, i.title, i.url, e.image_fingerprint, e.tag_set_id, c.image_id AS community
            FROM images i LEFT JOIN image_embeddings e
              ON e.image_id = i.id AND e.model_name = ? AND e.model_revision = ?
            LEFT JOIN community_artworks c ON c.image_id = i.id
            WHERE (NOT ? OR c.image_id IS NOT NULL) AND (? IS NULL OR EXISTS (
                SELECT 1 FROM artwork_imports a WHERE a.image_id = i.id AND a.source = ?
            ))
            AND (NOT ? OR EXISTS (SELECT 1 FROM watercolor_batch w WHERE w.image_id = i.id))
            ORDER BY i.position, i.id
        """, (MODEL_NAME, MODEL_REVISION, community_only, imported_source, imported_source, watercolor_only)).fetchall()

    counts = Counter(updated=0, skipped=0, failed=0)
    encoder = None
    for image in images:
        try:
            if image["community"]:
                with database() as db:
                    row = db.execute("SELECT image_bytes FROM community_artworks WHERE image_id = ?", (image["id"],)).fetchone()
                if row is None:
                    continue
                content = row["image_bytes"]
            else:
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
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM images WHERE id = ?", (image["id"],)).fetchone():
                continue
            write_embedding(db, image["id"], fingerprint, vector,
                            [(TAG_PROMPTS[index][0], float(scores[index])) for index in top_tags])
        counts["updated"] += 1
        logger.info("Encoded %s", image["title"])

    return counts


def main():
    parser = argparse.ArgumentParser(description="Generate CLIP embeddings and tags for the local gallery.")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--community", action="store_true", help="Only process community uploads.")
    source.add_argument("--source", choices=SOURCES, help="Limit generation to imported artwork from a museum.")
    source.add_argument("--watercolors", action="store_true", help="Only process the verified watercolor batch.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        counts = generate_embeddings(encoder_factory=lambda: CLIPEncoder(device=args.device), imported_source=args.source,
                                     community_only=args.community, watercolor_only=args.watercolors)
    except (ImportError, OSError, RuntimeError, ValueError) as error:
        logger.error("Embedding generation stopped: %s", error)
        return 1
    logger.info("Updated %d · Skipped %d · Failed %d", counts["updated"], counts["skipped"], counts["failed"])
    return int(counts["failed"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
