import argparse

from ..coach.ingest import ingest
from ..database import database


def main():
    parser = argparse.ArgumentParser(description="Index the licensed Art Coach guides in SQLite.")
    parser.add_argument("--semantic", action="store_true", help="Download and index the optional MiniLM text model.")
    parser.add_argument("--force", action="store_true", help="Rebuild the existing coach index.")
    args = parser.parse_args()
    with database() as db:
        count = ingest(db, semantic=args.semantic, force=args.force)
    print(f"Coach index contains {count} guide sections.")


if __name__ == "__main__":
    main()
