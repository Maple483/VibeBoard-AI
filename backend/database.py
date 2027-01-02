import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from .artwork.metadata import gallery_metadata
from .image_ai.settings import EMBEDDING_DIM
from .seed import seed_images

DEMO_USER = 1
DB_PATH = Path(os.environ.get("VIBEBOARD_DB", Path(__file__).parent / "vibeboard.sqlite3"))


@contextmanager
def database():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    with database() as db:
        db.executescript(f"""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                onboarded INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS browser_profiles (
                user_id INTEGER PRIMARY KEY REFERENCES users(id),
                token_hash TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                url TEXT NOT NULL,
                attribution TEXT NOT NULL,
                source_url TEXT NOT NULL,
                shape INTEGER NOT NULL,
                position INTEGER NOT NULL,
                medium TEXT NOT NULL DEFAULT 'Photography'
            );
            CREATE TABLE IF NOT EXISTS training_interaction_consents (
                user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
                opted_in_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS community_artworks (
                image_id INTEGER PRIMARY KEY REFERENCES images(id) ON DELETE CASCADE,
                owner_id INTEGER NOT NULL REFERENCES users(id),
                storage_key TEXT NOT NULL UNIQUE,
                image_bytes BLOB NOT NULL,
                subject TEXT NOT NULL,
                description TEXT NOT NULL,
                published_at TEXT NOT NULL,
                sharing_confirmed INTEGER NOT NULL CHECK (sharing_confirmed = 1),
                ai_suggestions TEXT,
                allow_training INTEGER NOT NULL DEFAULT 0 CHECK (allow_training IN (0, 1)),
                embedding_status TEXT NOT NULL CHECK (embedding_status IN ('pending', 'ready'))
            );
            CREATE INDEX IF NOT EXISTS community_by_owner ON community_artworks (owner_id, image_id);
            CREATE TABLE IF NOT EXISTS artwork_imports (
                source TEXT NOT NULL,
                source_id INTEGER NOT NULL,
                image_id INTEGER NOT NULL UNIQUE REFERENCES images(id) ON DELETE CASCADE,
                sha256 TEXT NOT NULL UNIQUE,
                PRIMARY KEY (source, source_id)
            );
            CREATE TABLE IF NOT EXISTS watercolor_batch (
                image_id INTEGER PRIMARY KEY REFERENCES images(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS watercolor_review (
                source TEXT NOT NULL,
                source_id TEXT NOT NULL,
                reason TEXT NOT NULL,
                locator TEXT NOT NULL,
                PRIMARY KEY (source, source_id)
            );
            CREATE TABLE IF NOT EXISTS style_interests (
                user_id INTEGER NOT NULL REFERENCES users(id),
                style TEXT NOT NULL,
                PRIMARY KEY (user_id, style)
            );
            CREATE TABLE IF NOT EXISTS interests (
                user_id INTEGER REFERENCES users(id),
                category TEXT NOT NULL,
                PRIMARY KEY (user_id, category)
            );
            CREATE TABLE IF NOT EXISTS likes (
                user_id INTEGER REFERENCES users(id),
                image_id INTEGER REFERENCES images(id),
                PRIMARY KEY (user_id, image_id)
            );
            CREATE INDEX IF NOT EXISTS likes_public_count ON likes (image_id, user_id);
            CREATE TABLE IF NOT EXISTS moodboards (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                name TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS moodboard_images (
                moodboard_id INTEGER REFERENCES moodboards(id),
                image_id INTEGER REFERENCES images(id),
                PRIMARY KEY (moodboard_id, image_id)
            );
            CREATE TABLE IF NOT EXISTS interaction_events (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id),
                image_id INTEGER NOT NULL REFERENCES images(id),
                kind TEXT NOT NULL CHECK (kind IN (
                    'impression', 'like', 'unlike', 'save', 'detail_view', 'similar_click', 'tutorial_click'
                )),
                occurred_at REAL NOT NULL,
                event_key TEXT,
                UNIQUE (user_id, event_key)
            );
            CREATE INDEX IF NOT EXISTS interaction_history ON interaction_events (user_id, occurred_at);
            CREATE INDEX IF NOT EXISTS interaction_image_history
                ON interaction_events (user_id, image_id, kind, occurred_at);
            CREATE TABLE IF NOT EXISTS image_embeddings (
                image_id INTEGER PRIMARY KEY REFERENCES images(id) ON DELETE CASCADE,
                model_name TEXT NOT NULL,
                model_revision TEXT NOT NULL,
                image_fingerprint TEXT NOT NULL,
                tag_set_id TEXT NOT NULL,
                vector BLOB NOT NULL CHECK (length(vector) = {EMBEDDING_DIM * 4})
            );
            CREATE TABLE IF NOT EXISTS image_ai_tags (
                image_id INTEGER NOT NULL REFERENCES image_embeddings(image_id) ON DELETE CASCADE,
                tag TEXT NOT NULL,
                score REAL NOT NULL CHECK (score BETWEEN -1 AND 1),
                PRIMARY KEY (image_id, tag)
            );
        """)
        # Serialize the migration and seed so concurrent startup or CLI runs can share the database.
        db.execute("BEGIN IMMEDIATE")
        community_columns = {row["name"] for row in db.execute("PRAGMA table_info(community_artworks)")}
        if "allow_training" not in community_columns:
            db.execute("ALTER TABLE community_artworks ADD COLUMN allow_training INTEGER NOT NULL DEFAULT 0 "
                       "CHECK (allow_training IN (0, 1))")
        columns = {row["name"] for row in db.execute("PRAGMA table_info(images)")}
        for name, default in (("medium", "Photography"), ("artist", ""), ("original_url", ""), ("license", "")):
            if name not in columns:
                db.execute(f"ALTER TABLE images ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'")
        for name in ("styles", "subjects", "tags"):
            if name not in columns:
                db.execute(f"ALTER TABLE images ADD COLUMN {name} TEXT NOT NULL DEFAULT '[]'")
        if "styles" not in columns:
            existing = db.execute("SELECT id, title, medium, category FROM images").fetchall()
            db.executemany(
                "UPDATE images SET styles=?, subjects=?, tags=? WHERE id=?",
                [(*gallery_metadata(row["title"], row["medium"], row["category"]), row["id"]) for row in existing],
            )
        db.execute("INSERT OR IGNORE INTO users (id, name) VALUES (?, ?)", (DEMO_USER, "Demo"))
        seed_images(db)
        db.execute("""
            UPDATE images SET styles = json_insert(styles, '$[#]', 'Sketching')
            WHERE EXISTS (SELECT 1 FROM json_each(styles) WHERE value = 'Pencil Sketch')
              AND NOT EXISTS (SELECT 1 FROM json_each(styles) WHERE value = 'Sketching')
        """)
