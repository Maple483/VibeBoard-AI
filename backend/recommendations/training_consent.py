from .events import read_history

TRAINING_POLICY = "community-consent-v1"


def training_scope(db):
    artwork_ids = {row["id"] for row in db.execute("""
        SELECT i.id FROM images i LEFT JOIN community_artworks c ON c.image_id = i.id
        WHERE (c.image_id IS NULL AND i.license IN ('CC0 1.0', 'Public domain'))
           OR (c.sharing_confirmed = 1 AND c.allow_training = 1)
    """)}
    users = tuple(row["user_id"] for row in db.execute(
        "SELECT user_id FROM training_interaction_consents ORDER BY user_id"
    ))
    return artwork_ids, users


def eligible_history(db, artwork_ids, users):
    return [([event for event in read_history(db, user_id, 0, float("inf"))
              if event.image_id in artwork_ids], None)
            for user_id in users]
