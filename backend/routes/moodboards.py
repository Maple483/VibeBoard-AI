import json
from collections import defaultdict

from fastapi import APIRouter, HTTPException, Response

from ..database import database
from ..identity import current_user_id
from ..recommendations.catalog import read_embeddings
from ..recommendations.moodboards import suggest_boards
from ..recommendations.events import record_event
from ..schemas import MoodboardCreate
from .image_ai import ImageId
from .images import IMAGE_SELECT, image_data, require_image

router = APIRouter(prefix="/moodboards")


def require_board(db, board_id):
    row = db.execute("SELECT id, name FROM moodboards WHERE id = ? AND user_id = ?",
                     (board_id, current_user_id())).fetchone()
    if row is None:
        raise HTTPException(404, "Moodboard not found.")
    return dict(row)


def read_boards(db, image_id=None):
    rows = db.execute("""
        SELECT b.id, b.name, COUNT(m.image_id) AS image_count, (
            SELECT i.url FROM moodboard_images m2 JOIN images i ON i.id = m2.image_id
            WHERE m2.moodboard_id = b.id ORDER BY m2.rowid DESC LIMIT 1
        ) AS cover_url, EXISTS (
            SELECT 1 FROM moodboard_images saved WHERE saved.moodboard_id = b.id AND saved.image_id = ?
        ) AS already_saved
        FROM moodboards b LEFT JOIN moodboard_images m ON m.moodboard_id = b.id
        WHERE b.user_id = ? GROUP BY b.id ORDER BY b.id DESC
    """, (image_id, current_user_id()))
    boards = [dict(row) for row in rows]
    for board in boards:
        saved = board.pop("already_saved")
        if image_id is not None:
            board["already_saved"] = bool(saved)
    return boards


@router.get("")
def list_boards():
    with database() as db:
        return read_boards(db)


@router.get("/suggestions/{image_id}")
def board_suggestions(image_id: ImageId, response: Response):
    response.headers["Cache-Control"] = "no-store"
    with database() as db:
        db.execute("BEGIN")
        row = db.execute(IMAGE_SELECT + " WHERE i.id = ?", (current_user_id(), image_id)).fetchone()
        if row is None:
            raise HTTPException(404, "Image not found.")
        artwork = image_data(row)
        boards = read_boards(db, image_id)
        members = defaultdict(list)
        for member in db.execute("""
            SELECT m.moodboard_id, i.id, i.styles, i.subjects
            FROM moodboard_images m JOIN images i ON i.id = m.image_id
            JOIN moodboards b ON b.id = m.moodboard_id
            WHERE b.user_id = ?
        """, (current_user_id(),)):
            members[member["moodboard_id"]].append({
                "id": member["id"], "styles": json.loads(member["styles"]), "subjects": json.loads(member["subjects"]),
            })
        embeddings = read_embeddings(db) if members else {}
    return {"boards": boards, "suggested": suggest_boards(artwork, boards, members, embeddings)}


@router.post("", status_code=201)
def create_board(board: MoodboardCreate):
    with database() as db:
        result = db.execute("INSERT INTO moodboards (user_id, name) VALUES (?, ?)",
                            (current_user_id(), board.name))
        return {"id": result.lastrowid, "name": board.name, "image_count": 0, "cover_url": None}


@router.get("/{board_id}")
def get_board(board_id: int):
    with database() as db:
        board = require_board(db, board_id)
        rows = db.execute(IMAGE_SELECT + """
            JOIN moodboard_images m ON m.image_id = i.id
            WHERE m.moodboard_id = ? ORDER BY m.rowid DESC
        """, (current_user_id(), board_id)).fetchall()
    return {**board, "images": [image_data(row) for row in rows]}


@router.put("/{board_id}/images/{image_id}")
def save_image(board_id: int, image_id: int):
    with database() as db:
        require_board(db, board_id)
        require_image(db, image_id)
        result = db.execute("INSERT OR IGNORE INTO moodboard_images VALUES (?, ?)", (board_id, image_id))
        if result.rowcount:
            record_event(db, current_user_id(), image_id, "save")
    return {"saved": True}


@router.delete("/{board_id}/images/{image_id}")
def remove_image(board_id: int, image_id: int):
    with database() as db:
        require_board(db, board_id)
        db.execute("DELETE FROM moodboard_images WHERE moodboard_id = ? AND image_id = ?",
                   (board_id, image_id))
    return {"saved": False}
