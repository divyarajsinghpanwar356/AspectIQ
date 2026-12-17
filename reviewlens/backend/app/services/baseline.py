"""
Lexicon baseline using VADER (Valence Aware Dictionary and sEntiment Reasoner).

Unlike our LLM aspect-based pipeline, VADER computes a single document-level
compound polarity score per review. We map that review-level sentiment to
Positive / Negative / Mixed and apply it uniformly to all aspects in the review
to demonstrate why document-level lexicons miss mixed-aspect nuances.
"""

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


_analyzer = SentimentIntensityAnalyzer()


def classify_review_vader(text: str) -> str:
    """
    Classify a review as Positive, Negative, or Mixed using VADER compound score.

    Thresholds:
    - compound >= 0.05  -> Positive
    - compound <= -0.05 -> Negative
    - otherwise         -> Mixed
    """
    if not text or not text.strip():
        return "Mixed"
    scores = _analyzer.polarity_scores(text)
    compound = scores.get("compound", 0.0)
    if compound >= 0.05:
        return "Positive"
    if compound <= -0.05:
        return "Negative"
    return "Mixed"
