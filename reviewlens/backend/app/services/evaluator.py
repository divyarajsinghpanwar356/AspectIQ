"""
Evaluation engine comparing LLM aspect-sentiment extraction against
human-annotated gold labels and the VADER lexicon baseline.

Computes:
- Exact-match agreement %
- Per-class Precision, Recall, F1, and Macro-F1
- Confusion matrix
- Processing time & estimated cost per 1,000 reviews
"""

from __future__ import annotations

import csv
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AnalysisRun, AspectSentiment, EvaluationRun, GoldLabel, Review
from app.schemas import ClassMetrics, EvaluationReportResponse, ModelEvaluationMetrics
from app.services.baseline import classify_review_vader
from app.services.extractor import extract_single_review_with_retry
from app.services.llm_client import get_llm_client
from app.services.prompts import normalize_aspect_name


SENTIMENT_CLASSES = ["Positive", "Negative", "Mixed"]
CONFUSION_PRED_COLS = ["Positive", "Negative", "Mixed", "Not Mentioned"]


def compute_classification_metrics(
    method_name: str,
    y_true: list[str],
    y_pred: list[str],
    evaluated_reviews: int,
    time_per_1000_sec: float,
    cost_per_1000_usd: float,
) -> ModelEvaluationMetrics:
    """Compute accuracy %, per-class P/R/F1, macro-F1, and confusion matrix."""
    total = len(y_true)
    correct = sum(1 for t, p in zip(y_true, y_pred) if t == p)
    accuracy_pct = round((correct / total) * 100, 2) if total else 0.0

    # Initialize confusion matrix (rows = gold label, cols = predicted label)
    matrix: dict[str, dict[str, int]] = {
        gold_lbl: {pred_lbl: 0 for pred_lbl in CONFUSION_PRED_COLS}
        for gold_lbl in SENTIMENT_CLASSES
    }
    for t, p in zip(y_true, y_pred):
        if t in matrix:
            col = p if p in CONFUSION_PRED_COLS else "Not Mentioned"
            matrix[t][col] += 1

    class_metrics: list[ClassMetrics] = []
    f1_values: list[float] = []
    for label in SENTIMENT_CLASSES:
        tp = sum(1 for t, p in zip(y_true, y_pred) if t == label and p == label)
        fp = sum(1 for t, p in zip(y_true, y_pred) if t != label and p == label)
        fn = sum(1 for t, p in zip(y_true, y_pred) if t == label and p != label)
        support = sum(1 for t in y_true if t == label)

        precision = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
        recall = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
        f1 = (
            round((2 * precision * recall) / (precision + recall), 4)
            if (precision + recall)
            else 0.0
        )
        f1_values.append(f1)
        class_metrics.append(
            ClassMetrics(
                label=label,
                precision=precision,
                recall=recall,
                f1=f1,
                support=support,
            )
        )

    macro_f1 = round(sum(f1_values) / len(f1_values), 4) if f1_values else 0.0

    return ModelEvaluationMetrics(
        method_name=method_name,
        accuracy_pct=accuracy_pct,
        macro_f1=macro_f1,
        evaluated_pairs=total,
        evaluated_reviews=evaluated_reviews,
        class_metrics=class_metrics,
        confusion_matrix=matrix,
        time_per_1000_reviews_sec=round(time_per_1000_sec, 3),
        cost_per_1000_reviews_usd=round(cost_per_1000_usd, 4),
    )


def seed_gold_labels_from_csv(db: Session, csv_path: Path) -> int:
    """
    Load gold labels from CSV (`review_id,aspect,sentiment`) into `gold_labels`
    if the table is currently empty and matching review IDs exist.
    """
    if not csv_path.exists():
        return 0
    existing_count = db.query(GoldLabel).count()
    if existing_count > 0:
        return existing_count

    inserted = 0
    valid_review_ids = {r[0] for r in db.query(Review.id).all()}
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            try:
                rid = int(row["review_id"])
            except (KeyError, TypeError, ValueError):
                continue
            if rid not in valid_review_ids:
                continue
            aspect = normalize_aspect_name(row.get("aspect", ""))
            sentiment = (row.get("sentiment") or "").strip().title()
            if sentiment not in SENTIMENT_CLASSES:
                continue
            db.add(GoldLabel(review_id=rid, aspect=aspect, sentiment=sentiment))
            inserted += 1
    if inserted:
        db.commit()
    return inserted


