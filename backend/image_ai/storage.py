from .settings import MODEL_NAME, MODEL_REVISION, TAG_SET_ID
from .vectors import normalize_vectors


def write_embedding(db, image_id, fingerprint, vector, tags):
    db.execute("""
        INSERT INTO image_embeddings (image_id, model_name, model_revision, image_fingerprint, tag_set_id, vector)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(image_id) DO UPDATE SET
            model_name = excluded.model_name, model_revision = excluded.model_revision,
            image_fingerprint = excluded.image_fingerprint, tag_set_id = excluded.tag_set_id, vector = excluded.vector
    """, (image_id, MODEL_NAME, MODEL_REVISION, fingerprint, TAG_SET_ID, normalize_vectors(vector).tobytes()))
    db.execute("DELETE FROM image_ai_tags WHERE image_id = ?", (image_id,))
    db.executemany("INSERT INTO image_ai_tags VALUES (?, ?, ?)",
                   [(image_id, tag, score) for tag, score in tags])
    db.execute("UPDATE community_artworks SET embedding_status = 'ready' WHERE image_id = ?", (image_id,))
