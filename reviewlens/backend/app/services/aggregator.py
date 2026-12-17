"""
Aspect-level sentiment aggregation and multi-product comparison logic.
"""

from collections import defaultdict

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import AspectSentiment, Product, Review
from app.schemas import (
    AspectDrilldownItem,
    AspectDrilldownResponse,
    AspectSummary,
    CompareAspectRow,
    CompareProductsResponse,
    ProductInsightsResponse,
    ProductRead,
)
from app.services.prompts import CANONICAL_ASPECTS


def compute_aspect_summaries(
    aspect_rows: list[AspectSentiment],
    base_review_count: int,
) -> list[AspectSummary]:
    """
    Pure helper that aggregates AspectSentiment ORM/object items into AspectSummary rows.

    Calculations per aspect:
    - mention_count = positive + negative + mixed
    - net_sentiment_score = (positive - negative) / mention_count
    - top 3 positive and top 3 negative evidence quotes (preferring verified quotes)
    """
    grouped: dict[str, list[AspectSentiment]] = defaultdict(list)
    for row in aspect_rows:
        grouped[row.aspect].append(row)

    summaries: list[AspectSummary] = []
    for aspect_name, items in grouped.items():
        pos_items = [i for i in items if i.sentiment == "Positive"]
        neg_items = [i for i in items if i.sentiment == "Negative"]
        mix_items = [i for i in items if i.sentiment == "Mixed"]

        mention_count = len(items)
        pos_count = len(pos_items)
        neg_count = len(neg_items)
        mix_count = len(mix_items)

        not_mentioned = max(0, base_review_count - mention_count)
        pos_pct = round((pos_count / mention_count) * 100, 1) if mention_count else 0.0
        neg_pct = round((neg_count / mention_count) * 100, 1) if mention_count else 0.0
        mix_pct = round((mix_count / mention_count) * 100, 1) if mention_count else 0.0
        net_score = round((pos_count - neg_count) / mention_count, 4) if mention_count else 0.0

        # Prefer quote-verified unique snippets for top evidence quotes
        def _top_quotes(subset: list[AspectSentiment], limit: int = 3) -> list[str]:
            ordered = sorted(subset, key=lambda x: (not x.quote_verified, x.id or 0))
            seen: set[str] = set()
            quotes: list[str] = []
            for entry in ordered:
                q = entry.evidence_quote.strip()
                if q and q.lower() not in seen:
                    seen.add(q.lower())
                    quotes.append(q)
                if len(quotes) >= limit:
                    break
            return quotes

        summaries.append(
            AspectSummary(
                aspect=aspect_name,
                mention_count=mention_count,
                not_mentioned_count=not_mentioned,
                positive_count=pos_count,
                negative_count=neg_count,
                mixed_count=mix_count,
                positive_pct=pos_pct,
                negative_pct=neg_pct,
                mixed_pct=mix_pct,
                net_sentiment_score=net_score,
                top_positive_quotes=_top_quotes(pos_items),
                top_negative_quotes=_top_quotes(neg_items),
            )
        )

    summaries.sort(key=lambda s: (-s.mention_count, s.aspect))
    return summaries


def build_product_insights(db: Session, product_id: int) -> ProductInsightsResponse | None:
    """Fetch database records and aggregate aspect insights for one product."""
    product = db.get(Product, product_id)
    if not product:
        return None

    total_reviews = (
        db.query(func.count(Review.id)).filter(Review.product_id == product_id).scalar() or 0
    )
    processed_reviews = (
        db.query(func.count(Review.id))
        .filter(Review.product_id == product_id, Review.processed.is_(True))
        .scalar()
        or 0
    )
    aspect_rows = (
        db.query(AspectSentiment)
        .filter(AspectSentiment.product_id == product_id)
        .all()
    )

    base_count = processed_reviews if processed_reviews > 0 else total_reviews
    summaries = compute_aspect_summaries(aspect_rows, base_count)

    best_aspect = None
    worst_aspect = None
    if summaries:
        best_aspect = max(summaries, key=lambda s: (s.net_sentiment_score, s.mention_count)).aspect
        worst_aspect = min(summaries, key=lambda s: (s.net_sentiment_score, -s.mention_count)).aspect

    return ProductInsightsResponse(
        product_id=product.id,
        product_name=product.name,
        category=product.category,
        total_reviews=total_reviews,
        processed_reviews=processed_reviews,
        aspects_found=len(summaries),
        best_aspect=best_aspect,
        worst_aspect=worst_aspect,
        aspects=summaries,
    )


