"""
Image upload router: accepts a product image, runs AI vision analysis,
saves the result as a review + aspect sentiments, and returns the full analysis.
"""

import io
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models import AspectSentiment, Product, Review
from app.services.image_analyzer import analyze_product_image


router = APIRouter(prefix="/api/products", tags=["Image Analysis"])

ALLOWED_IMAGE_TYPES = {
    "image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"
}
MAX_IMAGE_SIZE_MB = 10


class InferredAspect(BaseModel):
    aspect: str
    sentiment: str
    evidence: str
    confidence: float = 0.8


class ImageAnalysisResponse(BaseModel):
    product_id: int
    product_name: str
    review_id: int
    product_description: str
    overall_sentiment: str
    generated_review: str
    inferred_aspects: list[InferredAspect]
    provider: str
    model: str


@router.post(
    "/{product_id}/image-review",
    response_model=ImageAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
)
async def analyze_product_image_endpoint(
    product_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ImageAnalysisResponse:
    """
    Upload a product image (JPEG/PNG/WEBP) and get AI-generated aspect
    sentiment analysis. The result is saved as a review in the database.
    """
    product = db.get(Product, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")

    # Validate file type
    content_type = (file.content_type or "").lower()
    filename = file.filename or "upload.jpg"
    if content_type not in ALLOWED_IMAGE_TYPES and not any(
        filename.lower().endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".webp"]
    ):
        raise HTTPException(
            status_code=400,
            detail="Only JPEG, PNG, and WEBP images are supported.",
        )

    # Read image bytes and check size
    image_bytes = await file.read()
    size_mb = len(image_bytes) / (1024 * 1024)
    if size_mb > MAX_IMAGE_SIZE_MB:
        raise HTTPException(
            status_code=400,
            detail=f"Image too large ({size_mb:.1f} MB). Maximum allowed size is {MAX_IMAGE_SIZE_MB} MB.",
        )

    # Run AI vision analysis
    try:
        result = await analyze_product_image(image_bytes, filename, settings)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"AI image analysis failed: {str(exc)}",
        ) from exc

    # Save generated review to the database
    generated_review_text = result.get("generated_review", "AI-generated review from product image.")
    review = Review(
        product_id=product_id,
        raw_text=f"[Image: {filename}] {generated_review_text}",
        clean_text=generated_review_text,
        rating=None,
        source="image_upload",
        processed=True,
        failed=False,
    )
    db.add(review)
    db.flush()  # Get the review.id before committing

    # Save extracted aspect sentiments
    aspects_data = result.get("inferred_aspects", [])
    for asp in aspects_data:
        sentiment_val = asp.get("sentiment", "Mixed")
        if sentiment_val not in ("Positive", "Negative", "Mixed"):
            sentiment_val = "Mixed"
        db.add(
            AspectSentiment(
                review_id=review.id,
                product_id=product_id,
                aspect=asp.get("aspect", "General"),
                sentiment=sentiment_val,
                evidence_quote=asp.get("evidence", ""),
                quote_verified=True,
                confidence=asp.get("confidence", 0.8),
            )
        )

    db.commit()
    db.refresh(review)

    return ImageAnalysisResponse(
        product_id=product_id,
        product_name=product.name,
        review_id=review.id,
        product_description=result.get("product_description", ""),
        overall_sentiment=result.get("overall_sentiment", "Mixed"),
        generated_review=generated_review_text,
        inferred_aspects=[
            InferredAspect(
                aspect=a.get("aspect", "General"),
                sentiment=a.get("sentiment", "Mixed"),
                evidence=a.get("evidence", ""),
                confidence=a.get("confidence", 0.8),
            )
            for a in aspects_data
        ],
        provider=settings.llm_provider,
        model=settings.active_model_name,
    )
