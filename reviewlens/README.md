# AspectIQ: AI-Based Product Review Intelligence System

AspectIQ is an end-to-end **Aspect-Based Sentiment Analysis (ABSA)** platform for product reviews. Given raw customer review CSVs for one or more products, it cleans the text, uses a single reusable few-shot LLM prompt to extract **product aspects**, classifies each aspect as **Positive**, **Negative**, or **Mixed**, verifies a **verbatim supporting quote** as evidence, aggregates aspect-level sentiment, and visualizes side-by-side product comparisons and VADER baseline evaluations.

---

## Architecture Diagram

```mermaid
flowchart LR
    A[Raw Reviews CSV] --> B[Preprocessing<br/>HTML strip, <5w filter, dedup]
    B --> C[(SQLite / PostgreSQL)]
    C --> D[LLM Extraction<br/>Mock / Anthropic / Gemini<br/>3-Shot JSON + Caching]
    D --> E[Quote Verifier &<br/>Aspect Normalizer]
    E --> F[Aggregation Engine<br/>Pos/Neg/Mixed %, Net Score]
    E --> G[Evaluation Engine<br/>Gold Labels vs VADER]
    F --> H[React + Recharts Dashboard]
    G --> H
```

---

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy, SQLite (PostgreSQL via `DATABASE_URL`)
- **LLM Layer**: Provider-agnostic `LLMClient` supporting `mock` (offline rule-based), `anthropic` (Claude SDK), and `gemini` (`google-genai` SDK)
- **Baseline & Data**: `vaderSentiment`, `pandas`, `numpy`
- **Frontend**: React 18, Vite, Tailwind CSS, Recharts, Axios, React Router
- **Testing**: `pytest`

---

## Setup Instructions (Windows PowerShell)

### 1. Backend Setup
```powershell
cd reviewlens\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```
By default, `.env` sets `LLM_PROVIDER=mock`, so everything works offline with zero API keys.

### 2. Generate Sample Data & Run CLI Pipeline (Optional Quick Seed)
From the `reviewlens` root folder:
```powershell
python scripts\generate_sample_data.py
python scripts\run_pipeline_cli.py
```
This creates 300 clean reviews each for **NovaCam X1**, **VoltMax Pro**, and **ValueCore 5G** plus `backend\data\gold_labels.csv`, runs extraction in mock mode, and populates `backend\reviewlens.db`.

### 3. Start Backend Server
```powershell
cd reviewlens\backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --port 8000
```
Swagger API docs will be at `http://127.0.0.1:8000/docs`.

