# Daily Brew — Implementation Plan

**Assignment:** Tech Intern take-home — Part B (mandatory) + Part C (chosen over Part A)
**Started:** 2026-12-02
**Budget:** 5 days, 12–15 hours
**Current phase:** Part B only. Part C is designed here but not started.

---

## 1. What we are building

| Part | Status | Deliverable |
|---|---|---|
| **B — Brew Buddy** | In progress | A cheaper version of the support bot, plus an honest baseline-vs-improved table |
| **C — Order tool** | Not started | Internal "Where is my order?" tool for the support team |

Plus repo requirements that are scored on their own:

- `AGENTS.md` — instructions given to the AI tool
- `ai-logs/` — raw AI session transcripts
- `AI_NOTES.md` — 3 AI mistakes caught + 1 decision made against the AI
- `README.md` — run in under 5 minutes, results, next steps
- `.env.example` — keys never committed
- 5-minute video walkthrough

---

## 2. What is actually being scored

1. Does it run, and does it do what it says?
2. Are the numbers honest and clearly measured?
3. Do you understand your own code and the choices behind it?
4. How well did you use and check the AI tools?
5. Did you build on the starter code and given data, and add good ideas?

**Rule that follows from this:** a small thing done well beats a big thing half done. No auth, no deployment, no dashboards, no vector database.

---

## 3. Repository layout

```
daily-brew/
├── PLAN.md                       # this file
├── AGENTS.md                     # AI tool instructions and conventions
├── AI_NOTES.md                   # written at the end, from real session events
├── README.md                     # written at the end
├── .env.example                  # OPENROUTER_API_KEY placeholder
├── .gitignore                    # must include .env
├── ai-logs/                      # raw exported sessions
│
├── part-b-brew-buddy/
│   ├── kb/                       # kb-001.md … kb-017.md
│   ├── baseline.py               # given starter code, frozen
│   ├── improved.py               # retrieval + skip-LLM + cache
│   ├── llm.py                    # single OpenRouter client
│   ├── preflight.py              # setup check + one-request smoke test
│   ├── retriever.py              # BM25 + Hinglish aliases
│   ├── report.py                 # builds the comparison table
│   ├── requirements.txt
│   ├── eval/
│   │   ├── questions.txt         # 15 questions
│   │   ├── expected.md           # what a good answer must contain
│   │   └── scores.csv            # hand scoring, filled after runs
│   ├── logs/calls.jsonl          # one line per API attempt
│   ├── results_baseline.json
│   └── results_improved.json
│
└── part-c-order-tool/            # not started
    ├── docker-compose.yml
    ├── seed.py
    ├── data/ (orders.csv, tickets.csv)
    ├── backend/  (Java 21 + Spring Boot)
    └── frontend/ (React + Vite + TypeScript)
```

---

## 4. Part B — design

### 4.1 Knowledge base (`kb/`)

- 17 entries: the 5 given (`kb-001` … `kb-005`, **verbatim**) plus 12 of our own (`kb-006` … `kb-017`).
- One file per entry, UTF-8, with YAML frontmatter:

```
---
id: kb-006
topic: products
---
Body text, 2–3 sentences.
```

- Controlled topic vocabulary: `storage`, `brewing`, `caffeine`, `health-safety`, `orders`, `products`, `offers`, `shipping`, `returns`, `payments`.
- Entries stay short. Longer entries mean more tokens and a worse cost story.
- Product prices in the KB must match the sample `orders.csv` data (Cold Brew 6-pack ₹540, Beans 250 g ₹399, Instant Coffee ₹249).

### 4.2 Baseline (`baseline.py`)

- The given starter code, **unchanged**, except `call_llm()`, which delegates to `llm.py`.
- It sends the whole knowledge base every time. This is the control group.
- Once it has run, it is frozen. If it changes, the comparison is invalid.

### 4.3 Improved version (`improved.py`)

Main technique: **retrieval** — send the top 3 KB entries instead of the whole KB.