async def run_evaluation(
    db: Session,
    settings: Settings,
    gold_csv_path: Path | None = None,
) -> EvaluationReportResponse:
    """
    Evaluate both the configured LLM pipeline and VADER baseline on gold_labels.

    If a gold-labeled review has not yet been analyzed in `aspect_sentiments`,
    we run extraction for that review on the fly so evaluation always completes.
    """
    if gold_csv_path is not None:
        seed_gold_labels_from_csv(db, gold_csv_path)

    gold_rows = db.query(GoldLabel).order_by(GoldLabel.id.asc()).all()
    if not gold_rows:
        raise ValueError(
            "No gold labels found in database. Upload or generate backend/data/gold_labels.csv first."
        )

    gold_review_ids = sorted({g.review_id for g in gold_rows})
    reviews_map: dict[int, Review] = {
        r.id: r for r in db.query(Review).filter(Review.id.in_(gold_review_ids)).all()
    }

    # Ensure every gold-labeled review has LLM aspect predictions
    existing_preds = (
        db.query(AspectSentiment)
        .filter(AspectSentiment.review_id.in_(gold_review_ids))
        .all()
    )
    preds_by_review_aspect: dict[tuple[int, str], str] = {
        (p.review_id, normalize_aspect_name(p.aspect)): p.sentiment for p in existing_preds
    }
    analyzed_rids = {p.review_id for p in existing_preds}

    missing_rids = [rid for rid in gold_review_ids if rid not in analyzed_rids and rid in reviews_map]
    measured_llm_seconds = 0.0
    measured_llm_cost = 0.0

    if missing_rids:
        client = get_llm_client(settings)
        t0 = time.perf_counter()
        for rid in missing_rids:
            rev = reviews_map[rid]
            try:
                output, _, _, cost = await extract_single_review_with_retry(
                    rev.clean_text, client, max_retries=max(1, settings.max_retries)
                )
                measured_llm_cost += cost
                for item in output.aspects:
                    norm_aspect = normalize_aspect_name(item.aspect)
                    preds_by_review_aspect[(rid, norm_aspect)] = item.sentiment
            except Exception:
                continue
        measured_llm_seconds = time.perf_counter() - t0

    # Derive LLM speed & cost per 1,000 reviews from recent AnalysisRuns (or current eval)
    runs = db.query(AnalysisRun).filter(AnalysisRun.processed_reviews > 0).all()
    if runs:
        total_proc = sum(r.processed_reviews for r in runs)
        total_sec = sum(r.latency_seconds for r in runs)
        total_cost = sum(r.estimated_cost_usd for r in runs)
        llm_time_per_1k = (total_sec / total_proc) * 1000 if total_proc else 0.0
        llm_cost_per_1k = (total_cost / total_proc) * 1000 if total_proc else 0.0
    elif missing_rids:
        llm_time_per_1k = (measured_llm_seconds / len(missing_rids)) * 1000
        llm_cost_per_1k = (measured_llm_cost / len(missing_rids)) * 1000
    else:
        # Measure quick single-pass timing on the gold reviews if pre-cached
        client = get_llm_client(settings)
        t0 = time.perf_counter()
        sample_reviews = [reviews_map[rid].clean_text for rid in gold_review_ids[:20] if rid in reviews_map]
        for text in sample_reviews:
            await client.extract_aspects(text)
        elapsed = time.perf_counter() - t0
        llm_time_per_1k = (elapsed / len(sample_reviews)) * 1000 if sample_reviews else 0.0
        llm_cost_per_1k = 0.0

    # Run VADER baseline once per unique review and measure elapsed time
    vader_start = time.perf_counter()
    vader_by_review: dict[int, str] = {}
    for rid in gold_review_ids:
        rev = reviews_map.get(rid)
        vader_by_review[rid] = classify_review_vader(rev.clean_text if rev else "")
    vader_elapsed = time.perf_counter() - vader_start
    vader_time_per_1k = (vader_elapsed / len(gold_review_ids)) * 1000 if gold_review_ids else 0.0

    y_true: list[str] = []
    y_pred_llm: list[str] = []
    y_pred_vader: list[str] = []

    for gold in gold_rows:
        if gold.review_id not in reviews_map:
            continue
        norm_aspect = normalize_aspect_name(gold.aspect)
        y_true.append(gold.sentiment)
        y_pred_llm.append(preds_by_review_aspect.get((gold.review_id, norm_aspect), "Not Mentioned"))
        y_pred_vader.append(vader_by_review.get(gold.review_id, "Mixed"))

    llm_metrics = compute_classification_metrics(
        method_name=f"AspectIQ LLM ({settings.llm_provider})",
        y_true=y_true,
        y_pred=y_pred_llm,
        evaluated_reviews=len(gold_review_ids),
        time_per_1000_sec=llm_time_per_1k,
        cost_per_1000_usd=llm_cost_per_1k,
    )
    vader_metrics = compute_classification_metrics(
        method_name="VADER Baseline (Review-Level)",
        y_true=y_true,
        y_pred=y_pred_vader,
        evaluated_reviews=len(gold_review_ids),
        time_per_1000_sec=vader_time_per_1k,
        cost_per_1000_usd=0.0,
    )

    report = EvaluationReportResponse(
        generated_at=datetime.now(timezone.utc),
        provider=settings.llm_provider,
        model=settings.active_model_name,
        evaluated_reviews=len(gold_review_ids),
        evaluated_pairs=len(y_true),
        llm_metrics=llm_metrics,
        vader_metrics=vader_metrics,
        accuracy_gain_pct=round(llm_metrics.accuracy_pct - vader_metrics.accuracy_pct, 2),
        meets_target_85=llm_metrics.accuracy_pct >= 85.0,
    )

    db.add(EvaluationRun(report_json=report.model_dump_json()))
    db.commit()
    return report


def get_latest_evaluation_report(db: Session) -> EvaluationReportResponse | None:
    """Return the most recently persisted evaluation report, if any."""
    latest = db.query(EvaluationRun).order_by(EvaluationRun.id.desc()).first()
    if not latest:
        return None
    return EvaluationReportResponse.model_validate(json.loads(latest.report_json))
