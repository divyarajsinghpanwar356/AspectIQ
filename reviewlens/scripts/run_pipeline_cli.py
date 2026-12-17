"""
Run the full ReviewLens pipeline from the terminal (offline/mock or real LLM).

Steps:
1. Initializes the SQLite/configured database.
2. Creates the 3 sample smartphone products (if not already seeded).
3. Uploads and preprocesses CSV files from `backend/data/`.
4. Runs concurrent LLM aspect-sentiment extraction.
5. Prints aspect-level summaries and comparative winners.
6. Runs evaluation against `backend/data/gold_labels.csv` and VADER baseline.

Usage:
    python scripts/run_pipeline_cli.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = BACKEND_DIR / "data"
sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.database import SessionLocal, init_db  # noqa: E402
from app.models import AnalysisRun, Product, Review  # noqa: E402
from app.services.aggregator import build_product_insights, compare_products  # noqa: E402
from app.services.evaluator import run_evaluation  # noqa: E402
from app.services.extractor import process_product_reviews  # noqa: E402
from app.services.preprocessing import preprocess_reviews_batch  # noqa: E402


PRODUCTS_TO_SEED = [
    ("NovaCam X1", "Smartphone", DATA_DIR / "phone_a_novacam_x1.csv"),
    ("VoltMax Pro", "Smartphone", DATA_DIR / "phone_b_voltmax_pro.csv"),
    ("ValueCore 5G", "Smartphone", DATA_DIR / "phone_c_valuecore_5g.csv"),
]


async def main() -> None:
    """Execute the full end-to-end ReviewLens pipeline from CLI."""
    settings = get_settings()
    init_db()
    db = SessionLocal()
    product_ids: list[int] = []

    try:
        print(f"Running ReviewLens CLI pipeline with provider={settings.llm_provider} ({settings.active_model_name})")

        for name, category, csv_path in PRODUCTS_TO_SEED:
            if not csv_path.exists():
                raise FileNotFoundError(
                    f"Missing {csv_path}. Run `python scripts/generate_sample_data.py` first."
                )

            product = db.query(Product).filter(Product.name == name).first()
            if not product:
                product = Product(name=name, category=category)
                db.add(product)
                db.commit()
                db.refresh(product)
            product_ids.append(product.id)

            existing_clean = {
                r[0]
                for r in db.query(Review.clean_text)
                .filter(Review.product_id == product.id)
                .all()
            }
            df = pd.read_csv(csv_path)
            df.columns = [str(c).strip().lower() for c in df.columns]
            rows = df.where(pd.notnull(df), None).to_dict(orient="records")
            cleaned, report = preprocess_reviews_batch(rows, existing_clean_texts=existing_clean)

            for rec in cleaned:
                db.add(
                    Review(
                        product_id=product.id,
                        raw_text=rec.raw_text,
                        clean_text=rec.clean_text,
                        rating=rec.rating,
                        source=rec.source,
                        processed=False,
                    )
                )
            db.commit()
            print(
                f"[{name}] Loaded {report.kept} new clean reviews "
                f"(raw={report.total_rows}, short_removed={report.removed_empty_or_short}, "
                f"dups_removed={report.removed_duplicates})"
            )

            pending_count = (
                db.query(Review)
                .filter(Review.product_id == product.id, Review.processed.is_(False))
                .count()
            )
            if pending_count > 0:
                run = AnalysisRun(
                    product_id=product.id,
                    provider=settings.llm_provider,
                    model=settings.active_model_name,
                    total_reviews=pending_count,
                    status="pending",
                )
                db.add(run)
                db.commit()
                db.refresh(run)

                await process_product_reviews(
                    product_id=product.id,
                    run_id=run.id,
                    settings=settings,
                    db_session_factory=SessionLocal,
                )
                db.refresh(run)
                print(
                    f"[{name}] Extracted {run.processed_reviews} reviews in {run.latency_seconds}s "
                    f"(tokens={run.total_tokens}, cost=${run.estimated_cost_usd:.4f})"
                )

            insights = build_product_insights(db, product.id)
            if insights:
                print(
                    f"  -> Aspects found: {insights.aspects_found} | "
                    f"Best: {insights.best_aspect} | Worst: {insights.worst_aspect}"
                )

        comparison = compare_products(db, product_ids)
        print("\n--- Multi-Product Comparison Winners ---")
        for row in comparison.rows:
            print(f"  {row.aspect:<18} -> Winner: {row.winner_product_name}")

        gold_csv = DATA_DIR / "gold_labels.csv"
        if gold_csv.exists():
            report = await run_evaluation(db, settings, gold_csv_path=gold_csv)
            print("\n--- Evaluation Report ---")
            print(
                f"  LLM Agreement: {report.llm_metrics.accuracy_pct}% "
                f"(Macro-F1: {report.llm_metrics.macro_f1}, "
                f"Target >=85%: {'PASS' if report.meets_target_85 else 'FAIL'})"
            )
            print(
                f"  VADER Baseline: {report.vader_metrics.accuracy_pct}% "
                f"(Macro-F1: {report.vader_metrics.macro_f1})"
            )
            print(f"  Accuracy Gain over VADER: +{report.accuracy_gain_pct}%")
    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
