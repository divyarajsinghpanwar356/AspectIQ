"""
Synthetic sample dataset generator for ReviewLens.

Generates 3 smartphone review CSVs (~300 clean reviews each, plus realistic raw
noise like HTML tags, duplicates, and <5-word rows so preprocessing reports
meaningful cleaning metrics) and a matching `gold_labels.csv` (~150 human-style
labeled aspect-sentiment pairs) for evaluation.

Usage:
    python scripts/generate_sample_data.py
"""

from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

# Allow importing backend preprocessing helper so gold_labels review_ids stay exact.
ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = BACKEND_DIR / "data"
sys.path.insert(0, str(BACKEND_DIR))

from app.services.preprocessing import preprocess_reviews_batch  # noqa: E402


SEED = 42


# Each snippet is (clause_text, aspect, true_sentiment)
SNIPPETS_BY_PRODUCT = {
    "NovaCam X1": {
        "Camera": [
            ("The camera captures crisp daylight photos with natural skin tones", "Positive"),
            ("Portrait photos look amazing with sharp edge detection and rich colors", "Positive"),
            ("Night mode photos are super sharp and bright without noise", "Positive"),
            ("Video stabilization on the rear lens is superb and reliable", "Positive"),
            ("Daylight photos look crisp, but night shots are grainy and blurry", "Mixed"),
            ("Selfie camera is decent outdoors yet struggles in dim rooms", "Mixed"),
        ],
        "Display": [
            ("The AMOLED screen is super bright outdoors even under sunlight", "Positive"),
            ("Colors on the 120Hz display look vibrant and smooth", "Positive"),
            ("Screen brightness drops slightly at steep angles, though indoor viewing is nice", "Mixed"),
        ],
        "Battery": [
            ("Battery easily lasts all day with moderate social media use", "Positive"),
            ("Battery drains fast when shooting 4K video and dies by evening", "Negative"),
            ("Rarely carry a power bank on light days, though heavy gaming drains it fast", "Mixed"),
            ("Battery life is mediocre and requires a midday top up", "Negative"),
        ],
        "Performance": [
            ("App switching is snappy and smooth with zero lag", "Positive"),
            ("Gaming is smooth at first, though the chip heats up after twenty minutes", "Mixed"),
            ("Processor handles multitasking well without stutters", "Positive"),
        ],
        "Software": [
            ("Software feels clean with no bloatware and timely updates", "Positive"),
            ("UI is clean, although a couple of camera app glitches popped up", "Mixed"),
        ],
        "Build Quality": [
            ("Solid aluminum frame feels sturdy and premium in hand", "Positive"),
            ("Glass back looks sleek, though it feels slippery without a case", "Mixed"),
        ],
        "Design": [
            ("Fits nicely in one hand and looks sleek with thin bezels", "Positive"),
            ("Lightweight ergonomic design makes long reading sessions comfortable", "Positive"),
        ],
        "Price/Value": [
            ("Paying $999 feels steep and overpriced for the base storage", "Negative"),
            ("Too expensive compared to mid-range rivals with similar specs", "Negative"),
            ("Great camera hardware, but the price tag is hard to justify", "Negative"),
            ("Worth it if you prioritize photography, though still expensive", "Mixed"),
        ],
        "Sound": [
            ("Stereo speakers are loud and crisp for podcasts", "Positive"),
            ("Speaker audio sounds slightly tinny at maximum volume", "Negative"),
        ],
        "Charging": [
            ("Fast charging gets you from zero to eighty percent in half an hour", "Positive"),
            ("No charger in the box was disappointing at this price", "Negative"),
        ],
        "Delivery/Service": [
            ("Package arrived on time and was well packed", "Positive"),
        ],
    },
    "VoltMax Pro": {
        "Battery": [
            ("Battery easily survives two full days of heavy travel without a power bank", "Positive"),
            ("Incredible screen on time that lasts all day even with GPS navigation", "Positive"),
            ("Best battery backup I have ever used on an Android phone", "Positive"),
            ("I rarely carry a power bank anymore since it lasts two days straight", "Positive"),
        ],
        "Charging": [
            ("Fast charging fills the huge battery surprisingly fast", "Positive"),
            ("Included 65 watt charger is super fast and reliable", "Positive"),
            ("Wireless charging is nice to have, though wired fast charge is much faster", "Mixed"),
        ],
        "Performance": [
            ("Processor is blazing fast and runs heavy games with zero lag", "Positive"),
            ("Multitasking feels snappy and responsive all day", "Positive"),
            ("Great gaming speed, though it heats up slightly under sustained load", "Mixed"),
        ],
        "Camera": [
            ("Daylight photos look sharp, but night shots are grainy and blurry", "Mixed"),
            ("Camera focuses slowly indoors and video looks washed out", "Negative"),
            ("Pictures are average and disappointing in low light", "Negative"),
            ("Main lens is decent in sun, yet zoom photos look blurry", "Mixed"),
        ],
        "Display": [
            ("Large 120Hz OLED display is bright and smooth for streaming", "Positive"),
            ("Display colors look good, though brightness struggles in direct sunlight", "Mixed"),
        ],
        "Design": [
            ("Heavy and bulky in a jeans pocket because of the giant battery", "Negative"),
            ("Feels bulky for one hand use, although the matte back looks nice", "Mixed"),
        ],
        "Build Quality": [
            ("Sturdy build quality feels durable enough for outdoor work", "Positive"),
        ],
        "Software": [
            ("Clean interface with helpful battery management features", "Positive"),
            ("Software has a few preinstalled bloatware apps that are annoying", "Negative"),
        ],
        "Price/Value": [
            ("Fair price for a battery powerhouse and solid performance", "Positive"),
            ("Value is good overall, though the camera lags behind the price", "Mixed"),
        ],
        "Sound": [
            ("Loud stereo speakers with decent bass for movies", "Positive"),
        ],
        "Delivery/Service": [
            ("Fast shipping and responsive customer support when I asked about warranty", "Positive"),
        ],
    },
    "ValueCore 5G": {
        "Price/Value": [
            ("Unbeatable deal and an absolute steal at this affordable budget price", "Positive"),
            ("Best value for money phone I have bought this year", "Positive"),
            ("Super affordable price without cutting corners on daily essentials", "Positive"),
            ("Great bargain that easily beats phones costing twice as much", "Positive"),
        ],
        "Software": [
            ("Clean Android software with zero bloatware and smooth animations", "Positive"),
            ("Software feels snappy and easy to navigate out of the box", "Positive"),
        ],
        "Display": [
            ("Bright AMOLED screen with punchy colors at a budget price", "Positive"),
            ("Smooth 120Hz screen is great indoors, though dim under harsh sunlight", "Mixed"),
        ],
        "Battery": [
            ("Solid all day battery life for calls, messaging, and browsing", "Positive"),
            ("Battery holds up well on Wi-Fi, yet drains faster on 5G", "Mixed"),
        ],
        "Performance": [
            ("Snappy for everyday apps, though heavy gaming lags and drops frames", "Mixed"),
            ("Smooth multitasking for social apps and email", "Positive"),
            ("Struggles and stutters with demanding 3D games", "Negative"),
        ],
        "Build Quality": [
            ("Plastic back feels flimsy and creaks slightly near the frame", "Negative"),
            ("Lightweight plastic build feels cheap compared to glass rivals", "Negative"),
            ("Plastic rails are lightweight, though durability feels average", "Mixed"),
        ],
        "Sound": [
            ("Single speaker sounds tinny and muffled in noisy rooms", "Negative"),
            ("Speaker volume is weak for hands-free calls", "Negative"),
        ],
        "Camera": [
            ("Decent daylight camera, though night photos are grainy and slow", "Mixed"),
            ("Good enough photos for social media in bright light", "Positive"),
        ],
        "Design": [
            ("Slim lightweight design fits comfortably in any pocket", "Positive"),
        ],
        "Charging": [
            ("Takes forever to charge with the slow inbox adapter", "Negative"),
            ("Charging speed is decent overnight, though slow for quick top ups", "Mixed"),
        ],
        "Delivery/Service": [
            ("Box arrived slightly dented, though the phone inside worked fine", "Mixed"),
            ("Shipping was delayed by two days without helpful support updates", "Negative"),
        ],
    },
}


