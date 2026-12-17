"""
Pydantic v2 schemas for API requests, responses, and strict LLM JSON validation.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


SentimentLiteral = Literal["Positive", "Negative", "Mixed"]
EvalSentimentLiteral = Literal["Positive", "Negative", "Mixed", "Not Mentioned"]


# ---------------------------------------------------------------------------
# Strict LLM Output Schemas
# ---------------------------------------------------------------------------

class AspectItem(BaseModel):
    """Single aspect-sentiment prediction returned by the LLM."""

    aspect: str = Field(..., min_length=1, max_length=100)
    sentiment: SentimentLiteral
    evidence: str = Field(..., min_length=1, max_length=500)

    @field_validator("aspect", "evidence")
    @classmethod
    def strip_text(cls, value: str) -> str:
        """Trim surrounding whitespace and reject empty values."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank")
        return cleaned


class LLMExtractionOutput(BaseModel):
    """Top-level JSON contract expected from the LLM."""

    aspects: list[AspectItem] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Product & Review API Schemas
# ---------------------------------------------------------------------------

class ProductCreate(BaseModel):
    """Request payload to create a new product."""

    name: str = Field(..., min_length=1, max_length=200)
    category: str = Field(default="Smartphone", min_length=1, max_length=120)


class ProductRead(BaseModel):
    """Product response including review and analysis counts."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str
    created_at: datetime
    total_reviews: int = 0
    processed_reviews: int = 0
    aspects_found: int = 0


class CleaningReport(BaseModel):
    """Summary of what preprocessing cleaned or removed during CSV upload."""

    total_rows: int
    kept: int
    removed_empty_or_short: int
    removed_duplicates: int
    html_cleaned: int
    noise_cleaned: int


class UploadReviewsResponse(BaseModel):
    """Response returned after uploading and cleaning a reviews CSV."""

    product_id: int
    cleaning_report: CleaningReport
    message: str


class ReviewRead(BaseModel):
    """Public representation of a stored review."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    raw_text: str
    clean_text: str
    rating: float | None = None
    source: str
    processed: bool
    failed: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Analysis Job & Insights Schemas
# ---------------------------------------------------------------------------

class AnalysisStartResponse(BaseModel):
    """Response returned when an extraction job is started."""

    run_id: int
    product_id: int
    status: str
    total_to_process: int
    provider: str
    model: str


class AnalysisStatusResponse(BaseModel):
    """Progress snapshot polled by the frontend during analysis."""

    run_id: int | None = None
    product_id: int
    status: str
    provider: str
    model: str
    total_reviews: int
    processed_reviews: int
    failed_reviews: int
    progress_percent: float
    tokens_input: int = 0
    tokens_output: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_seconds: float = 0.0


class AspectSummary(BaseModel):
    """Aggregated sentiment breakdown for one aspect of a product."""

    aspect: str
    mention_count: int
    not_mentioned_count: int
    positive_count: int
    negative_count: int
    mixed_count: int
    positive_pct: float
    negative_pct: float
    mixed_pct: float
    net_sentiment_score: float
    top_positive_quotes: list[str]
    top_negative_quotes: list[str]


class ProductInsightsResponse(BaseModel):
    """Full aspect-level summary for a single product."""

    product_id: int
    product_name: str
    category: str
    total_reviews: int
    processed_reviews: int
    aspects_found: int
    best_aspect: str | None = None
    worst_aspect: str | None = None
    aspects: list[AspectSummary]


class AspectDrilldownItem(BaseModel):
    """One review + extracted sentiment & evidence quote for drill-down view."""

    review_id: int
    rating: float | None = None
    clean_text: str
    sentiment: SentimentLiteral
    evidence_quote: str
    quote_verified: bool


class AspectDrilldownResponse(BaseModel):
    """List of reviews discussing a specific aspect for a product."""

    product_id: int
    product_name: str
    aspect: str
    total_mentions: int
    items: list[AspectDrilldownItem]


class CompareAspectRow(BaseModel):
    """Side-by-side scores for one aspect across compared products."""

    aspect: str
    scores_by_product: dict[int, float]
    positive_pct_by_product: dict[int, float]
    mention_count_by_product: dict[int, int]
    winner_product_id: int | None = None
    winner_product_name: str | None = None


class CompareProductsResponse(BaseModel):
    """Comparison response powering grouped bar, radar chart, and winner table."""

    products: list[ProductRead]
    aspects: list[str]
    rows: list[CompareAspectRow]


# ---------------------------------------------------------------------------
# Evaluation Schemas
# ---------------------------------------------------------------------------

class ClassMetrics(BaseModel):
    """Precision, recall, F1, and support for one sentiment class."""

    label: str
    precision: float
    recall: float
    f1: float
    support: int


class ModelEvaluationMetrics(BaseModel):
    """Evaluation summary for either the LLM system or the VADER baseline."""

    method_name: str
    accuracy_pct: float
    macro_f1: float
    evaluated_pairs: int
    evaluated_reviews: int
    class_metrics: list[ClassMetrics]
    confusion_matrix: dict[str, dict[str, int]]
    time_per_1000_reviews_sec: float
    cost_per_1000_reviews_usd: float


class EvaluationReportResponse(BaseModel):
    """Combined evaluation report comparing LLM against VADER baseline."""

    generated_at: datetime
    provider: str
    model: str
    evaluated_reviews: int
    evaluated_pairs: int
    llm_metrics: ModelEvaluationMetrics
    vader_metrics: ModelEvaluationMetrics
    accuracy_gain_pct: float
    meets_target_85: bool
