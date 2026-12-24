from ..image_ai.settings import MODEL_NAME, MODEL_REVISION
from ..image_ai.vectors import decode_vector


def read_embeddings(db):
    return {
        row["image_id"]: decode_vector(row["vector"])
        for row in db.execute("""
            SELECT image_id, vector FROM image_embeddings
            WHERE model_name = ? AND model_revision = ?
        """, (MODEL_NAME, MODEL_REVISION))
    }
