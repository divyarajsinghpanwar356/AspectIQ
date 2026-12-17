"""Analysis router: trigger background LLM extraction and poll job status."""

from datetime import datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import SessionLocal, get_db
from app.models import AnalysisRun, AspectSentiment, Product, Review
from app.schemas import AnalysisStartResponse, AnalysisStatusResponse
from app.services.extractor import process_product_reviews


router = APIRouter(prefix="/api/products", tags=["Analysis"])


@router.post("/{product_id}/analyze", response_model=AnalysisStartResponse)
def start_analysis(
    product_id: int,
    background_tasks: BackgroundTasks,
    reprocess: bool = Query(default=False, description="Re-run on all reviews even if already processed"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalysisStartResponse:
    """
    Start an asynchronous aspect-sentiment extraction job for a product.

    By default this resumes any unprocessed reviews so interrupted jobs do not
    re-spend tokens on already-completed reviews. Pass `reprocess=true` to reset.
    """
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")

    total_reviews = (
        db.query(func.count(Review.id)).filter(Review.product_id == product_id).scalar() or 0
    )
    if total_reviews == 0:
        raise HTTPException(
            status_code=400,
            detail="No reviews uploaded for this product yet. Upload a CSV first.",
        )

    if reprocess:
        db.query(AspectSentiment).filter(AspectSentiment.product_id == product_id).delete()
        db.query(Review).filter(Review.product_id == product_id).update(
            {"processed": False, "failed": False, "error_message": None}
        )
        db.commit()

    pending_count = (
        db.query(func.count(Review.id))
        .filter(Review.product_id == product_id, Review.processed.is_(False))
        .scalar()
        or 0
    )

    run = AnalysisRun(
        product_id=product_id,
        provider=settings.llm_provider,
        model=settings.active_model_name,
        total_reviews=pending_count,
        processed_reviews=0,
        failed_reviews=0,
        status="pending" if pending_count > 0 else "completed",
        completed_at=None if pending_count > 0 else datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    if pending_count > 0:
        background_tasks.add_task(
            process_product_reviews,
            product_id=product_id,
            run_id=run.id,
            settings=settings,
            db_session_factory=SessionLocal,
        )

    return AnalysisStartResponse(
        run_id=run.id,
        product_id=product_id,
        status=run.status,
        total_to_process=pending_count,
        provider=run.provider,
        model=run.model,
    )


@router.get("/{product_id}/analysis/status", response_model=AnalysisStatusResponse)
def get_analysis_status(
    product_id: int,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalysisStatusResponse:
    """Return live extraction progress, token count, latency, and estimated cost."""
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")

    latest_run = (
        db.query(AnalysisRun)
        .filter(AnalysisRun.product_id == product_id)
        .order_by(AnalysisRun.id.desc())
        .first()
    )

    total_product_reviews = (
        db.query(func.count(Review.id)).filter(Review.product_id == product_id).scalar() or 0
    )
    total_processed_reviews = (
        db.query(func.count(Review.id))
        .filter(Review.product_id == product_id, Review.processed.is_(True))
        .scalar()
        or 0
    )

    if not latest_run:
        return AnalysisStatusResponse(
            run_id=None,
            product_id=product_id,
            status="idle",
            provider=settings.llm_provider,
            model=settings.active_model_name,
            total_reviews=total_product_reviews,
            processed_reviews=total_processed_reviews,
            failed_reviews=0,
            progress_percent=0.0,
        )

    denom = latest_run.total_reviews if latest_run.total_reviews > 0 else total_product_reviews
    pct = round((latest_run.processed_reviews / denom) * 100, 1) if denom > 0 else 100.0
    if latest_run.status == "completed":
        pct = 100.0

    return AnalysisStatusResponse(
        run_id=latest_run.id,
        product_id=product_id,
        status=latest_run.status,
        provider=latest_run.provider,
        model=latest_run.model,
        total_reviews=denom,
        processed_reviews=latest_run.processed_reviews,
        failed_reviews=latest_run.failed_reviews,
        progress_percent=min(100.0, pct),
        tokens_input=latest_run.tokens_input,
        tokens_output=latest_run.tokens_output,
        total_tokens=latest_run.total_tokens,
        estimated_cost_usd=latest_run.estimated_cost_usd,
        latency_seconds=latest_run.latency_seconds,
    )