# Aspect weights per product so realistic review distributions match strengths
PRODUCT_ASPECT_WEIGHTS = {
    "NovaCam X1": {
        "Camera": 5, "Display": 3, "Battery": 3, "Price/Value": 3,
        "Performance": 2, "Software": 2, "Build Quality": 2, "Design": 2,
        "Sound": 1, "Charging": 1, "Delivery/Service": 1,
    },
    "VoltMax Pro": {
        "Battery": 5, "Charging": 4, "Performance": 3, "Camera": 3,
        "Design": 2, "Display": 2, "Software": 2, "Price/Value": 2,
        "Build Quality": 1, "Sound": 1, "Delivery/Service": 1,
    },
    "ValueCore 5G": {
        "Price/Value": 5, "Build Quality": 3, "Sound": 3, "Software": 3,
        "Performance": 3, "Display": 2, "Battery": 2, "Camera": 2,
        "Charging": 2, "Design": 1, "Delivery/Service": 1,
    },
}


PRODUCT_FILES = [
    ("NovaCam X1", "phone_a_novacam_x1.csv"),
    ("VoltMax Pro", "phone_b_voltmax_pro.csv"),
    ("ValueCore 5G", "phone_c_valuecore_5g.csv"),
]


def _pick_rating(sentiments: list[str], rng: random.Random) -> int:
    """Choose a plausible 1-5 star rating correlated with clause sentiments."""
    score = 3.2
    for s in sentiments:
        if s == "Positive":
            score += 0.7
        elif s == "Negative":
            score -= 0.9
    score += rng.uniform(-0.4, 0.4)
    return max(1, min(5, round(score)))


