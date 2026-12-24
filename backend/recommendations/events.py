from dataclasses import dataclass
from time import time

IMPRESSION_COOLDOWN = 30 * 60


@dataclass(frozen=True)
class Event:
    image_id: int
    kind: str
    occurred_at: float


def record_event(db, user_id, image_id, kind, event_key=None):
    now = time()
    result = db.execute("""
        INSERT INTO interaction_events (user_id, image_id, kind, occurred_at, event_key)
        SELECT ?, ?, ?, ?, ?
        WHERE ? <> 'impression' OR NOT EXISTS (
            SELECT 1 FROM interaction_events
            WHERE user_id = ? AND image_id = ? AND kind = 'impression' AND occurred_at > ?
        )
        ON CONFLICT(user_id, event_key) DO NOTHING
    """, (user_id, image_id, kind, now, event_key, kind, user_id, image_id, now - IMPRESSION_COOLDOWN))
    return result.rowcount == 1


def read_history(db, user_id, since, until):
    return [Event(*row) for row in db.execute("""
        SELECT image_id, kind, occurred_at FROM interaction_events
        WHERE user_id = ? AND occurred_at BETWEEN ? AND ?
        ORDER BY occurred_at, id
    """, (user_id, since, until))]
