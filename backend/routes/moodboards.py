from fastapi import APIRouter, HTTPException

from ..database import DEMO_USER, database
from ..recommendations.events import record_event
from ..schemas import MoodboardCreate
from .images import IMAGE_SELECT, image_data, require_image

router = APIRouter(prefix="/moodboards")


def require_board(db, board_id):
    row = db.execute("SELECT id, name FROM moodboards WHERE id = ? AND user_id = ?",
                     (board_id, DEMO_USER)).fetchone()
    if row is None:
        raise HTTPException(404, "Moodboard not found.")
    return dict(row)


@router.get("")
def list_boards():
    with database() as db:
        rows = db.execute("""
            SELECT b.id, b.name, COUNT(m.image_id) AS image_count, (
                SELECT i.url FROM moodboard_images m2 JOIN images i ON i.id = m2.image_id
                WHERE m2.moodboard_id = b.id ORDER BY m2.rowid DESC LIMIT 1
            ) AS cover_url
            FROM moodboards b LEFT JOIN moodboard_images m ON m.moodboard_id = b.id
            WHERE b.user_id = ? GROUP BY b.id ORDER BY b.id DESC
        """, (DEMO_USER,)).fetchall()
    return [dict(row) for row in rows]


@router.post("", status_code=201)
def create_board(board: MoodboardCreate):
    with database() as db:
        result = db.execute("INSERT INTO moodboards (user_id, name) VALUES (?, ?)",
                            (DEMO_USER, board.name))
        return {"id": result.lastrowid, "name": board.name, "image_count": 0, "cover_url": None}


@router.get("/{board_id}")
def get_board(board_id: int):
    with database() as db:
        board = require_board(db, board_id)
        rows = db.execute(IMAGE_SELECT + """
            JOIN moodboard_images m ON m.image_id = i.id
            WHERE m.moodboard_id = ? ORDER BY m.rowid DESC
        """, (DEMO_USER, board_id)).fetchall()
    return {**board, "images": [image_data(row) for row in rows]}


@router.put("/{board_id}/images/{image_id}")
def save_image(board_id: int, image_id: int):
    with database() as db:
        require_board(db, board_id)
        require_image(db, image_id)
        result = db.execute("INSERT OR IGNORE INTO moodboard_images VALUES (?, ?)", (board_id, image_id))
        if result.rowcount:
            record_event(db, DEMO_USER, image_id, "save")
    return {"saved": True}


@router.delete("/{board_id}/images/{image_id}")
def remove_image(board_id: int, image_id: int):
    with database() as db:
        require_board(db, board_id)
        db.execute("DELETE FROM moodboard_images WHERE moodboard_id = ? AND image_id = ?",
                   (board_id, image_id))
    return {"saved": False}
