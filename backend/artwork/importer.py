import json
import logging
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError

from PIL import Image, ImageOps

from ..database import database, initialize
from .metadata import gallery_metadata
from .sources import DEFAULT_QUERIES, MuseumClient

PUBLIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "public"
logger = logging.getLogger(__name__)


def prepare_image(data):
    with Image.open(BytesIO(data)) as source:
        image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((1000, 1000), Image.Resampling.LANCZOS)
        output = BytesIO()
        image.save(output, "JPEG", quality=86, optimize=True)
        shape = 1 if image.height > image.width * 1.2 else 2 if image.width > image.height * 1.15 else 0
        return output.getvalue(), shape


def persist_artwork(artwork, content, shape, public_dir, known_hashes=(), *, watercolor=False):
    if not re.fullmatch(r"[a-z]+-[a-z0-9_]+", f"{artwork.source}-{artwork.source_id}"):
        raise ValueError("Invalid artwork source identifier.")
    fingerprint = sha256(content).hexdigest()
    url = f"/photos/imported/{artwork.source}-{artwork.source_id}.jpg"
    path = Path(public_dir) / url.lstrip("/")
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("SELECT image_id, sha256 FROM artwork_imports WHERE source = ? AND source_id = ?",
                              (artwork.source, artwork.source_id)).fetchone()
        if existing and existing["sha256"] != fingerprint:
            # Keep the existing asset and provenance when the upstream image changed.
            return False
        duplicate = db.execute("SELECT 1 FROM artwork_imports WHERE sha256 = ?", (fingerprint,)).fetchone()
        if not existing and (duplicate or fingerprint in known_hashes):
            return False
        if watercolor and not existing and db.execute(
            "SELECT 1 FROM images WHERE source_url = ? OR original_url = ?",
            (artwork.source_url, artwork.original_url),
        ).fetchone():
            return False
        if existing and path.is_file():
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
        try:
            temporary.write_bytes(content)
            temporary.replace(path)
            if existing:
                return True
            styles, subjects, tags = gallery_metadata(artwork.title, artwork.medium, artwork.category,
                                                      styles=artwork.styles, subjects=artwork.subjects, tags=artwork.tags)
            # Watercolor underdrawings can mention graphite without being standalone sketches.
            if watercolor:
                styles = json.dumps(artwork.styles)
            image_id = db.execute("""
                INSERT INTO images (title, artist, medium, category, url, attribution, source_url,
                                    original_url, license, shape, styles, subjects, tags, position)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, (SELECT COALESCE(MAX(position), -1) + 1 FROM images))
            """, (artwork.title, artwork.artist, artwork.medium, artwork.category, url, artwork.attribution,
                  artwork.source_url, artwork.original_url, artwork.license, shape,
                  styles, subjects, tags)).lastrowid
            db.execute("INSERT INTO artwork_imports VALUES (?, ?, ?, ?)",
                       (artwork.source, artwork.source_id, image_id, fingerprint))
            if watercolor:
                db.execute("INSERT INTO watercolor_batch VALUES (?)", (image_id,))
        finally:
            temporary.unlink(missing_ok=True)
    return True


def import_artworks(source, target, query=None, public_dir=PUBLIC_DIR, client=None):
    initialize()
    client = client or MuseumClient()
    public_dir = Path(public_dir)
    with database() as db:
        count = db.execute("SELECT COUNT(*) FROM artwork_imports WHERE source = ?", (source,)).fetchone()[0]
        files = db.execute("""
            SELECT a.source_id, i.url FROM artwork_imports a JOIN images i ON i.id = a.image_id
            WHERE a.source = ?
        """, (source,)).fetchall()
        needs_repair = {row["source_id"] for row in files if not (public_dir / row["url"].lstrip("/")).is_file()}
        known = {row["source_id"] for row in files} - needs_repair
        original_urls = [row["url"] for row in db.execute("""
            SELECT i.url FROM images i WHERE NOT EXISTS (SELECT 1 FROM artwork_imports a WHERE a.image_id = i.id)
        """)]
    if count >= target and not needs_repair:
        return count
    originals = ((public_dir / url.lstrip("/")).resolve() for url in original_urls if url.startswith("/photos/"))
    original_hashes = {sha256(path.read_bytes()).hexdigest() for path in originals
                       if path.is_relative_to(public_dir.resolve()) and path.is_file()}
    subjects = (query,) if query or source == "cma" else DEFAULT_QUERIES
    batches = [iter(client.records(source, seed, known)) for seed in subjects]
    while batches and (count < target or needs_repair):
        remaining = []
        for batch in batches:
            try:
                artwork = next(batch)
            except StopIteration:
                continue
            except HTTPError as error:
                if error.code not in (403, 404):
                    raise
                logger.warning("A museum search was unavailable. Continuing with the other subjects.")
                continue
            remaining.append(batch)
            if artwork is None or artwork.source_id in known:
                continue
            if count >= target and artwork.source_id not in needs_repair:
                continue
            try:
                content, shape = prepare_image(client.read(artwork.preview_url, max_bytes=12_000_000))
            except HTTPError as error:
                if error.code not in (403, 404, 410):
                    raise
                logger.warning("Artwork %s image is unavailable.", artwork.source_id)
                continue
            except (OSError, ValueError, Image.DecompressionBombError) as error:
                logger.warning("Skipped artwork %s: %s", artwork.source_id, error)
                continue
            if persist_artwork(artwork, content, shape, public_dir, original_hashes):
                with database() as db:
                    count = db.execute("SELECT COUNT(*) FROM artwork_imports WHERE source = ?", (source,)).fetchone()[0]
                needs_repair.discard(artwork.source_id)
                logger.info("%d · %s", count, artwork.title)
            known.add(artwork.source_id)
            if count >= target and not needs_repair:
                break
        batches = remaining
    return count - len(needs_repair)
