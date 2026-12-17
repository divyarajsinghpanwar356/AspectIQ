"""
Provider-agnostic LLM client layer for ReviewLens.

Implementations:
- AnthropicProvider: Uses the official `anthropic` SDK.
- GeminiProvider: Uses the official `google-genai` SDK.
- MockProvider: Offline rule-based extractor returning realistic JSON with
  verbatim quotes so the app, tests, and classroom demos work with zero API keys.
"""

from __future__ import annotations

import asyncio
import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.config import Settings
from app.services.prompts import SYSTEM_PROMPT, build_extraction_prompt


@dataclass
class LLMResponse:
    """Standardized response container returned by all LLM providers."""

    raw_text: str
    tokens_input: int = 0
    tokens_output: int = 0
    estimated_cost_usd: float = 0.0


class LLMClient(ABC):
    """Abstract base class defining the provider-agnostic LLM interface."""

    provider_name: str = "base"
    model_name: str = "unknown"

    @abstractmethod
    async def extract_aspects(self, review_text: str) -> LLMResponse:
        """Send a review to the LLM and return raw JSON text + usage metrics."""


class AnthropicProvider(LLMClient):
    """Claude API provider powered by the official `anthropic` Python SDK."""

    provider_name = "anthropic"

    def __init__(self, api_key: str, model_name: str) -> None:
        if not api_key:
            raise ValueError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic.")
        from anthropic import AsyncAnthropic

        self.model_name = model_name
        self._client = AsyncAnthropic(api_key=api_key)

    async def extract_aspects(self, review_text: str) -> LLMResponse:
        """Call Claude Messages API and compute approximate token cost."""
        prompt = build_extraction_prompt(review_text)
        message = await self._client.messages.create(
            model=self.model_name,
            max_tokens=600,
            temperature=0.0,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        raw_text = "".join(
            block.text for block in message.content if getattr(block, "type", "") == "text"
        )
        in_tok = getattr(message.usage, "input_tokens", 0) or 0
        out_tok = getattr(message.usage, "output_tokens", 0) or 0
        # Approximate pricing ($0.80 / 1M input, $4.00 / 1M output for Haiku-tier models)
        cost = (in_tok * 0.80 + out_tok * 4.00) / 1_000_000
        return LLMResponse(
            raw_text=raw_text,
            tokens_input=in_tok,
            tokens_output=out_tok,
            estimated_cost_usd=round(cost, 6),
        )


class GeminiProvider(LLMClient):
    """Google Gemini provider powered by the official `google-genai` SDK."""

    provider_name = "gemini"

    def __init__(self, api_key: str, model_name: str) -> None:
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini.")
        from google import genai
        from google.genai import types

        self.model_name = model_name
        self._client = genai.Client(api_key=api_key)
        self._types = types

    async def extract_aspects(self, review_text: str) -> LLMResponse:
        """Call Gemini generate_content in a thread executor for clean async concurrency."""
        prompt = build_extraction_prompt(review_text)

        def _sync_call():
            return self._client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=self._types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    temperature=0.0,
                    response_mime_type="application/json",
                ),
            )

        response = await asyncio.to_thread(_sync_call)
        raw_text = response.text or '{"aspects": []}'
        usage = getattr(response, "usage_metadata", None)
        in_tok = getattr(usage, "prompt_token_count", 0) or 0
        out_tok = getattr(usage, "candidates_token_count", 0) or 0
        # Approximate Flash-tier pricing ($0.10 / 1M input, $0.40 / 1M output)
        cost = (in_tok * 0.10 + out_tok * 0.40) / 1_000_000
        return LLMResponse(
            raw_text=raw_text,
            tokens_input=in_tok,
            tokens_output=out_tok,
            estimated_cost_usd=round(cost, 6),
        )