def build_raw_rows_for_product(
    product_name: str, target_clean_count: int = 300, seed_offset: int = 0
) -> tuple[list[dict], list[list[tuple[str, str]]]]:
    """
    Generate raw CSV rows (including realistic dirty rows) and remember the
    intended aspect-sentiment pairs for gold-label sampling.
    """
    rng = random.Random(SEED + seed_offset)
    snippets_map = SNIPPETS_BY_PRODUCT[product_name]
    weights_map = PRODUCT_ASPECT_WEIGHTS[product_name]
    aspects = list(weights_map.keys())
    weights = [weights_map[a] for a in aspects]

    raw_rows: list[dict] = []
    # Track expected labels by lowercase clean_text signature
    labels_by_raw_index: list[list[tuple[str, str]]] = []
    seen_texts: set[str] = set()

    fillers = [
        "After two weeks of daily use here is my honest take.",
        "I switched from my older phone last month.",
        "Bought this online during the weekend sale.",
        "Using it mostly for work, travel, and streaming.",
        "Overall this has been my daily driver for three weeks.",
    ]

    clean_generated = 0
    attempts = 0
    while clean_generated < target_clean_count and attempts < target_clean_count * 10:
        attempts += 1
        num_aspects = rng.choices([2, 3], weights=[0.6, 0.4])[0]
        chosen_aspects: list[str] = []
        while len(chosen_aspects) < num_aspects:
            cand = rng.choices(aspects, weights=weights, k=1)[0]
            if cand not in chosen_aspects:
                chosen_aspects.append(cand)

        parts: list[str] = []
        pair_labels: list[tuple[str, str]] = []
        for asp in chosen_aspects:
            clause, sentiment = rng.choice(snippets_map[asp])
            parts.append(clause + ".")
            pair_labels.append((asp, sentiment))

        # Add a short neutral lead-in on some rows for realistic variety
        if rng.random() < 0.45:
            parts.insert(0, rng.choice(fillers))

        text = " ".join(parts)
        norm = text.lower()
        if norm in seen_texts:
            continue
        seen_texts.add(norm)

        # Inject occasional HTML tags / entities on ~6% of rows so cleaning report shows HTML cleaned
        raw_text = text
        if rng.random() < 0.06:
            raw_text = f"<p>{text.replace('. ', '.<br/>')}</p> &amp; verified buyer"

        rating = _pick_rating([s for _, s in pair_labels], rng)
        source = rng.choice(["amazon_verified", "flipkart_buyer", "tech_forum"])
        raw_rows.append({"review_text": raw_text, "rating": rating, "source": source})
        labels_by_raw_index.append(pair_labels)
        clean_generated += 1

    # Add realistic noise rows (5 short/empty rows + 5 exact duplicates) to exercise preprocessing
    noise_rows = [
        {"review_text": "Good phone", "rating": 5, "source": "amazon_verified"},
        {"review_text": "Ok.", "rating": 3, "source": "flipkart_buyer"},
        {"review_text": "", "rating": 4, "source": "amazon_verified"},
        {"review_text": "Nice device overall", "rating": 4, "source": "tech_forum"},
        {"review_text": "   ", "rating": 2, "source": "amazon_verified"},
    ]
    for nr in noise_rows:
        raw_rows.insert(rng.randint(0, len(raw_rows)), nr)
    for _ in range(5):
        dup = dict(raw_rows[rng.randint(0, min(40, len(raw_rows) - 1))])
        raw_rows.append(dup)

    return raw_rows, labels_by_raw_index


