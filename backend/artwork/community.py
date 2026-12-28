import json
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from secrets import randbits
from typing import Annotated
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator

from PIL import Image

from ..database import database
from ..image_ai.storage import write_embedding
from .metadata import ART_STYLES, SUBJECTS, combine, concepts
from .uploads import MAX_IMAGE_BYTES, encode_artwork, read_artwork

LICENSES = ("All rights reserved (display permission)", "CC BY 4.0", "CC BY-SA 4.0", "CC0 1.0")
MAX_BASE64 = 4 * ((MAX_IMAGE_BYTES + 2) // 3)
MAX_PUBLISH_BYTES = MAX_BASE64 + 24 * 1024
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]


class Suggestions(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field("", max_length=120)
    style: str = Field("", max_length=80)
    subject: str = Field("", max_length=100)
    medium: str = Field("", max_length=100)
    tags: list[Tag] = Field(default_factory=list, max_length=12)


class ArtworkMetadata(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    title: str = Field(min_length=1, max_length=120)
    style: str = Field(min_length=1, max_length=80)
    subject: str = Field(min_length=1, max_length=100)
    medium: str = Field("", max_length=100)
    description: str = Field("", max_length=1200)
    tags: list[Tag] = Field(default_factory=list, max_length=12)
    artist: str = Field(min_length=1, max_length=80)
    license: str = Field(min_length=1, max_length=80)
    sharing_confirmed: StrictBool
    allow_training: StrictBool = False

    @field_validator("style")
    @classmethod
    def known_style(cls, value):
        if value not in ART_STYLES:
            raise ValueError("Choose one of the available art styles.")
        return value

    @field_validator("license")
    @classmethod
    def known_license(cls, value):
        if value not in LICENSES:
            raise ValueError("Choose one of the available licenses.")
        return value

    @field_validator("sharing_confirmed")
    @classmethod
    def confirm_sharing(cls, value):
        if not value:
            raise ValueError("Confirm that you own the artwork or have permission to publish it.")
        return value


class Publication(BaseModel):
    model_config = ConfigDict(extra="forbid")
    metadata: ArtworkMetadata
    image_base64: str = Field(min_length=1, max_length=MAX_BASE64)
    mime: str = Field(min_length=1, max_length=60)
    ai_suggestions: Suggestions | None = None


def metadata_values(metadata):
    subjects = combine(concepts(metadata.subject, SUBJECTS), (metadata.subject,))
    categories = {
        "fashion": "Fashion", "architecture": "Architecture", "portrait": "Portraits",
        "night sky": "Space", "interior": "Luxury Interiors", "coffee": "Cozy Caf?s",
        "still life": "Still Life",
    }
    nature = {"mountain landscape", "forest", "lake", "waterfall", "river", "flowers", "seascape", "landscape"}
    category = next((categories[subject] for subject in subjects if subject in categories),
                    "Nature" if nature.intersection(subjects) else "Fine Art")
    if metadata.style in ("Architectural Drawing", "Fashion"):
        category = "Architecture" if metadata.style == "Architectural Drawing" else "Fashion"
    return (metadata.title, category, metadata.medium, metadata.artist, metadata.artist, metadata.license,
            json.dumps([metadata.style]), json.dumps(subjects, ensure_ascii=False),
            json.dumps(combine(metadata.tags), ensure_ascii=False))


def publish_artwork(owner_id, publication, image_data):
    artwork = read_artwork(image_data, publication.mime)
    width, height = artwork.size
    buffer = BytesIO()
    # Re-encode oriented pixels without the original filename, EXIF or location metadata.
    artwork.save(buffer, "JPEG", quality=92, optimize=True)
    content = buffer.getvalue()
    with Image.open(BytesIO(content)) as rgb:
        encoded = encode_artwork(rgb)
    key = uuid4().hex
    now = datetime.now(timezone.utc).isoformat()
    shape = 1 if height > width * 1.2 else 2 if width > height * 1.2 else 0
    metadata = publication.metadata
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        # Avoid reusing identifiers after deletion and keep IDs exactly representable in the frontend.
        image_id = (1 << 48) + randbits(48)
        while db.execute("SELECT 1 FROM images WHERE id = ?", (image_id,)).fetchone():
            image_id = (1 << 48) + randbits(48)
        db.execute("""
            INSERT INTO images (id, title, category, medium, artist, attribution, license, styles,
                                subjects, tags, url, source_url, shape, position)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', ?,
                   (SELECT COALESCE(MAX(position), -1) + 1 FROM images))
        """, (image_id, *metadata_values(metadata), f"/api/community/media/{key}.jpg", shape))
        db.execute("""
            INSERT INTO community_artworks (image_id, owner_id, storage_key, image_bytes, subject, description,
                                            published_at, sharing_confirmed, ai_suggestions, allow_training, embedding_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, 'pending')
        """, (image_id, owner_id, key, content, metadata.subject, metadata.description, now,
              publication.ai_suggestions.model_dump_json() if publication.ai_suggestions else None,
              metadata.allow_training))
        if encoded is not None:
            write_embedding(db, image_id, sha256(content).hexdigest(), *encoded)
    return {"id": image_id, "style": metadata.style, "embedding_status": "ready" if encoded is not None else "pending"}


def require_owned(db, owner_id, image_id):
    if db.execute("SELECT 1 FROM community_artworks WHERE owner_id = ? AND image_id = ?",
                  (owner_id, image_id)).fetchone() is None:
        raise HTTPException(404, "Published artwork not found.")


def owned_artwork(db, owner_id):
    rows = db.execute("""
        SELECT i.id, i.title, i.styles, c.subject, i.medium, c.description, i.tags, i.artist, i.license, i.url,
               c.published_at, c.sharing_confirmed, c.allow_training, c.embedding_status
        FROM community_artworks c JOIN images i ON i.id = c.image_id
        WHERE c.owner_id = ? ORDER BY c.published_at DESC, i.id DESC
    """, (owner_id,))
    artworks = []
    for row in rows:
        artwork = dict(row)
        artwork["style"] = json.loads(artwork.pop("styles"))[0]
        artwork["tags"] = json.loads(artwork["tags"])
        for flag in ("allow_training", "sharing_confirmed"):
            artwork[flag] = bool(artwork[flag])
        artworks.append(artwork)
    return artworks


def update_artwork(owner_id, image_id, metadata):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        require_owned(db, owner_id, image_id)
        db.execute("""
            UPDATE images SET title=?, category=?, medium=?, artist=?, attribution=?, license=?,
                              styles=?, subjects=?, tags=? WHERE id=?
        """, (*metadata_values(metadata), image_id))
        db.execute("UPDATE community_artworks SET subject=?, description=?, allow_training=? WHERE image_id=?",
                   (metadata.subject, metadata.description, metadata.allow_training, image_id))


def delete_artwork(owner_id, image_id):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        require_owned(db, owner_id, image_id)
        db.execute("DELETE FROM moodboard_images WHERE image_id=?", (image_id,))
        db.execute("DELETE FROM likes WHERE image_id=?", (image_id,))
        db.execute("DELETE FROM interaction_events WHERE image_id=?", (image_id,))
        db.execute("DELETE FROM images WHERE id=?", (image_id,))
