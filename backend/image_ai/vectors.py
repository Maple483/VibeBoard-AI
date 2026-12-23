import numpy as np

from .settings import EMBEDDING_DIM

VECTOR_DTYPE = np.dtype("<f4")


def normalize_vectors(vectors):
    vectors = np.asarray(vectors, dtype=VECTOR_DTYPE)
    if vectors.ndim not in (1, 2) or vectors.shape[-1] != EMBEDDING_DIM:
        raise ValueError(f"Expected {EMBEDDING_DIM} embedding dimensions.")
    lengths = np.linalg.norm(vectors, axis=-1, keepdims=True)
    if not np.all(np.isfinite(lengths) & (lengths > 0)):
        raise ValueError("Embeddings must have a finite, non-zero magnitude.")
    return vectors / lengths


def decode_vector(blob):
    return np.frombuffer(blob, dtype=VECTOR_DTYPE, count=EMBEDDING_DIM)


def cosine_scores(vectors, query):
    # All vectors are normalized before storage.
    return np.clip(vectors @ query, -1.0, 1.0)