def get_aspect_drilldown(
    db: Session, product_id: int, aspect: str
) -> AspectDrilldownResponse | None:
    """Return all reviews and evidence quotes mentioning a given aspect for a product."""
    product = db.get(Product, product_id)
    if not product:
        return None

    rows = (
        db.query(AspectSentiment, Review)
        .join(Review, AspectSentiment.review_id == Review.id)
        .filter(
            AspectSentiment.product_id == product_id,
            func.lower(AspectSentiment.aspect) == aspect.strip().lower(),
        )
        .order_by(AspectSentiment.id.desc())
        .all()
    )

    canonical_label = rows[0][0].aspect if rows else aspect
    items = [
        AspectDrilldownItem(
            review_id=review.id,
            rating=review.rating,
            clean_text=review.clean_text,
            sentiment=sent.sentiment,
            evidence_quote=sent.evidence_quote,
            quote_verified=sent.quote_verified,
        )
        for sent, review in rows
    ]

    return AspectDrilldownResponse(
        product_id=product.id,
        product_name=product.name,
        aspect=canonical_label,
        total_mentions=len(items),
        items=items,
    )


def build_product_read(db: Session, product: Product) -> ProductRead:
    """Build a ProductRead summary with review and aspect counts."""
    total_reviews = (
        db.query(func.count(Review.id)).filter(Review.product_id == product.id).scalar() or 0
    )
    processed_reviews = (
        db.query(func.count(Review.id))
        .filter(Review.product_id == product.id, Review.processed.is_(True))
        .scalar()
        or 0
    )
    aspects_found = (
        db.query(func.count(func.distinct(AspectSentiment.aspect)))
        .filter(AspectSentiment.product_id == product.id)
        .scalar()
        or 0
    )
    return ProductRead(
        id=product.id,
        name=product.name,
        category=product.category,
        created_at=product.created_at,
        total_reviews=total_reviews,
        processed_reviews=processed_reviews,
        aspects_found=aspects_found,
    )


def compare_products(db: Session, product_ids: list[int]) -> CompareProductsResponse:
    """Build side-by-side aspect comparison metrics across 2+ products."""
    products_list: list[ProductRead] = []
    insights_by_pid: dict[int, ProductInsightsResponse] = {}
    aspect_totals: dict[str, int] = defaultdict(int)

    for pid in product_ids:
        product = db.get(Product, pid)
        if not product:
            continue
        products_list.append(build_product_read(db, product))
        insights = build_product_insights(db, pid)
        if insights:
            insights_by_pid[pid] = insights
            for summary in insights.aspects:
                aspect_totals[summary.aspect] += summary.mention_count

    # Order aspects: canonical aspects first (when present), then emerging aspects by mentions
    canonical_rank = {name: idx for idx, name in enumerate(CANONICAL_ASPECTS)}
    ordered_aspects = sorted(
        aspect_totals.keys(),
        key=lambda a: (canonical_rank.get(a, 999), -aspect_totals[a], a),
    )

    product_names = {p.id: p.name for p in products_list}
    rows: list[CompareAspectRow] = []

    for aspect_name in ordered_aspects:
        scores_by_pid: dict[int, float] = {}
        pos_pct_by_pid: dict[int, float] = {}
        mentions_by_pid: dict[int, int] = {}

        best_pid: int | None = None
        best_score = float("-inf")

        for prod in products_list:
            insights = insights_by_pid.get(prod.id)
            match = (
                next((a for a in insights.aspects if a.aspect == aspect_name), None)
                if insights
                else None
            )
            if match:
                scores_by_pid[prod.id] = match.net_sentiment_score
                pos_pct_by_pid[prod.id] = match.positive_pct
                mentions_by_pid[prod.id] = match.mention_count
                if match.mention_count > 0 and match.net_sentiment_score > best_score:
                    best_score = match.net_sentiment_score
                    best_pid = prod.id
            else:
                scores_by_pid[prod.id] = 0.0
                pos_pct_by_pid[prod.id] = 0.0
                mentions_by_pid[prod.id] = 0

        rows.append(
            CompareAspectRow(
                aspect=aspect_name,
                scores_by_product=scores_by_pid,
                positive_pct_by_product=pos_pct_by_pid,
                mention_count_by_product=mentions_by_pid,
                winner_product_id=best_pid,
                winner_product_name=product_names.get(best_pid) if best_pid else None,
            )
        )

    return CompareProductsResponse(
        products=products_list,
        aspects=ordered_aspects,
        rows=rows,
    )
