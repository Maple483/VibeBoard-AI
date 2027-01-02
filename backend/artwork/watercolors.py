"""Import watercolors using collection metadata and review uncertain OpenBrush labels."""
import csv
import json
from base64 import b64decode
from collections import defaultdict, deque
from dataclasses import replace
from hashlib import sha256
import logging
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlencode

from PIL import Image

from ..database import database, initialize
from .importer import PUBLIC_DIR, persist_artwork, prepare_image
from .metadata import SUBJECTS, combine, concepts, words
from .sources import MET, MuseumClient, category_for, from_met, positive_id, secure_url

OPENBRUSH = "jaddai/openbrush"
VIEWER = "https://datasets-server.huggingface.co"
OPENBRUSH_ID = re.compile(r"[0-9]{6}_[a-f0-9]{8}")
MET_CATALOG = Path(__file__).with_name("watercolor_met_ids.txt")
WATER = re.compile(r"^(?:(?:transparent|opaque|monochrome) )?(?:watercolou?rs?|aquarelle)\b", re.I)
OTHER_MEDIA = re.compile(r"\b(oil|acrylic|tempera|lithograph\w*|etching|woodblock|woodcut|screenprint|photograph\w*|print|pastel)\b", re.I)
OBJECT_TYPE = re.compile(r"\b(prints?|photograph\w*|textile\w*|wallpaper|ceramic\w*|certificates?|fraktur|manuscripts?|scrapbooks?|albums?|pattern books?)\b", re.I)
logger = logging.getLogger(__name__)


def verified_watercolor(medium, classification=""):
    return bool(WATER.search(medium.strip()) and not OTHER_MEDIA.search(medium)
                and not OBJECT_TYPE.search(classification))


def met_watercolor(row):
    artwork = from_met(row)
    kind = " ".join((row.get("classification") or "", row.get("objectName") or ""))
    if artwork is None or not verified_watercolor(artwork.medium, kind):
        return None
    tags = tuple(tag["term"] for tag in row.get("tags") or [] if isinstance(tag.get("term"), str) and tag["term"].strip())
    subjects = combine(concepts(" ".join((artwork.title, *tags)), SUBJECTS), tags)
    return replace(artwork, category=category_for(artwork.title, " ".join(tags)), styles=("Watercolor",),
                   subjects=subjects, tags=combine(tags, ("watercolor",)))


def openbrush_rows(client, endpoint, **options):
    params = urlencode({"dataset": OPENBRUSH, "config": "default", "split": "train", **options})
    data = json.loads(client.read(f"{VIEWER}/{endpoint}?{params}", max_bytes=18_000_000))
    return [(item["row_idx"], item["row"]) for item in data.get("rows", ())]


def valid_openbrush_id(value):
    return isinstance(value, str) and OPENBRUSH_ID.fullmatch(value) is not None


def flag(source, source_id, reason, locator=""):
    with database() as db:
        db.execute("INSERT OR REPLACE INTO watercolor_review VALUES (?, ?, ?, ?)",
                   (source, str(source_id), reason, locator))


