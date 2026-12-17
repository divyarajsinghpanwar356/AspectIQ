# AspectIQ Architecture & Report Notes

## System Pipeline (Mermaid)

```mermaid
flowchart LR
    A[Raw Reviews CSV] --> B[Preprocessing Service<br/>HTML strip, <5w filter, dedup]
    B --> C[(SQLite / PostgreSQL<br/>reviews table)]
    C --> D{Hash Cache Hit?}
    D -- Yes --> F[Pydantic Validator &<br/>Aspect Normalizer]
    D -- No --> E[LLMClient<br/>Mock / Claude / Gemini<br/>Few-Shot Prompt]
    E --> F
    F --> G[Fuzzy Quote Verifier]
    G --> H[(aspect_sentiments table)]
    H --> I[Aggregation Engine<br/>Pos/Neg/Mixed %, Net Score]
    H --> J[Evaluation Engine<br/>vs Gold Labels & VADER]
    I --> K[React + Recharts Dashboard]
    J --> K
```

## Database Schema Overview

- `products(id, name, category, created_at)`
- `reviews(id, product_id, raw_text, clean_text, rating, source, processed, failed, error_message, created_at)`
- `aspect_sentiments(id, review_id, product_id, aspect, sentiment, evidence_quote, quote_verified, confidence, created_at)` (indexed on `product_id` and `aspect`)
- `gold_labels(id, review_id, aspect, sentiment)`
- `runs(id, product_id, provider, model, total_reviews, processed_reviews, failed_reviews, tokens_input, tokens_output, total_tokens, estimated_cost_usd, latency_seconds, status, error_message, created_at, completed_at)`
- `response_cache(id, cache_key, response_json, created_at)`
- `evaluation_runs(id, report_json, created_at)`

## Design Decisions for Viva Defense

1. **Single Domain-Agnostic Few-Shot Prompt**: Uses 3 worked examples (explicit, mixed, implicit) instead of fine-tuning separate models per product category.
2. **Derived `Not Mentioned`**: The LLM only returns aspects actually discussed in a review; `Not Mentioned` is computed in aggregation (`base_reviews - mention_count`), reducing output tokens and confusion.
3. **Resumable Batch Processing**: Each review commits independently (`processed=True`), so interrupted jobs pick up from the remaining reviews without re-spending API credits.
4. **Evidence Auditability**: Every aspect prediction requires a verbatim quote checked via substring + `SequenceMatcher` fuzzy matching (`quote_verified`).