Why retrieval: it is the only technique that cuts *input* tokens, which is where almost all the cost is. Model routing only helps some questions; caching only helps repeats; skipping the LLM only covers order-status.

Bonuses (cheap, additive):

- **Skip the LLM for order-status questions** → fixed "share your order number / handing you to support" reply, zero tokens.
- **Cache** → identical or near-identical questions reuse the stored answer.

Two safety nets so quality cannot drop:

1. **Always-on policy block.** "Never give medical advice" and "if the answer is not in the knowledge base, say you are not sure and offer the support team" live in the **system prompt**, not in the KB. Otherwise retrieval can skip `kb-003` and the bot gives medical advice.
2. **Low-confidence fallback.** If the best BM25 score is below a threshold, send the full KB. Rare, so cost stays low, but answers never get worse.

**Hinglish handling:** BM25 matches English words, so "kitne din chalega" will not match "7 days". A small alias map normalises Hinglish before scoring (`kitne din` → how long, `kahan` → where, `paisa` → refund, `order` → order status). Without this, 2 of the 15 questions fail for the wrong reason.

### 4.4 LLM layer (`llm.py`) — OpenRouter

Single source of truth. Both versions import it, so settings cannot drift.

| Setting | Value |
|---|---|
| Base URL | `https://openrouter.ai/api/v1` |
| Model | `nvidia/nemotron-3-ultra-550b-a55b:free` |
| Auth | `OPENROUTER_API_KEY` from `.env` |
| Temperature | `0.0` |
| top_p | `1.0` |
| max_tokens | `400` |
| stream | `false` |
| timeout | `60s` |
| retries | max 5, exponential backoff + jitter |

Model and base URL are **constants in `llm.py`**, not env vars. Only the key is environment-driven.

### 4.5 Fairness rules

1. One module, one config, imported by both versions.
2. Every results file records `model`, `base_url` and the full settings object.
3. `report.py` refuses to build the table if the two runs disagree on model or settings.
4. Switching models means re-running **both** versions. Never one.

### 4.6 Measurement

- Capture `usage.prompt_tokens` and `usage.completion_tokens` from the response. Never estimate.
- Also store `usage.total_tokens`, `finish_reason`, latency and the served model.
- `finish_reason == "length"` is logged as a truncation flag; a truncated answer is a bad answer.
- Missing `usage` → retry once, then abort loudly. Never write `0`.
- Averages are computed over successful calls only, and reported with "N/15 succeeded".
- Answers are scored **by hand** against `eval/expected.md`. Good/bad per question.

Required table:

| Version | Avg input tokens | Avg output tokens | Est. cost per 1,000 (₹) | Avg latency (s) | Good answers (of 15) |
|---|---|---|---|---|---|
| Baseline | | | | | |
| Mine | | | | | |

### 4.7 Cost reporting — two rows, not one

The model is free, so actual spend is ₹0 for both versions and the cost column shows nothing. So report:

- **Actual spend:** ₹0 / ₹0 (free tier).
- **Normalised cost:** the same token counts priced at a paid reference model's published rates, so the token reduction is visible as money.

Formula, stated in the README:

```
cost per 1000 = (avg_in / 1_000_000 × price_in
               + avg_out / 1_000_000 × price_out) × 1000
```

Include the reference model's prices and the USD→₹ rate used.

### 4.8 Error and rate-limit handling

| Situation | Detection | Behaviour |
|---|---|---|
| Rate limited | 429 | honour `Retry-After`, else backoff 2→4→8→16 s with jitter, max 5 tries |
| Provider hiccup | 5xx / timeout | same backoff, max 3 tries |
| Bad key | 401 | stop immediately |
| No credits | 402 | stop immediately |
| Wrong model slug | 404 / 400 | stop immediately, print the slug |
| Blocked content | 403 | log, mark failed, continue |
| Still failing | — | record as `failed` with the error, **continue the run** |

