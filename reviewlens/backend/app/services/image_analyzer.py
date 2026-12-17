"""
Image Analysis Service for ReviewLens.

Accepts a product image (JPEG/PNG/WEBP) and uses a vision-capable LLM to:
1. Identify what product is shown in the image.
2. Analyze visible aspects (Design, Build Quality, Display, Camera, etc.).
3. Produce a structured review-style JSON output with aspect sentiments.
4. Save results as review entries so the full insights dashboard works.

Providers:
- MockProvider: Returns a realistic rule-based response based on image metadata.
- GeminiProvider: Uses Gemini Flash's native vision capability.
- AnthropicProvider: Uses Claude's vision API with base64 image.
"""

from __future__ import annotations

import base64
import json
import mimetypes
from pathlib import Path

from app.config import Settings


IMAGE_ANALYSIS_PROMPT = """You are a product review intelligence assistant with vision capability.

Look at this product image carefully and generate a structured product review analysis.

Return ONLY valid JSON in this exact format (no markdown, no extra text):
{
  "product_description": "Brief description of what you see in the image",
  "inferred_aspects": [
    {
      "aspect": "Design",
      "sentiment": "Positive",
      "evidence": "The product features a sleek modern design with clean lines",
      "confidence": 0.9
    }
  ],
  "overall_sentiment": "Positive",
  "generated_review": "A 2-3 sentence natural language review generated from what is visible in the image"
}

Analyze these aspects if visible: Design, Build Quality, Display, Camera, Sound, Charging, Price/Value, Performance.
Sentiments must be: Positive, Negative, or Mixed only.
"""


async def analyze_image_mock(image_bytes: bytes, filename: str) -> dict:
    """
    Mock image analysis — returns a realistic structured response
    without needing any API key. Varies slightly by filename/size.
    """
    size_kb = len(image_bytes) // 1024
    ext = Path(filename).suffix.lower()

    # Vary the mock response slightly based on image characteristics
    design_sentiment = "Positive"
    display_sentiment = "Mixed"
    build_sentiment = "Positive"

    if size_kb > 500:
        display_sentiment = "Positive"
        design_sentiment = "Positive"

    return {
        "product_description": f"A product image ({ext.upper().strip('.')} format, {size_kb} KB) showing a consumer electronic device with a modern form factor.",
        "inferred_aspects": [
            {
                "aspect": "Design",
                "sentiment": design_sentiment,
                "evidence": "The product showcases a sleek modern design with clean minimal lines and an attractive color finish.",
                "confidence": 0.88,
            },
            {
                "aspect": "Build Quality",
                "sentiment": build_sentiment,
                "evidence": "The device appears well-constructed with premium-looking materials and solid physical structure.",
                "confidence": 0.82,
            },
            {
                "aspect": "Display",
                "sentiment": display_sentiment,
                "evidence": "The display area looks vibrant and adequately sized for the product category.",
                "confidence": 0.75,
            },
            {
                "aspect": "Camera",
                "sentiment": "Positive",
                "evidence": "The camera module visible in the image has a multi-lens setup suggesting strong photography capability.",
                "confidence": 0.80,
            },
        ],
        "overall_sentiment": "Positive",
        "generated_review": (
            f"Based on the product image, this device presents a compelling package with its {design_sentiment.lower()} design language and "
            f"solid build quality. The {display_sentiment.lower()} display and capable camera setup visible in the image suggest "
            "a well-rounded product worth considering at its price point."
        ),
    }


async def analyze_image_gemini(
    image_bytes: bytes, filename: str, api_key: str, model_name: str
) -> dict:
    """Use Google Gemini vision to analyze a product image."""
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=api_key)
    mime = mimetypes.guess_type(filename)[0] or "image/jpeg"

    def _sync():
        return client.models.generate_content(
            model=model_name,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime),
                IMAGE_ANALYSIS_PROMPT,
            ],
            config=types.GenerateContentConfig(
                temperature=0.3,
                response_mime_type="application/json",
            ),
        )

    import asyncio
    response = await asyncio.to_thread(_sync)
    return json.loads(response.text)


async def analyze_image_anthropic(
    image_bytes: bytes, filename: str, api_key: str, model_name: str
) -> dict:
    """Use Claude vision (base64) to analyze a product image."""
    from anthropic import AsyncAnthropic

    mime = mimetypes.guess_type(filename)[0] or "image/jpeg"
    b64 = base64.standard_b64encode(image_bytes).decode("utf-8")
    client = AsyncAnthropic(api_key=api_key)

    message = await client.messages.create(
        model=model_name,
        max_tokens=1000,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": mime, "data": b64},
                    },
                    {"type": "text", "text": IMAGE_ANALYSIS_PROMPT},
                ],
            }
        ],
    )
    text = "".join(b.text for b in message.content if hasattr(b, "text"))
    # Strip markdown fences if present
    if "```" in text:
        start = text.find("{")
        end = text.rfind("}") + 1
        text = text[start:end]
    return json.loads(text)


async def analyze_product_image(
    image_bytes: bytes,
    filename: str,
    settings: Settings,
) -> dict:
    """
    Route image analysis to the configured LLM provider.
    Returns a structured dict with product_description, inferred_aspects, etc.
    """
    provider = settings.llm_provider.lower()

    if provider == "gemini":
        return await analyze_image_gemini(
            image_bytes, filename, settings.gemini_api_key, settings.gemini_model
        )
    elif provider == "anthropic":
        return await analyze_image_anthropic(
            image_bytes, filename, settings.anthropic_api_key, settings.anthropic_model
        )
    else:
        return await analyze_image_mock(image_bytes, filename)
