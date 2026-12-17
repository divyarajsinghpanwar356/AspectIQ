"""Insights router: single-product aspect summaries, drill-down quotes, and comparison."""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import (
    AspectDrilldownResponse,
    CompareProductsResponse,
    ProductInsightsResponse,
)
from app.services.aggregator import (
    build_product_insights,
    compare_products,
    get_aspect_drilldown,
)


router = APIRouter(prefix="/api", tags=["Insights & Comparison"])


@router.get("/products/{product_id}/insights", response_model=ProductInsightsResponse)
def get_product_insights(
    product_id: int,
    db: Session = Depends(get_db),
) -> ProductInsightsResponse:
    """Return aggregated aspect sentiment percentages, net scores, and top quotes."""
    insights = build_product_insights(db, product_id)
    if not insights:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")
    return insights


@router.get(
    "/products/{product_id}/aspects/{aspect}/reviews",
    response_model=AspectDrilldownResponse,
)
def get_aspect_reviews_drilldown(
    product_id: int,
    aspect: str,
    db: Session = Depends(get_db),
) -> AspectDrilldownResponse:
    """Return reviews and highlighted evidence quotes for one aspect of a product."""
    drilldown = get_aspect_drilldown(db, product_id, aspect)
    if not drilldown:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")
    return drilldown


@router.get("/compare", response_model=CompareProductsResponse)
def compare_multiple_products(
    product_ids: str = Query(..., description="Comma-separated product IDs, e.g. 1,2,3"),
    db: Session = Depends(get_db),
) -> CompareProductsResponse:
    """Compare 2 or more products side by side across shared extracted aspects."""
    try:
        parsed_ids = [int(part.strip()) for part in product_ids.split(",") if part.strip()]
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail="product_ids must be a comma-separated list of integers.",
        ) from exc

    # Deduplicate preserving order
    unique_ids = list(dict.fromkeys(parsed_ids))
    if len(unique_ids) < 2:
        raise HTTPException(
            status_code=400,
            detail="Provide at least 2 distinct product IDs to compare.",
        )

    result = compare_products(db, unique_ids)
    if len(result.products) < 2:
        raise HTTPException(
            status_code=404,
            detail="Could not find at least 2 valid products matching product_ids.",
        )
    return result
