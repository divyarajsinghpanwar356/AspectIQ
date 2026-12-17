"""Reviews router: CSV upload with preprocessing report and review listing."""

import io

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Product, Review
from app.schemas import ReviewRead, UploadReviewsResponse
from app.services.preprocessing import preprocess_reviews_batch


router = APIRouter(prefix="/api/products", tags=["Reviews"])


@router.post(
    "/{product_id}/reviews/upload",
    response_model=UploadReviewsResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_reviews_csv(
    product_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> UploadReviewsResponse:
    """
    Upload a CSV file of reviews for a product.

    Required column: `review_text` (also accepts `text` or `review` as fallback).
    Optional columns: `rating`, `source`.
    Runs cleaning + deduplication and returns the CleaningReport.
    """
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")

    filename = (file.filename or "").lower()
    if not filename.endswith(".csv"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only .csv files are supported.",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded CSV file is empty.",
        )

    try:
        df = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to parse CSV file: {exc}",
        ) from exc

    # Normalize column names to lowercase for flexible CSV headers
    df.columns = [str(col).strip().lower() for col in df.columns]
    if "review_text" not in df.columns:
        for alt in ("text", "review", "content", "body"):
            if alt in df.columns:
                df["review_text"] = df[alt]
                break

    if "review_text" not in df.columns:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="CSV must include a 'review_text' column.",
        )

    existing_clean = {
        r[0]
        for r in db.query(Review.clean_text).filter(Review.product_id == product_id).all()
    }

    rows = df.where(pd.notnull(df), None).to_dict(orient="records")
    cleaned_records, report = preprocess_reviews_batch(
        rows, existing_clean_texts=existing_clean
    )

    for rec in cleaned_records:
        db.add(
            Review(
                product_id=product_id,
                raw_text=rec.raw_text,
                clean_text=rec.clean_text,
                rating=rec.rating,
                source=rec.source,
                processed=False,
            )
        )
    db.commit()

    return UploadReviewsResponse(
        product_id=product_id,
        cleaning_report=report,
        message=f"Uploaded and kept {report.kept} clean reviews out of {report.total_rows} rows.",
    )


@router.get("/{product_id}/reviews", response_model=list[ReviewRead])
def list_product_reviews(
    product_id: int,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[ReviewRead]:
    """List cleaned reviews stored for a product."""
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")

    reviews = (
        db.query(Review)
        .filter(Review.product_id == product_id)
        .order_by(Review.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [ReviewRead.model_validate(r) for r in reviews]
