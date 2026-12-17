"""
Review text preprocessing and cleaning pipeline.

Steps applied to every raw review:
1. Convert HTML entities (&amp;, &#39;, etc.) and strip HTML tags (<br>, <p>, ...).
2. Optionally convert emojis into readable text tokens (e.g. ":thumbs_up:").
3. Strip non-textual control/noise characters and repeated punctuation bursts.
4. Collapse excess whitespace.
5. Drop empty or very short reviews (< 5 words).
6. Remove duplicate reviews (case-insensitive normalized comparison) within the batch
   and against existing reviews for the same product.

Returns cleaned rows along with a CleaningReport showing exact counts removed.
"""

import html
import re
from dataclasses import dataclass

import emoji

from app.schemas import CleaningReport


HTML_TAG_RE = re.compile(r"<[^>]+>")
URL_RE = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
NON_TEXT_NOISE_RE = re.compile(r"[^\w\s.,!?;:'\"()\-\/%+$&:]")
REPEATED_PUNCT_RE = re.compile(r"([!?.,])\1{2,}")
WHITESPACE_RE = re.compile(r"\s+")


@dataclass
class CleanedReviewRecord:
    """Single cleaned review ready to be saved to the database."""

    raw_text: str
    clean_text: str
    rating: float | None = None
    source: str = "csv_upload"


def clean_review_text(raw_text: str, convert_emojis: bool = True) -> tuple[str, bool, bool]:
    """
    Clean one raw review string.

    Returns:
        (clean_text, had_html, had_noise)
    """
    if not isinstance(raw_text, str):
        return "", False, False

    text = raw_text.strip()

    # 1. Decode HTML entities and remove HTML tags
    unescaped = html.unescape(text)
    without_tags = HTML_TAG_RE.sub(" ", unescaped)
    had_html = (unescaped != text) or (without_tags != unescaped)
    text = without_tags

    # 2. Convert emojis to readable tokens like " thumbs up " so sentiment is preserved
    if convert_emojis:
        demojized = emoji.demojize(text, delimiters=(" ", " "))
        text = demojized.replace("_", " ") if demojized != text else text

    # 3. Remove URLs and non-textual symbols/control noise
    without_urls = URL_RE.sub(" ", text)
    without_noise = NON_TEXT_NOISE_RE.sub(" ", without_urls)
    without_noise = REPEATED_PUNCT_RE.sub(r"\1", without_noise)
    had_noise = without_noise != text
    text = without_noise

    # 4. Collapse multiple spaces/newlines into single spaces
    clean = WHITESPACE_RE.sub(" ", text).strip()
    return clean, had_html, had_noise


def word_count(text: str) -> int:
    """Count whitespace-separated words in a text string."""
    if not text:
        return 0
    return len(text.split())


def preprocess_reviews_batch(
    rows: list[dict],
    existing_clean_texts: set[str] | None = None,
    min_words: int = 5,
) -> tuple[list[CleanedReviewRecord], CleaningReport]:
    """
    Clean a batch of raw review dicts and produce an auditable CleaningReport.

    Each row dict expects `review_text` (or `raw_text`) and optional `rating` / `source`.
    """
    seen_normalized: set[str] = {
        text.strip().lower() for text in (existing_clean_texts or set()) if text
    }

    cleaned_records: list[CleanedReviewRecord] = []
    removed_empty_or_short = 0
    removed_duplicates = 0
    html_cleaned = 0
    noise_cleaned = 0

    for row in rows:
        raw_value = row.get("review_text") or row.get("raw_text") or ""
        raw_text = str(raw_value).strip() if raw_value is not None else ""

        clean_text, had_html, had_noise = clean_review_text(raw_text)
        if had_html:
            html_cleaned += 1
        if had_noise:
            noise_cleaned += 1

        # Filter empty or very short reviews (< 5 words)
        if not clean_text or word_count(clean_text) < min_words:
            removed_empty_or_short += 1
            continue

        # Deduplicate using lowercase normalized clean text
        normalized_key = clean_text.lower()
        if normalized_key in seen_normalized:
            removed_duplicates += 1
            continue
        seen_normalized.add(normalized_key)

        rating_val = row.get("rating")
        parsed_rating: float | None = None
        if rating_val is not None and str(rating_val).strip() != "":
            try:
                parsed_rating = float(rating_val)
            except (TypeError, ValueError):
                parsed_rating = None

        source = str(row.get("source") or "csv_upload").strip() or "csv_upload"
        cleaned_records.append(
            CleanedReviewRecord(
                raw_text=raw_text,
                clean_text=clean_text,
                rating=parsed_rating,
                source=source,
            )
        )

    report = CleaningReport(
        total_rows=len(rows),
        kept=len(cleaned_records),
        removed_empty_or_short=removed_empty_or_short,
        removed_duplicates=removed_duplicates,
        html_cleaned=html_cleaned,
        noise_cleaned=noise_cleaned,
    )
    return cleaned_records, report
