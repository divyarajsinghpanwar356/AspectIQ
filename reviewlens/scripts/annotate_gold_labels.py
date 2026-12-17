"""
Simple interactive CLI helper for human annotation of reviews into `gold_labels.csv`.

Allows a student team to quickly review stored reviews and record aspect-sentiment
annotations (`review_id,aspect,sentiment`) for evaluation.

Usage:
    python scripts/annotate_gold_labels.py --limit 30
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
GOLD_CSV = BACKEND_DIR / "data" / "gold_labels.csv"
sys.path.insert(0, str(BACKEND_DIR))

from app.database import SessionLocal, init_db  # noqa: E402
from app.models import Review  # noqa: E402
from app.services.prompts import CANONICAL_ASPECTS, normalize_aspect_name  # noqa: E402


SENTIMENT_SHORTCUTS = {
    "p": "Positive",
    "positive": "Positive",
    "n": "Negative",
    "negative": "Negative",
    "m": "Mixed",
    "mixed": "Mixed",
}


def main() -> None:
    """Interactively annotate reviews and append labels to gold_labels.csv."""
    parser = argparse.ArgumentParser(description="Annotate reviews into gold_labels.csv")
    parser.add_argument("--limit", type=int, default=20, help="Number of reviews to inspect")
    args = parser.parse_args()

    init_db()
    db = SessionLocal()
    try:
        already_labeled: set[int] = set()
        if GOLD_CSV.exists():
            with GOLD_CSV.open("r", encoding="utf-8", newline="") as handle:
                for row in csv.DictReader(handle):
                    if row.get("review_id", "").isdigit():
                        already_labeled.add(int(row["review_id"]))

        reviews = (
            db.query(Review)
            .order_by(Review.id.asc())
            .limit(args.limit * 3)
            .all()
        )
        candidates = [r for r in reviews if r.id not in already_labeled][: args.limit]
        if not candidates:
            print("No unlabeled reviews found in the database. Upload or seed reviews first.")
            return

        GOLD_CSV.parent.mkdir(parents=True, exist_ok=True)
        write_header = not GOLD_CSV.exists()
        with GOLD_CSV.open("a", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            if write_header:
                writer.writerow(["review_id", "aspect", "sentiment"])

            print("Canonical aspects:", ", ".join(CANONICAL_ASPECTS))
            print("Sentiments: [p]ositive, [n]egative, [m]ixed. Press Enter on aspect to move to next review; 'q' to quit.\n")

            for rev in candidates:
                print(f"--- Review #{rev.id} (Product ID: {rev.product_id}) ---")
                print(rev.clean_text)
                while True:
                    asp_in = input("Aspect (blank=next review, q=quit): ").strip()
                    if asp_in.lower() == "q":
                        print(f"Saved annotations to {GOLD_CSV}")
                        return
                    if not asp_in:
                        break
                    sent_in = input("Sentiment (p/n/m): ").strip().lower()
                    sentiment = SENTIMENT_SHORTCUTS.get(sent_in)
                    if not sentiment:
                        print("Invalid sentiment. Enter p, n, or m.")
                        continue
                    aspect = normalize_aspect_name(asp_in)
                    writer.writerow([rev.id, aspect, sentiment])
                    handle.flush()
                    print(f"  Recorded: ({rev.id}, {aspect}, {sentiment})")
    finally:
        db.close()


if __name__ == "__main__":
    main()