def main() -> None:
    """Generate sample CSVs for 3 phones and matching gold_labels.csv."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    gold_candidates: list[tuple[int, str, str]] = []
    running_review_id = 0

    for idx, (product_name, filename) in enumerate(PRODUCT_FILES):
        raw_rows, _ = build_raw_rows_for_product(
            product_name, target_clean_count=300, seed_offset=idx * 101
        )
        csv_path = DATA_DIR / filename
        with csv_path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["review_text", "rating", "source"])
            writer.writeheader()
            writer.writerows(raw_rows)

        # Simulate exact preprocessing so we know the resulting review IDs when loaded in order
        cleaned, report = preprocess_reviews_batch(raw_rows)
        print(
            f"Generated {csv_path.name}: raw={report.total_rows}, clean={report.kept}, "
            f"short_removed={report.removed_empty_or_short}, dups_removed={report.removed_duplicates}"
        )

        # Recover true aspect-sentiment pairs from snippet lookup for clean reviews
        snippets_map = SNIPPETS_BY_PRODUCT[product_name]
        for rec in cleaned:
            running_review_id += 1
            text_lower = rec.clean_text.lower()
            matched_pairs: list[tuple[str, str]] = []
            for aspect, pairs in snippets_map.items():
                for clause, sentiment in pairs:
                    if clause.lower() in text_lower:
                        matched_pairs.append((aspect, sentiment))
                        break
            if matched_pairs:
                # Sample ~20% of clean reviews (total ~150+ pairs across 3 phones) for gold_labels
                if running_review_id % 6 == 0:
                    for asp, sent in matched_pairs:
                        gold_candidates.append((running_review_id, asp, sent))

    # Keep ~160 gold label pairs cleanly capped
    gold_path = DATA_DIR / "gold_labels.csv"
    with gold_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["review_id", "aspect", "sentiment"])
        for rid, asp, sent in gold_candidates[:165]:
            writer.writerow([rid, asp, sent])

    print(f"Generated {gold_path.name} with {min(len(gold_candidates), 165)} labeled pairs.")


if __name__ == "__main__":
    main()