class MockProvider(LLMClient):
    """
    Deterministic rule-based mock LLM provider.

    Splits a review into clauses, detects explicit and implicit aspect phrases,
    classifies Positive/Negative/Mixed per aspect, and copies an exact clause
    from the review as evidence. Costs $0 and requires no network access.
    """

    provider_name = "mock"
    model_name = "mock-rule-based-v1"

    # Aspect -> keywords/phrases (supports both explicit and implicit mentions)
    ASPECT_KEYWORDS: dict[str, tuple[str, ...]] = {
        "Battery": (
            "battery", "power bank", "screen on time", "sot", "all day",
            "two days", "drains", "drain", "survives heavy", "die by", "dies by",
        ),
        "Camera": (
            "camera", "photo", "photos", "picture", "pictures", "selfie",
            "portrait", "night shot", "night shots", "night mode", "daylight",
            "video", "lens", "zoom",
        ),
        "Display": (
            "display", "screen", "amoled", "oled", "lcd", "brightness",
            "outdoors", "refresh rate", "120hz", "colors", "panel", "sunlight",
        ),
        "Performance": (
            "performance", "fast", "snappy", "smooth", "lag", "lags", "laggy",
            "stutter", "stutters", "gaming", "processor", "chip", "multitasking",
            "heats up", "overheats", "throttles",
        ),
        "Software": (
            "software", "os", "ui", "interface", "bloatware", "ads", "bug",
            "bugs", "glitch", "glitches", "updates", "clean", "android",
        ),
        "Build Quality": (
            "build", "build quality", "sturdy", "solid", "plastic", "aluminum",
            "glass", "durable", "creaks", "flimsy", "premium feel",
        ),
        "Design": (
            "design", "sleek", "lightweight", "heavy", "bulky", "ergonomic",
            "fits nicely", "one hand", "bezels", "pocket", "look", "looks",
        ),
        "Price/Value": (
            "price", "price tag", "value", "worth", "expensive", "overpriced", "affordable",
            "budget", "steep", "bargain", "deal", "cost", "$",
        ),
        "Sound": (
            "sound", "speaker", "speakers", "audio", "tinny", "loud",
            "stereo", "bass", "call quality", "mic", "microphone",
        ),
        "Charging": (
            "charging", "charge", "charger", "fast charge", "watt", "wireless charging",
            "top up", "takes forever to charge", "0 to 100",
        ),
        "Delivery/Service": (
            "delivery", "shipping", "arrived", "package", "packaging", "box",
            "customer service", "support", "warranty", "refund", "replacement",
        ),
    }

    POSITIVE_CUES: tuple[str, ...] = (
        "great", "amazing", "awesome", "excellent", "fantastic", "superb", "love",
        "loved", "bright", "crisp", "sharp", "clean", "smooth", "snappy", "fast",
        "solid", "sturdy", "premium", "sleek", "lightweight", "impressive", "reliable",
        "worth", "affordable", "bargain", "best", "good", "nice", "comfortable",
        "survives", "rarely carry", "all day", "two full days", "two days", "loud",
        "rich", "vibrant", "natural", "on time", "well packed", "zero lag", "no lag",
        "no bloat", "easy", "easily", "punchy", "flagship", "steal", "value",
    )

    NEGATIVE_CUES: tuple[str, ...] = (
        "bad", "poor", "terrible", "awful", "horrible", "worst", "hate", "hated",
        "slow", "lag", "lags", "laggy", "stutter", "stutters", "grainy", "blurry",
        "washed out", "dim", "tinny", "muffled", "quiet", "drains", "drain",
        "dies", "die", "overheats", "heats up", "throttles", "bloatware", "bug",
        "bugs", "glitch", "glitches", "crashes", "plastic", "flimsy", "creaks",
        "bulky", "heavy", "expensive", "overpriced", "steep", "disappointing",
        "disappointed", "mediocre", "delayed", "dented", "damaged", "unhelpful",
        "forever", "weak", "average", "unresponsive", "struggles", "drops frames",
        "no charger", "missing", "rude", "annoying", "not worth", "hard to justify",
        "slippery", "dim", "steep angles",
    )

    CLAUSE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+|,\s+(?=(?:but|though|although|yet|however|while)\b)|\s+(?:but|though|although|yet|however|while)\s+", re.IGNORECASE)

    def _score_clause(self, clause_lower: str) -> tuple[int, int]:
        """Count positive and negative cue hits inside a single clause."""
        # Neutralize negated negative phrases like "no bloatware", "zero lag", "without noise"
        cleaned = re.sub(
            r"\b(?:no|zero|without)\s+(?:bloatware|bloat|lag|lags|stutters|noise|bugs|glitches)\b",
            " ",
            clause_lower,
        )
        pos = sum(1 for cue in self.POSITIVE_CUES if self._has_phrase(clause_lower, cue))
        neg = sum(1 for cue in self.NEGATIVE_CUES if self._has_phrase(cleaned, cue))

        # Handle simple negation like "not good" or "not fast"
        if re.search(r"\b(?:not|never|hardly|barely)\s+(?:good|great|bright|fast|smooth|worth|loud)\b", clause_lower):
            neg += 2
            pos = max(0, pos - 1)
        return pos, neg

    @staticmethod
    def _has_phrase(text_lower: str, phrase: str) -> bool:
        """Check phrase presence with word boundaries for alphabetic tokens."""
        if phrase == "$":
            return "$" in text_lower
        pattern = r"\b" + re.escape(phrase) + r"\b"
        return re.search(pattern, text_lower) is not None

    async def extract_aspects(self, review_text: str) -> LLMResponse:
        """Analyze review clauses deterministically and return strict JSON."""
        clauses = [c.strip(" .") for c in self.CLAUSE_SPLIT_RE.split(review_text) if c and c.strip(" .")]
        if not clauses:
            clauses = [review_text.strip()]

        # Collect clause evidence and polarity scores grouped by aspect
        aspect_hits: dict[str, dict] = {}
        for clause in clauses:
            clause_lower = clause.lower()
            matched_aspects = [
                aspect
                for aspect, keywords in self.ASPECT_KEYWORDS.items()
                if any(self._has_phrase(clause_lower, kw) for kw in keywords)
            ]
            if not matched_aspects:
                continue

            pos_hits, neg_hits = self._score_clause(clause_lower)
            for aspect in matched_aspects:
                bucket = aspect_hits.setdefault(
                    aspect, {"pos": 0, "neg": 0, "clauses": []}
                )
                bucket["pos"] += pos_hits
                bucket["neg"] += neg_hits
                if clause not in bucket["clauses"]:
                    bucket["clauses"].append(clause)

        results: list[dict[str, str]] = []
        for aspect, info in aspect_hits.items():
            pos, neg = info["pos"], info["neg"]
            if pos > 0 and neg > 0:
                sentiment = "Mixed"
            elif neg > pos:
                sentiment = "Negative"
            elif pos > neg:
                sentiment = "Positive"
            else:
                # Neutral descriptive mention defaults to Mixed when ambiguous
                sentiment = "Mixed"

            evidence = " ... ".join(info["clauses"][:2])
            if len(info["clauses"]) == 1:
                evidence = info["clauses"][0]
            # Keep quote concise (max 180 chars) while staying a true substring when single clause
            if len(evidence) > 180:
                evidence = evidence[:177].rsplit(" ", 1)[0]

            results.append(
                {
                    "aspect": aspect,
                    "sentiment": sentiment,
                    "evidence": evidence,
                }
            )

        payload = json.dumps({"aspects": results})
        approx_in = max(120, len(review_text.split()) * 2 + 250)
        approx_out = max(20, len(payload.split()) * 2)
        return LLMResponse(
            raw_text=payload,
            tokens_input=approx_in,
            tokens_output=approx_out,
            estimated_cost_usd=0.0,
        )


def get_llm_client(settings: Settings) -> LLMClient:
    """Factory that builds the configured LLM provider."""
    provider = settings.llm_provider.lower()
    if provider == "anthropic":
        return AnthropicProvider(
            api_key=settings.anthropic_api_key,
            model_name=settings.anthropic_model,
        )
    if provider == "gemini":
        return GeminiProvider(
            api_key=settings.gemini_api_key,
            model_name=settings.gemini_model,
        )
    return MockProvider()
