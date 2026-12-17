"""Unit tests for the review preprocessing and cleaning pipeline."""

from app.services.preprocessing import clean_review_text, preprocess_reviews_batch


def test_clean_review_text_strips_html_and_noise():
    raw = "<p>The battery life is amazing!<br/>Great screen &amp; fast UI!!!</p> https://spam.example.com"
    clean, had_html, had_noise = clean_review_text(raw)

    assert had_html is True
    assert had_noise is True
    assert "<p>" not in clean
    assert "<br/>" not in clean
    assert "&amp;" not in clean
    assert "https://spam.example.com" not in clean
    assert "battery life is amazing" in clean


def test_preprocess_reviews_batch_filters_short_and_duplicates():
    rows = [
        {"review_text": "Too short", "rating": 5},
        {"review_text": "   ", "rating": 1},
        {"review_text": "<p>Great camera and super bright display for daily photos.</p>", "rating": 5},
        {"review_text": "Great camera and super bright display for daily photos.", "rating": 5},
        {"review_text": "Battery drains quickly during heavy gaming sessions outdoors.", "rating": 2},
    ]

    cleaned, report = preprocess_reviews_batch(rows)

    assert report.total_rows == 5
    assert report.kept == 2
    assert report.removed_empty_or_short == 2
    assert report.removed_duplicates == 1
    assert report.html_cleaned == 1
    assert len(cleaned) == 2
