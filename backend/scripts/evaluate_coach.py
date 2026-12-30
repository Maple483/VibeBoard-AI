"""Small, deterministic retrieval smoke evaluation against curated expectations."""
import sqlite3

from ..coach.retrieval import rank

CASES = [
    ("Which pencil grades should I use for dark shadows?", "Sketching", "graphite-value"),
    ("How can I blend a smooth gradient without smudging?", "Sketching", "graphite-blending"),
    ("How do I use cross-hatching in a portrait?", "Line Art", "getty-hatching"),
    ("How do I vary outline thickness and line weight?", "Line Art", "line-weight"),
    ("How do I set the vanishing point in a room?", "Architectural Drawing", "one-point"),
    ("How can I draw a building corner using two vanishing points?", "Architectural Drawing", "two-point"),
    ("How do I align openings in elevations and plans?", "Architectural Drawing", "elevation"),
    ("How can I match this particular shade from an RGB swatch?", "Sketching", "shade"),
]


def main():
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        ranks = []
        for question, style, expected in CASES:
            found = [item["document_id"] for item in rank(db, question, styles=(style,))]
            position = found.index(expected) + 1 if expected in found else 0
            ranks.append(position)
            print(f"{expected:20} rank={position or '-'}  {question}")
    print(f"n={len(ranks)} Recall@1={sum(r == 1 for r in ranks) / len(ranks):.3f} "
          f"Recall@3={sum(r > 0 for r in ranks) / len(ranks):.3f} "
          f"MRR@3={sum(1 / r for r in ranks if r) / len(ranks):.3f}")


if __name__ == "__main__":
    main()
