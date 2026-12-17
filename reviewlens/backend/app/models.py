"""
SQLAlchemy ORM table definitions for ReviewLens.

Tables:
- products: Tracked products (name, category)
- reviews: Uploaded raw & cleaned customer reviews
- aspect_sentiments: Extracted aspect, sentiment, and evidence quote per review
- gold_labels: Human-annotated labels used for accuracy evaluation
- analysis_runs: Token, latency, and cost tracking per extraction job
- response_cache: Hash-indexed LLM JSON cache to avoid duplicate API calls
- evaluation_runs: Persisted evaluation benchmark reports (LLM vs VADER)
"""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    """Return the current UTC timestamp."""
    return datetime.now(timezone.utc)


class Product(Base):
    """Represents a product whose customer reviews are analyzed."""

    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(120), nullable=False, default="Electronics")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    reviews: Mapped[list["Review"]] = relationship(
        "Review", back_populates="product", cascade="all, delete-orphan"
    )
    aspect_sentiments: Mapped[list["AspectSentiment"]] = relationship(
        "AspectSentiment", back_populates="product", cascade="all, delete-orphan"
    )


class Review(Base):
    """Represents a single customer review (raw + cleaned text)."""

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    clean_text: Mapped[str] = mapped_column(Text, nullable=False)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(100), nullable=False, default="csv_upload")
    processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    failed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    product: Mapped["Product"] = relationship("Product", back_populates="reviews")
    aspect_sentiments: Mapped[list["AspectSentiment"]] = relationship(
        "AspectSentiment", back_populates="review", cascade="all, delete-orphan"
    )


class AspectSentiment(Base):
    """Stores one extracted aspect-sentiment pair and its supporting quote."""

    __tablename__ = "aspect_sentiments"
    __table_args__ = (
        Index("ix_aspect_sentiments_product_aspect", "product_id", "aspect"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    review_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    aspect: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    sentiment: Mapped[str] = mapped_column(String(30), nullable=False)
    evidence_quote: Mapped[str] = mapped_column(Text, nullable=False)
    quote_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    review: Mapped["Review"] = relationship("Review", back_populates="aspect_sentiments")
    product: Mapped["Product"] = relationship("Product", back_populates="aspect_sentiments")


class GoldLabel(Base):
    """Human-annotated ground-truth labels for evaluating extraction accuracy."""

    __tablename__ = "gold_labels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    review_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("reviews.id", ondelete="CASCADE"), nullable=False, index=True
    )
    aspect: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    sentiment: Mapped[str] = mapped_column(String(30), nullable=False)


class AnalysisRun(Base):
    """Tracks progress, token usage, latency, and estimated cost for an analysis job."""

    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    total_reviews: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_reviews: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_reviews: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_input: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_output: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_cost_usd: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    latency_seconds: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ResponseCache(Base):
    """Stores cached LLM JSON outputs keyed by sha256(clean_text + prompt_version)."""

    __tablename__ = "response_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cache_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class EvaluationRun(Base):
    """Persists the latest evaluation benchmark report as JSON."""

    __tablename__ = "evaluation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    report_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