def openbrush_candidates(client, reviewed):
    # Viewer search uses descriptive text. Its results need independent corroboration.
    for row_index, row in reviewed:
        row_id, object_id = row["openbrush_id"], row["met_object_id"]
        rows = openbrush_rows(client, "rows", offset=row_index, length=1)
        if not rows or rows[0][1]["id"] != row_id:
            flag("openbrush", row_id, "The reviewed OpenBrush row ID changed.", str(row_index))
            continue
        metadata = rows[0][1]
        artwork = met_watercolor(client.json(f"{MET}/v1/objects/{object_id}"))
        if not artwork or not same_artist(artwork.artist, metadata.get("artist", "")):
            flag("openbrush", row_id, "The collection record did not verify the medium, public-domain status and artist.", str(row_index))
            continue
        image = metadata.get("image")
        if isinstance(image, list):
            image = image[0] if image else None
        inline = image.get("bytes") if isinstance(image, dict) else None
        asset = image.get("src") if isinstance(image, dict) else None
        preview = (secure_url(asset, "datasets-server.huggingface.co") or
                   secure_url(asset, "huggingface.co") or secure_url(asset, "cdn-uploads.huggingface.co"))
        content = b64decode(inline, validate=True) if isinstance(inline, str) and len(inline) <= 16_000_000 else None
        if not (preview or content):
            flag("openbrush", row_id, "The viewer did not provide a downloadable image.", str(row_index))
            continue
        yield (replace(artwork, source="openbrush", source_id=row_id, preview_url=preview or artwork.preview_url,
                       attribution="OpenBrush (CC0 1.0); collection metadata from The Metropolitan Museum of Art"), content)

    # The data card identifies this watercolor-tagged example. Its actual row is
    # inspected without scanning the multi-gigabyte image shards.
    rows = openbrush_rows(client, "rows", offset=20486, length=1)
    verified_ids = {item["openbrush_id"] for _, item in reviewed}
    for index, row in rows:
        row_id = row.get("id")
        if valid_openbrush_id(row_id) and row_id not in verified_ids:
            tags = " ".join(row.get("tags") or ()).replace("_", " ").casefold()
            style = row.get("style_description") or ""
            if not re.search(r"watercolou?r|aquarelle", tags + " " + style, re.I):
                continue
            conflict = bool(OTHER_MEDIA.search(tags + " " + style))
            reason = ("Watercolor and a conflicting medium appear in generated metadata."
                      if conflict else "Generated watercolor description lacks an authoritative collection record.")
            flag("openbrush", row_id, reason, str(index))


def same_artist(left, right):
    left_words, right_words = set(words(str(left))), set(words(str(right)))
    return bool(left_words) and left_words == right_words


def load_reviews(path):
    if path is None:
        return []
    with Path(path).open(encoding="utf-8-sig") as handle:
        records = json.load(handle)
    if not isinstance(records, list) or not all(isinstance(record, dict) for record in records):
        raise ValueError("OpenBrush reviews must be a JSON list of record objects.")
    reviews = []
    for record in records:
        index, row_id, object_id = (record[key] for key in ("row_index", "openbrush_id", "met_object_id"))
        if type(index) is not int or not 0 <= index < 75_313 or not valid_openbrush_id(row_id) or not positive_id(object_id):
            raise ValueError("An OpenBrush review requires a valid row index, OpenBrush ID and Met object ID.")
        reviews.append((index, record))
    return reviews


def csv_candidates(path):
    # Start with records that the official inventory marks as public domain. The object API
    # remains authoritative. Interleave artists to avoid taking the entire batch from one series.
    artists = defaultdict(deque)
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            medium = row.get("Medium") or ""
            classification = " ".join((row.get("Classification") or "", row.get("Object Name") or ""))
            if row.get("Is Public Domain") == "True" and verified_watercolor(medium, classification):
                artists[row.get("Artist Display Name") or ""].append(int(row["Object ID"]))
    queues = list(artists.values())
    while queues:
        for queue in queues:
            yield queue.popleft()
        queues = [queue for queue in queues if queue]


def met_ids(client, csv_path=None):
    if MET_CATALOG.is_file():
        yield from (int(line) for line in MET_CATALOG.read_text(encoding="utf-8").splitlines() if line.strip())
    if csv_path:
        yield from csv_candidates(csv_path)
    for options in ({"medium": "Drawings|Paintings"}, {"departmentId": 9}):
        for offset in range(0, 1200, 100):
            page = client.json(f"{MET}/v1.1/search", q="watercolor", hasImages="true", **options,
                               limit=100, offset=offset)
            yield from (oid for oid in page.get("objectIDs") or () if positive_id(oid))
            if offset + 100 >= page["total"]:
                break