Resilience: sequential calls only, ~1–2 s delay between calls, incremental save after every question, resume mode that skips already-answered questions, and one line per attempt in `logs/calls.jsonl`.

### 4.9 Pre-flight checks

1. `python preflight.py --check` — verifies `.env`, KB count (17), question count (15), and that `nvidia/nemotron-3-ultra-550b-a55b:free` is still listed in the OpenRouter catalogue. No generation calls.
2. `python preflight.py --smoke` — one real request; confirms text comes back and `usage` is not null.
3. Only then run all 15.

---

## 5. Part C — design (not started)

Java 21 + Spring Boot 3.4 + PostgreSQL 16 (Docker Compose), React + Vite + TypeScript frontend.

- **Data:** `seed.py` generates ~1,000 orders and ~30 tickets, keeping the original CSV columns exactly (10 order columns, 6 ticket columns). Repeat customers, multiple open tickets, some `shipped` orders older than 7 days.
- **Schema:** `schema.sql` creates tables and indexes; entities validate against it (`ddl-auto=validate`). `order_id`, `customer_phone`, `pincode`, `awb` are all `varchar` — no leading-zero loss.
- **Seeding:** an `ApplicationRunner` loads the CSVs on boot if the tables are empty. No manual SQL.
- **Features:** search by phone / order ID / AWB → resolve to the customer → all their orders, newest first; open-ticket queue with latest order and an editable suggested reply; two flags (shipped > 7 days, > 1 open ticket).
- **README answer:** Postgres B-tree index is O(log n) — fine at 1 lakh orders. Show `EXPLAIN ANALYZE` output as proof.
- **Known assumption:** the CSV has no `shipped_at`, so `created_at` is the proxy for "shipped more than 7 days ago". Stated in the README.

---

## 6. Dependencies

**Part B:** `openai` (OpenAI-compatible client for OpenRouter), `python-dotenv`, `rank_bm25` (optional — BM25 can be hand-written).

**Part C backend:** `spring-boot-starter-web`, `spring-boot-starter-data-jpa`, `spring-boot-starter-validation`, `postgresql` driver, `spring-boot-starter-test`. No Lombok, no Flyway.

**Part C frontend:** `react`, `react-dom`, `vite`, `@vitejs/plugin-react`, `typescript`, `@types/react`, `@types/react-dom`. No axios, no router, no UI kit.

**Infra:** Docker Desktop with `postgres:16-alpine`.

---

## 7. Schedule

| Day | Work |
|---|---|
| 1 | Repo + AGENTS.md + KB + questions + expected → pre-flight → run **baseline** |
| 2 | Retrieval + Hinglish aliases + skip-LLM + cache → run improved → tune |
| 3 | Hand-score, table, cost formula, README Part B. Start Part C: seed → docker → Spring Boot skeleton |
| 4 | Part C backend complete → React frontend → wire up |
| 5 | Tests, `EXPLAIN ANALYZE`, `AI_NOTES.md`, README polish, video |

---

## 8. Risks and traps

1. Improving or editing `baseline.py` after the run.
2. Losing the medical rule because retrieval skipped `kb-003`.
3. Hinglish questions failing on retrieval, then being scored as model failures.
4. Estimated instead of reported token counts.
5. Writing `0` when `usage` is missing.
6. An all-zero cost column.
7. Silent model swap between the two runs.
8. Parallel API calls on a free tier.
9. Fabricated `AI_NOTES.md` — it is asked about in the live round.
10. Letting Part C scaffolding eat Part B time.

---

## 9. Progress tracker

| Step | Status |
|---|---|
| PLAN.md | done |
| AGENTS.md | done |
| KB — 17 entries | done |
| eval/questions.txt + expected.md | done |
| `.env.example`, `.gitignore` | pending |
| `llm.py` (OpenRouter client) | pending |
| `baseline.py` run | pending |
| `retriever.py` + `improved.py` | pending |
| Measurement + report table | pending |
| README, AI_NOTES, ai-logs, video | pending |
| Part C | not started |
