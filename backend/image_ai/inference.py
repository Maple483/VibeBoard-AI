from functools import lru_cache
from threading import Lock

inference_lock = Lock()


@lru_cache(maxsize=1)
def local_encoder():
    from .clip_encoder import CLIPEncoder

    return CLIPEncoder(local_files_only=True, include_tags=False)
