import json
from pathlib import Path

CATEGORIES = ("Fashion", "Space", "Nature", "Cyberpunk", "Luxury Interiors", "Cozy Cafés")


def seed_images(db):
    gallery = json.loads(Path(__file__).with_name("gallery.json").read_text(encoding="utf-8"))
    rows = []
    for index, entry in enumerate(gallery):
        if isinstance(entry, list):
            photo_id, title, category = entry
            entry = {
                "id": photo_id, "title": title, "category": category, "medium": "Photography",
                "url": f"/photos/{photo_id}.jpg", "attribution": "Pexels",
                "source_url": f"https://www.pexels.com/photo/{photo_id}/",
            }
        rows.append((
            entry["id"], entry["title"], entry["category"], entry["url"], entry["attribution"],
            entry["source_url"], (0, 1, 2, 0, 2, 1, 1)[index % 7], index, entry["medium"],
        ))
    db.executemany("""
        INSERT INTO images (id, title, category, url, attribution, source_url, shape, position, medium)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            title = excluded.title, category = excluded.category, url = excluded.url,
            attribution = excluded.attribution, source_url = excluded.source_url,
            shape = excluded.shape, position = excluded.position, medium = excluded.medium
    """, rows)
