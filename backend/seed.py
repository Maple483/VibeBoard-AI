import json
from pathlib import Path

CATEGORIES = ("Fashion", "Space", "Nature", "Cyberpunk", "Luxury Interiors", "Cozy Cafés")


def seed_images(db):
    gallery = json.loads(Path(__file__).with_name("gallery.json").read_text(encoding="utf-8"))
    rows = [
        (photo_id, title, category, f"/photos/{photo_id}.jpg", "Pexels",
         f"https://www.pexels.com/photo/{photo_id}/", (0, 1, 2, 0, 2, 1, 1)[index % 7], index)
        for index, (photo_id, title, category) in enumerate(gallery)
    ]
    db.executemany("""
        INSERT INTO images (id, title, category, url, attribution, source_url, shape, position)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            title = excluded.title, category = excluded.category, url = excluded.url,
            attribution = excluded.attribution, source_url = excluded.source_url,
            shape = excluded.shape, position = excluded.position
    """, rows)
