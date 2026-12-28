def local_image_bytes(url, public_dir):
    if not url.startswith("/") or url.startswith("//"):
        raise ValueError("Expected a local gallery URL.")
    root = public_dir.resolve()
    path = (root / url.removeprefix("/")).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Image path is outside the gallery.")
    return path.read_bytes()