def met_candidates(client, excluded, csv_path=None):
    for source_id in met_ids(client, csv_path):
        if source_id in excluded:
            continue
        excluded.add(source_id)
        try:
            row = client.json(f"{MET}/v1/objects/{source_id}")
        except HTTPError as error:
            if error.code != 404:
                raise
            continue
        artwork = met_watercolor(row)
        if artwork:
            yield artwork, None
        else:
            flag("met", source_id, "Public-domain image or qualifying watercolor medium could not be confirmed.",
                 f"https://www.metmuseum.org/art/collection/search/{source_id}")


def snapshot(public_dir):
    with database() as db:
        rows = db.execute("""
            SELECT a.source, a.source_id, i.url, w.image_id IS NOT NULL AS batch
            FROM artwork_imports a JOIN images i ON i.id = a.image_id
            LEFT JOIN watercolor_batch w ON w.image_id = a.image_id
        """).fetchall()
        met_review = {int(row[0]) for row in db.execute("SELECT source_id FROM watercolor_review WHERE source='met'")}
        known_hashes = {row[0] for row in db.execute("SELECT image_fingerprint FROM image_embeddings")}
        gallery_urls = [row[0] for row in db.execute("SELECT url FROM images WHERE url LIKE '/photos/%'")]
    for url in gallery_urls:
        path = (public_dir / url.lstrip("/")).resolve()
        if path.is_relative_to(public_dir.resolve()) and path.is_file():
            known_hashes.add(sha256(path.read_bytes()).hexdigest())
    known = {(row["source"], row["source_id"]) for row in rows}
    missing = {(row["source"], row["source_id"]) for row in rows
               if row["batch"] and not (public_dir / row["url"].lstrip("/")).is_file()}
    return known - missing, missing, known_hashes, met_review


def counts():
    with database() as db:
        result = {"openbrush": 0, "met": 0}
        result.update(dict(db.execute("""
            SELECT a.source, COUNT(*) FROM watercolor_batch w JOIN artwork_imports a ON a.image_id=w.image_id
            GROUP BY a.source
        """)))
        return result


def import_watercolors(target, *, met_csv=None, openbrush_review=None, public_dir=PUBLIC_DIR, client=None):
    initialize()
    public_dir = Path(public_dir)
    result = counts()
    known, missing, hashes, met_review = snapshot(public_dir)
    if sum(result.values()) >= target and not missing:
        return result
    client = client or MuseumClient()
    reviews = load_reviews(openbrush_review)
    excluded = {source_id for source, source_id in known if source == "met"} | met_review
    batches = (("openbrush", openbrush_candidates(client, reviews)),
               ("met", met_candidates(client, excluded, met_csv)))
    for source, artworks in batches:
        try:
            for artwork, inline_image in artworks:
                key = (artwork.source, artwork.source_id)
                if key in known or (sum(result.values()) >= target and key not in missing):
                    continue
                try:
                    original = inline_image or client.read(artwork.preview_url, max_bytes=12_000_000)
                    image, shape = prepare_image(original)
                except HTTPError as error:
                    if error.code not in (404, 410):
                        raise
                    continue
                except (OSError, ValueError, Image.DecompressionBombError):
                    logger.warning("Could not decode preview for %s %s.", source, artwork.source_id)
                    continue
                if persist_artwork(artwork, image, shape, public_dir, hashes, watercolor=True):
                    missing.discard(key)
                    result = counts()
                    logger.info("%s %s · %s", source, artwork.source_id, artwork.title)
                elif key not in missing:
                    flag(source, artwork.source_id, "Artwork already exists by collection URL or image hash.", artwork.source_url)
                known.add(key)
                if sum(result.values()) >= target and not missing:
                    return result
        except (OSError, ValueError) as error:
            if source != "openbrush":
                raise
            logger.warning("OpenBrush assessment unavailable (%s). Continuing with The Met.", error)
    for source, _ in missing:
        result[source] -= 1
    if missing:
        logger.warning("%d previews are missing. Re-run with the same source options to repair them.", len(missing))
    return result


def review_summary():
    with database() as db:
        return dict(db.execute("SELECT source, COUNT(*) FROM watercolor_review GROUP BY source"))
