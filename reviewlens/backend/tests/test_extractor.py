"""Unit tests for JSON fence stripping, retries, normalization, and quote verification."""

import asyncio

from app.services.extractor import (
    extract_single_review_with_retry,
    parse_and_validate_llm_output,
    verify_evidence_quote,
)
from app.services.llm_client import LLMClient, LLMResponse
from app.services.prompts import normalize_aspect_name


class FlakyFakeLLM(LLMClient):
    """Returns invalid JSON on the first attempt, then valid fenced JSON."""

    provider_name = "flaky-test"
    model_name = "test-model"

    def __init__(self) -> None:
        self.calls = 0

    async def extract_aspects(self, review_text: str) -> LLMResponse:
        self.calls += 1
        if self.calls == 1:
            return LLMResponse(raw_text="NOT VALID JSON", tokens_input=10, tokens_output=5)
        return LLMResponse(
            raw_text='```json\n{"aspects": [{"aspect": "screen", "sentiment": "Positive", "evidence": "bright screen"}]}\n```',
            tokens_input=15,
            tokens_output=20,
            estimated_cost_usd=0.001,
        )


def test_parse_strips_markdown_fences():
    fenced = '```json\n{"aspects": [{"aspect": "Battery", "sentiment": "Negative", "evidence": "drains fast"}]}\n```'
    parsed = parse_and_validate_llm_output(fenced)
    assert len(parsed.aspects) == 1
    assert parsed.aspects[0].aspect == "Battery"
    assert parsed.aspects[0].sentiment == "Negative"


def test_retry_recovers_from_invalid_json():
    fake = FlakyFakeLLM()
    parsed, in_tok, out_tok, cost = asyncio.run(
        extract_single_review_with_retry("Very bright screen outdoors.", fake, max_retries=3)
    )
    assert fake.calls == 2
    assert parsed.aspects[0].aspect == "screen"
    assert normalize_aspect_name(parsed.aspects[0].aspect) == "Display"
    assert in_tok == 25
    assert out_tok == 25
    assert cost == 0.001


def test_verify_evidence_quote_detects_real_vs_hallucinated():
    review = "The AMOLED screen is bright outdoors, though battery drains quickly."
    assert verify_evidence_quote("AMOLED screen is bright outdoors", review) is True
    assert verify_evidence_quote("fingerprint sensor never works at all", review) is False