### 4. Frontend Setup & Start
In a second terminal:
```powershell
cd reviewlens\frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## Using Real LLM API Keys (Claude or Gemini)

1. **Google Gemini**: Get an API key from [Google AI Studio](https://aistudio.google.com/apikey). In `backend/.env`:
   ```env
   LLM_PROVIDER=gemini
   GEMINI_API_KEY=your_key_here
   GEMINI_MODEL=gemini-2.5-flash
   ```
2. **Anthropic Claude**: Get an API key from [Anthropic Console](https://console.anthropic.com/). In `backend/.env`:
   ```env
   LLM_PROVIDER=anthropic
   ANTHROPIC_API_KEY=your_key_here
   ANTHROPIC_MODEL=claude-3-5-haiku-latest
   ```
Never commit `.env` or `*.db` files (both are ignored in `.gitignore`).

---

## Using a Real Public Dataset (Amazon / Kaggle Smartphone Reviews)

1. Download a product review CSV (e.g. Kaggle Amazon Unlocked Mobile Phones or Flipkart Smartphone Reviews).
2. Rename or keep a column named `review_text` (or `text` / `review` — the upload endpoint also auto-detects those) and optionally `rating` and `source`.
3. Create a product in the ReviewLens Dashboard, open **Upload & Process**, select the CSV, inspect the Cleaning Report, and click **Run Analysis**.

---

## Live Demo Walkthrough

1. Open **Dashboard** (`/`) to see **NovaCam X1**, **VoltMax Pro**, and **ValueCore 5G** with review counts.
2. Open **Upload & Process** (`/upload`) to upload one of the CSVs in `backend/data/` and show the **Cleaning Report** (HTML tags stripped, `<5`-word rows dropped, duplicates removed) and live progress bar.
3. Click **NovaCam X1** (`/products/1`) to show **Camera** as its strongest aspect and **Price/Value** as its weakest, then click **Camera** to open the **evidence quote drawer** highlighting exact supporting snippets.
4. Open **Compare** (`/compare`), select all 3 phones, and point out the **grouped bar chart**, **radar chart**, and **Winner-per-Aspect** matrix (NovaCam wins Camera, VoltMax wins Battery, ValueCore wins Price/Value).
5. Open **Evaluation** (`/evaluation`) and click **Run Evaluation** to show LLM accuracy (>=85%) outperforming the review-level VADER baseline, confusion matrix, F1 table, and cost/time per 1,000 reviews.

---

## Running Tests

```powershell
cd reviewlens\backend
pytest -v
```

---

## Viva Q&A (15 Likely Examiner Questions & Short Answers)

1. **Why use an LLM with few-shot prompting instead of fine-tuning BERT?**
   Fine-tuning BERT requires hundreds of labeled training examples per product domain and breaks when new aspects appear. A single few-shot LLM prompt works zero-training across phones, laptops, or headphones and outputs structured JSON plus verbatim quotes.

2. **How do you prevent the LLM from hallucinating evidence quotes?**
   After parsing JSON, `verify_evidence_quote()` checks whether the quote exists in `clean_text` via exact case-insensitive substring matching, with a `difflib.SequenceMatcher` sliding-window fallback (`threshold=0.72`). Unverified quotes are flagged (`quote_verified=False`) in the database and UI.

3. **Why does the prompt forbid returning `"Not Mentioned"`?**
   Returning `"Not Mentioned"` for 10 unmentioned aspects per review wastes output tokens and increases formatting errors. Instead, `"Not Mentioned"` is derived mathematically in aggregation (`processed_reviews - mention_count`).

4. **How do you handle reviews that praise one part of an aspect and criticize another?**
   The prompt defines `"Mixed"` explicitly and demonstrates it in Few-Shot Example 2 (great daylight photos, grainy night shots -> `Camera: Mixed`).

5. **How do you handle implicit aspects where the feature name isn't written explicitly?**
   Few-Shot Example 3 trains the model to map indirect phrases (e.g., *"rarely carry a power bank"* -> `Battery`, *"paying $950"* -> `Price/Value`).

6. **How do you ensure valid JSON from an LLM?**
   We strip optional markdown fences (` ```json `), validate the payload with Pydantic v2 (`LLMExtractionOutput`), and retry up to `MAX_RETRIES` (default 3) with exponential backoff. If all retries fail, the review is marked `failed=True` so the batch never crashes.

7. **Why do you normalize aspect names?**
   Models may output `"screen"`, `"AMOLED display"`, or `"battery life"`. `normalize_aspect_name()` maps synonyms to canonical labels (`Display`, `Battery`) so aggregation doesn't fragment one feature across multiple rows, while still preserving genuinely new aspects.

8. **How is the Net Sentiment Score calculated?**
   `net_sentiment_score = (positive_count - negative_count) / total_mentions` for that aspect, producing a clean range from `-1.0` (all negative) to `+1.0` (all positive).

9. **Why does VADER underperform on aspect-based sentiment?**
   VADER is a bag-of-words lexicon that produces one polarity score for the entire review. On a review saying *"Great camera, terrible battery"*, VADER collapses both into one label and assigns it to every aspect, missing opposing aspect sentiments.

10. **How is system accuracy evaluated?**
    We compare extracted `(review_id, aspect, sentiment)` tuples against human-annotated `gold_labels.csv`, computing exact-match agreement %, per-class Precision/Recall/F1, Macro-F1, and a confusion matrix.

11. **How do you control API costs and speed for 1,000+ reviews?**
    Two mechanisms: (a) SHA-256 response caching keyed by `clean_text + prompt_version` avoids re-calling the LLM for identical reviews, and (b) `asyncio.Semaphore` processes reviews concurrently up to `CONCURRENCY`.

12. **What happens if a batch extraction job crashes halfway through?**
    Each review's result and `processed=True` flag are committed immediately to the database. Re-triggering `/analyze` resumes only `processed=False` reviews without repeating completed work.

13. **Why keep a `MockProvider` in the codebase?**
    `MockProvider` implements the same `LLMClient` interface using deterministic clause/keyword rules so demos, CI tests, and offline evaluations run reliably at $0 cost with no internet connection.

14. **How would you migrate from SQLite to PostgreSQL in production?**
    Simply update `DATABASE_URL` in `.env` (e.g., `postgresql+psycopg://user:pass@host/reviewlens`); SQLAlchemy handles the schema and queries identically.

15. **What are the main limitations of the current system?**
    Sarcasm can still challenge smaller models, `MockProvider` uses rule-based keyword matching rather than semantic understanding, and CSV uploads assume single-language (English) reviews unless translated upstream.
