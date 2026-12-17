"""
Core extraction orchestrator:
- Strips markdown fences and validates strict JSON output with Pydantic v2
- Retries invalid JSON / transient API errors up to `MAX_RETRIES` with backoff
- Fuzzy-verifies that evidence quotes actually appear in the review text
- Caches responses by sha256(clean_text + prompt_version)
- Runs concurrent async batches with asyncio.Semaphore and saves per review
  so jobs are resumable and report live progress
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from difflib import SequenceMatcher

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import SessionLocal
from app.models import AnalysisRun, AspectSentiment, ResponseCache, Review
from app.schemas import LLMExtractionOutput
from app.services.llm_client import LLMClient, get_llm_client
from app.services.prompts import PROMPT_VERSION, normalize_aspect_name


FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.MULTILINE)


def compute_cache_key(clean_text: str, prompt_version: str = PROMPT_VERSION) -> str:
    """Create a deterministic SHA-256 cache key for a review + prompt version."""
    payload = f"{prompt_version}::{clean_text.strip()}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def strip_markdown_fences(raw_text: str) -> str:
    """Remove optional ```json ... ``` markdown wrappers from LLM output."""
    cleaned = FENCE_RE.sub("", raw_text.strip()).strip()
    # If the model wrapped JSON with brief prose, extract the outer {...} block
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return cleaned[start : end + 1]
    return cleaned


def parse_and_validate_llm_output(raw_text: str) -> LLMExtractionOutput:
    """Parse JSON string and validate against the strict Pydantic output model."""
    json_str = strip_markdown_fences(raw_text)
    data = json.loads(json_str)
    return LLMExtractionOutput.model_validate(data)


def verify_evidence_quote(quote: str, review_text: str, threshold: float = 0.72) -> bool:
    """
    Check whether an evidence quote genuinely comes from the review text.

    First checks direct case-insensitive substring containment; falls back to
    fuzzy sliding-window similarity for minor punctuation/trimming differences.
    """
    if not quote or not review_text:
        return False

    q_norm = " ".join(quote.lower().split())
    r_norm = " ".join(review_text.lower().split())
    if q_norm in r_norm:
        return True

    # Fuzzy sliding window over review words
    q_words = q_norm.split()
    r_words = r_norm.split()
    if not q_words or not r_words:
        return False

    window_size = min(len(q_words), len(r_words))
    best_ratio = 0.0
    for idx in range(0, len(r_words) - window_size + 1):
        candidate = " ".join(r_words[idx : idx + window_size])
        ratio = SequenceMatcher(None, q_norm, candidate).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
        if best_ratio >= threshold:
            return True
    return False


async def extract_single_review_with_retry(
    review_text: str,
    llm_client: LLMClient,
    max_retries: int = 3,
) -> tuple[LLMExtractionOutput, int, int, float]:
    """
    Call the LLM client with exponential backoff retries on malformed JSON or errors.

    Returns:
        (validated_output, tokens_input, tokens_output, estimated_cost_usd)
    """
    total_in = 0
    total_out = 0
    total_cost = 0.0
    last_error: Exception | None = None

    for attempt in range(max_retries):
        try:
            response = await llm_client.extract_aspects(review_text)
            total_in += response.tokens_input
            total_out += response.tokens_output
            total_cost += response.estimated_cost_usd
            parsed = parse_and_validate_llm_output(response.raw_text)
            return parsed, total_in, total_out, total_cost
        except (json.JSONDecodeError, ValidationError, ValueError, RuntimeError, Exception) as exc:
            last_error = exc
            if attempt < max_retries - 1:
                await asyncio.sleep(0.5 * (2**attempt))

    raise RuntimeError(f"Extraction failed after {max_retries} attempts: {last_error}")


async def process_product_reviews(
    product_id: int,
    run_id: int,
    settings: Settings,
    db_session_factory=SessionLocal,
    llm_client: LLMClient | None = None,
) -> None:
    """
    Process all pending (unprocessed) reviews for a product concurrently.

    Saves extracted aspect sentiments after every review so progress is live
    and interrupted jobs can resume without re-processing completed reviews.
    """
    start_time = time.perf_counter()
    client = llm_client or get_llm_client(settings)
    semaphore = asyncio.Semaphore(max(1, settings.concurrency))

    # Load pending reviews + mark run as running
    db: Session = db_session_factory()
    try:
        run = db.get(AnalysisRun, run_id)
        if not run:
            return
        run.status = "running"
        pending_reviews = (
            db.query(Review)
            .filter(Review.product_id == product_id, Review.processed.is_(False))
            .order_by(Review.id.asc())
            .all()
        )
        review_snapshots = [(r.id, r.clean_text) for r in pending_reviews]
        db.commit()
    finally:
        db.close()

    # Shared lock protects SQLite writes when asyncio tasks persist concurrently
    db_lock = asyncio.Lock()

    async def _handle_one(review_id: int, clean_text: str) -> None:
        cache_key = compute_cache_key(clean_text, PROMPT_VERSION)

        # 1. Check response cache first to avoid unnecessary API calls
        cached_output: LLMExtractionOutput | None = None
        async with db_lock:
            session = db_session_factory()
            try:
                cached_row = (
                    session.query(ResponseCache)
                    .filter(ResponseCache.cache_key == cache_key)
                    .first()
                )
                if cached_row:
                    cached_output = parse_and_validate_llm_output(cached_row.response_json)
            except Exception:
                cached_output = None
            finally:
                session.close()

        tokens_in = 0
        tokens_out = 0
        cost = 0.0
        error_msg: str | None = None
        parsed_output: LLMExtractionOutput | None = cached_output

        # 2. Call LLM if cache missed
        if parsed_output is None:
            async with semaphore:
                try:
                    parsed_output, tokens_in, tokens_out, cost = (
                        await extract_single_review_with_retry(
                            clean_text,
                            client,
                            max_retries=max(1, settings.max_retries),
                        )
                    )
                except Exception as exc:
                    error_msg = str(exc)

        # 3. Persist extracted aspects + run counters atomically per review
        async with db_lock:
            session = db_session_factory()
            try:
                review_obj = session.get(Review, review_id)
                run_obj = session.get(AnalysisRun, run_id)
                if not review_obj or not run_obj:
                    return

                if parsed_output is not None:
                    # Save into cache if this was a fresh LLM call
                    if cached_output is None:
                        exists = (
                            session.query(ResponseCache)
                            .filter(ResponseCache.cache_key == cache_key)
                            .first()
                        )
                        if not exists:
                            session.add(
                                ResponseCache(
                                    cache_key=cache_key,
                                    response_json=parsed_output.model_dump_json(),
                                )
                            )

                    # Replace any stale aspects for safety on retry/resume
                    session.query(AspectSentiment).filter(
                        AspectSentiment.review_id == review_id
                    ).delete()

                    for item in parsed_output.aspects:
                        canonical_aspect = normalize_aspect_name(item.aspect)
                        verified = verify_evidence_quote(item.evidence, clean_text)
                        session.add(
                            AspectSentiment(
                                review_id=review_id,
                                product_id=product_id,
                                aspect=canonical_aspect,
                                sentiment=item.sentiment,
                                evidence_quote=item.evidence,
                                quote_verified=verified,
                            )
                        )

                    review_obj.processed = True
                    review_obj.failed = False
                    review_obj.error_message = None
                    run_obj.processed_reviews += 1
                else:
                    review_obj.processed = True
                    review_obj.failed = True
                    review_obj.error_message = error_msg
                    run_obj.processed_reviews += 1
                    run_obj.failed_reviews += 1

                run_obj.tokens_input += tokens_in
                run_obj.tokens_output += tokens_out
                run_obj.total_tokens = run_obj.tokens_input + run_obj.tokens_output
                run_obj.estimated_cost_usd = round(run_obj.estimated_cost_usd + cost, 6)
                run_obj.latency_seconds = round(time.perf_counter() - start_time, 3)
                session.commit()
            finally:
                session.close()

    if review_snapshots:
        await asyncio.gather(*[_handle_one(rid, txt) for rid, txt in review_snapshots])

    # Mark run completed
    db = db_session_factory()
    try:
        run_obj = db.get(AnalysisRun, run_id)
        if run_obj:
            run_obj.status = "completed"
            run_obj.latency_seconds = round(time.perf_counter() - start_time, 3)
            run_obj.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()
