import argparse
import logging

from ..artwork.watercolors import import_watercolors, review_summary
from .generate_embeddings import generate_embeddings


def main():
    parser = argparse.ArgumentParser(description="Import reviewed OpenBrush and verified Met watercolors.")
    parser.add_argument("--limit", type=int, default=100, help="Target number in the local watercolor batch.")
    parser.add_argument("--met-csv", help="Optional local Met Open Access CSV for candidate discovery.")
    parser.add_argument("--openbrush-review", help="Optional JSON list of manually matched OpenBrush and Met records.")
    parser.add_argument("--embed", action="store_true", help="Generate CLIP embeddings for watercolor batch images.")
    args = parser.parse_args()
    if not 1 <= args.limit <= 500:
        parser.error("--limit must be between 1 and 500")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        counts = import_watercolors(args.limit, met_csv=args.met_csv, openbrush_review=args.openbrush_review)
        print(f"Verified batch: OpenBrush {counts['openbrush']}, The Met {counts['met']}.")
        print(f"Flagged candidates: {review_summary()}")
        failed = 0
        if args.embed:
            embedded = generate_embeddings(watercolor_only=True)
            failed = embedded["failed"]
            print(f"CLIP: {embedded['updated']} updated, {embedded['skipped']} current, {failed} failed.")
    except (RuntimeError, ImportError, OSError, KeyError, ValueError) as error:
        parser.exit(1, f"Import stopped: {error}. Run the same command to resume.\n")
    return int(sum(counts.values()) < args.limit or failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
