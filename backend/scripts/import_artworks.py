import argparse
import logging

from ..artwork.importer import import_artworks
from ..artwork.sources import SOURCES


def main():
    parser = argparse.ArgumentParser(description="Import verified public-domain artwork into the local gallery.")
    parser.add_argument("--source", choices=SOURCES, default="met")
    parser.add_argument("--limit", type=int, default=200, help="Target number of stored artworks from this museum.")
    parser.add_argument("--query", help="Optional single search subject instead of the mixed starter subjects.")
    parser.add_argument("--embed", action="store_true", help="Generate CLIP vectors for imported artwork after fetching.")
    args = parser.parse_args()
    if not 1 <= args.limit <= 500:
        parser.error("--limit must be between 1 and 500")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        count = import_artworks(args.source, args.limit, args.query)
        print(f"Stored {count} public-domain artworks from {args.source}.")
        if args.embed:
            from .generate_embeddings import generate_embeddings

            counts = generate_embeddings(imported_source=args.source)
            print(f"CLIP · Updated {counts['updated']} · Skipped {counts['skipped']} · Failed {counts['failed']}")
            return int(counts["failed"] > 0 or count < args.limit)
    except (OSError, ValueError, KeyError, ImportError, RuntimeError) as error:
        parser.exit(1, f"Import stopped: {error}. Re-run the same command to resume.\n")
    return int(count < args.limit)


if __name__ == "__main__":
    raise SystemExit(main())
