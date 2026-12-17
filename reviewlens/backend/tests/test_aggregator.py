"""Unit tests for aspect-level aggregation math."""

from types import SimpleNamespace

from app.services.aggregator import compute_aspect_summaries


def test_compute_aspect_summaries_percentages_and_net_score():
    rows = [
        SimpleNamespace(
            id=1, aspect="Battery", sentiment="Positive",
            evidence_quote="lasts all day", quote_verified=True,
        ),
        SimpleNamespace(
            id=2, aspect="Battery", sentiment="Positive",
            evidence_quote="great battery backup", quote_verified=True,
        ),
        SimpleNamespace(
            id=3, aspect="Battery", sentiment="Negative",
            evidence_quote="drains fast", quote_verified=True,
        ),
        SimpleNamespace(
            id=4, aspect="Battery", sentiment="Mixed",
            evidence_quote="good on wifi, drains on 5g", quote_verified=True,
        ),
    ]

    summaries = compute_aspect_summaries(rows, base_review_count=10)
    assert len(summaries) == 1

    bat = summaries[0]
    assert bat.aspect == "Battery"
    assert bat.mention_count == 4
    assert bat.not_mentioned_count == 6
    assert bat.positive_pct == 50.0
    assert bat.negative_pct == 25.0
    assert bat.mixed_pct == 25.0
    # net = (2 - 1) / 4 = 0.25
    assert bat.net_sentiment_score == 0.25
    assert bat.top_positive_quotes == ["lasts all day", "great battery backup"]
    assert bat.top_negative_quotes == ["drains fast"]
