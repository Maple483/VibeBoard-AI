import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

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
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                onboarded INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS images (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                url TEXT NOT NULL,
                attribution TEXT NOT NULL,
                source_url TEXT NOT NULL,
                shape INTEGER NOT NULL,
                position INTEGER NOT NULL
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
        """)
        db.execute("INSERT OR IGNORE INTO users (id, name) VALUES (?, ?)", (DEMO_USER, "Demo"))
        seed_images(db)
