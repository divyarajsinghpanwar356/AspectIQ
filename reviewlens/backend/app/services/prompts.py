"""
Prompt engineering, canonical aspects, and aspect normalization helpers.

Key design principle:
ONE reusable zero-training prompt works across product categories using
3 carefully chosen few-shot examples (explicit, mixed, and implicit aspects)
with strict JSON output.
"""

PROMPT_VERSION = "v1.0"

CANONICAL_ASPECTS: list[str] = [
    "Battery",
    "Camera",
    "Display",
    "Performance",
    "Software",
    "Build Quality",
    "Design",
    "Price/Value",
    "Sound",
    "Charging",
    "Delivery/Service",
]

# Maps common lowercase variations/synonyms to canonical aspect names.
ASPECT_SYNONYMS: dict[str, str] = {
    "battery": "Battery",
    "battery life": "Battery",
    "backup": "Battery",
    "power": "Battery",
    "camera": "Camera",
    "cameras": "Camera",
    "photo": "Camera",
    "photos": "Camera",
    "photography": "Camera",
    "video": "Camera",
    "selfie": "Camera",
    "lens": "Camera",
    "display": "Display",
    "screen": "Display",
    "oled": "Display",
    "amoled": "Display",
    "brightness": "Display",
    "refresh rate": "Display",
    "performance": "Performance",
    "speed": "Performance",
    "processor": "Performance",
    "cpu": "Performance",
    "gaming": "Performance",
    "lag": "Performance",
    "multitasking": "Performance",
    "ram": "Performance",
    "software": "Software",
    "os": "Software",
    "ui": "Software",
    "android": "Software",
    "ios": "Software",
    "updates": "Software",
    "bloatware": "Software",
    "bugs": "Software",
    "build": "Build Quality",
    "build quality": "Build Quality",
    "durability": "Build Quality",
    "materials": "Build Quality",
    "sturdy": "Build Quality",
    "design": "Design",
    "look": "Design",
    "looks": "Design",
    "weight": "Design",
    "ergonomics": "Design",
    "aesthetics": "Design",
    "price": "Price/Value",
    "value": "Price/Value",
    "value for money": "Price/Value",
    "price/value": "Price/Value",
    "cost": "Price/Value",
    "worth": "Price/Value",
    "sound": "Sound",
    "audio": "Sound",
    "speaker": "Sound",
    "speakers": "Sound",
    "mic": "Sound",
    "microphone": "Sound",
    "charging": "Charging",
    "charger": "Charging",
    "fast charging": "Charging",
    "wireless charging": "Charging",
    "delivery": "Delivery/Service",
    "shipping": "Delivery/Service",
    "packaging": "Delivery/Service",
    "service": "Delivery/Service",
    "customer service": "Delivery/Service",
    "delivery/service": "Delivery/Service",
    "support": "Delivery/Service",
    "warranty": "Delivery/Service",
}


def normalize_aspect_name(raw_aspect: str) -> str:
    """
    Normalize a model-returned aspect string into a canonical label when possible.

    If the aspect clearly represents a new concept outside the canonical list,
    preserve it cleanly in Title Case rather than dropping it.
    """
    cleaned = " ".join(raw_aspect.strip().split())
    lowered = cleaned.lower()
    if lowered in ASPECT_SYNONYMS:
        return ASPECT_SYNONYMS[lowered]

    # Partial keyword fallback (e.g. "rear camera" -> "Camera")
    for canonical in CANONICAL_ASPECTS:
        if canonical.lower() in lowered:
            return canonical

    return cleaned.title() if cleaned else "General"


SYSTEM_PROMPT = """You are an accurate Product Review Aspect-Based Sentiment Analyzer.
Given ONE customer review, extract every product aspect discussed and classify its sentiment.

Rules:
1. Return ONLY valid JSON matching this exact schema (no markdown fences, no commentary):
   {
     "aspects": [
       {
         "aspect": "<Aspect Name>",
         "sentiment": "Positive" | "Negative" | "Mixed",
         "evidence": "<exact short quote copied verbatim from the review>"
       }
     ]
   }
2. Prefer these canonical aspect names when applicable:
   Battery, Camera, Display, Performance, Software, Build Quality, Design, Price/Value, Sound, Charging, Delivery/Service.
   If a clear new aspect is discussed (e.g., "Fingerprint Sensor", "Thermals"), you may add it.
3. NEVER return "Not Mentioned". Omit any aspect not discussed in the review.
4. Use "Mixed" when the reviewer gives both praise and criticism for the same aspect.
5. Detect implicit aspects too (e.g., "lasts two full days" -> Battery, "too expensive for what it offers" -> Price/Value).
6. Every "evidence" string MUST be an exact substring copied from the review text.
"""


FEW_SHOT_EXAMPLES = """
Example 1 (Explicit multi-aspect):
Review: "The AMOLED screen is super bright outdoors, though the stereo speakers sound tinny at max volume."
Output:
{"aspects": [{"aspect": "Display", "sentiment": "Positive", "evidence": "AMOLED screen is super bright outdoors"}, {"aspect": "Sound", "sentiment": "Negative", "evidence": "stereo speakers sound tinny at max volume"}]}

Example 2 (Mixed sentiment on one aspect):
Review: "Daylight photos look crisp with natural colors, but night shots are grainy and blurry. Software feels clean."
Output:
{"aspects": [{"aspect": "Camera", "sentiment": "Mixed", "evidence": "Daylight photos look crisp with natural colors, but night shots are grainy and blurry"}, {"aspect": "Software", "sentiment": "Positive", "evidence": "Software feels clean"}]}

Example 3 (Implicit aspects):
Review: "I rarely carry a power bank anymore since it easily survives heavy travel days, yet paying $950 for plastic rails feels steep."
Output:
{"aspects": [{"aspect": "Battery", "sentiment": "Positive", "evidence": "easily survives heavy travel days"}, {"aspect": "Build Quality", "sentiment": "Negative", "evidence": "plastic rails"}, {"aspect": "Price/Value", "sentiment": "Negative", "evidence": "paying $950 for plastic rails feels steep"}]}
"""


def build_extraction_prompt(review_text: str) -> str:
    """Build the user prompt containing few-shot examples and the target review."""
    return (
        f"{FEW_SHOT_EXAMPLES.strip()}\n\n"
        "Now analyze this review and return ONLY valid JSON:\n"
        f'Review: "{review_text}"\n'
        "Output:"
    )
