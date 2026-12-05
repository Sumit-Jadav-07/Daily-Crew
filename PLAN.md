# Daily Brew — Implementation Plan

**Assignment:** Tech Intern take-home — Part B (mandatory) + Part C (chosen over Part A)
**Started:** 2026-12-02
**Budget:** 5 days, 12–15 hours
**Current phase:** Part B and Part C done. Remaining: `ai-logs/` exports and the walkthrough video.

---

## 1. What we are building

| Part | Status | Deliverable |
|---|---|---|
| **B — Brew Buddy** | Done | A cheaper version of the support bot, plus an honest baseline-vs-improved table |
| **C — Order tool** | Done | Internal "Where is my order?" tool for the support team |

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
├── .env.example                  # API key placeholders, no real keys
├── .gitignore                    # must include .env
├── ai-logs/                      # raw exported sessions
│
├── part-b-brew-buddy/
│   ├── kb/                       # kb-001.md … kb-017.md
│   ├── baseline.py               # given starter code, frozen
│   ├── improved.py               # retrieval + skip-LLM + cache
│   ├── llm.py                    # single OpenAI-compatible client (NVIDIA)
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
└── part-c-order-tool/            # done
    ├── pom.xml                   # Java 21 + Spring Boot 3.5, Maven
    ├── seed.py                   # deterministic data generator
    ├── validate.py               # data sanity checks
    ├── bench.py                  # 1 lakh row search timing
    ├── data/
    │   ├── given/                # 4 orders + 2 tickets, verbatim from the PDF
    │   ├── orders.csv            # ~1,000 rows
    │   └── tickets.csv           # ~30 rows
    └── src/main/
        ├── java/com/dailybrew/ordertool/
        └── resources/            # schema.sql, application.properties, static/
```

---

## 4. Part B — design

### 4.1 Knowledge base (`kb/`)

- 18 entries: the 5 given (`kb-001` … `kb-005`, **verbatim**) plus 13 of our own (`kb-006` … `kb-018`).
- `kb-018` was added **after** the first baseline run, on purpose: the KB had no answer for the Q09 pin-code trap, so the baseline hallucinated one. Adding it fixes both versions fairly, which is why the baseline has to be re-run. See `eval/baseline_review.md`.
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

### 4.4 LLM layer (`llm.py`) — NVIDIA (OpenAI-compatible)

Single source of truth. Both versions import it, so settings cannot drift.

| Setting | Value |
|---|---|
| Base URL | `https://integrate.api.nvidia.com/v1` |
| Model | `nvidia/nemotron-3-ultra-550b-a55b` |
| Auth | `NVIDIA_API_KEY` from `.env` |
| Temperature | `0.0` |
| top_p | `1.0` |
| max_tokens | `400` |
| stream | `false` |
| timeout | `60s` |
| retries | max 5, exponential backoff + jitter |

Model and base URL are **constants in `llm.py`**, not env vars. Only the key is environment-driven.

**Provider history:** the baseline ran on OpenRouter's free tier, which serves the same model slug. The improved stages moved to NVIDIA's own API after OpenRouter's 50-requests-a-day cap killed a run mid-way. It is the same model, verified by identical `prompt_tokens` on the same prompts (Q03 313, Q06 329, Q14 317 on both hosts), so token counts and quality are comparable; latency is not. The root README and `AI_NOTES.md` record the switch.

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

1. `python preflight.py --check` — verifies `.env`, KB count (18), question count (15), and that `nvidia/nemotron-3-ultra-550b-a55b` is still listed by the provider in `llm.py`. No generation calls.
2. `python preflight.py --smoke` — one real request; confirms text comes back and `usage` is not null.
3. Only then run all 15.

---

## 5. Part C — design

Java 21 + Spring Boot 3.5 + Maven, **SQLite** as the store, and plain HTML/CSS/JS served from Spring Boot's `static/` folder. No Postgres, no Docker, no React, no npm.

**Why this changed from the earlier plan:** the brief calls SQLite a bonus, the tool has to run on one machine for a live demo, and dropping Postgres + Docker + a React build removes three failure points from the "runs in under 5 minutes" requirement. Java + Spring Boot stays because it is the primary stack.

### 5.1 Data

- `data/given/orders.csv` (4 rows) and `data/given/tickets.csv` (2 rows) are the assignment's sample data, **verbatim**. They are never edited.
- `seed.py` reads the given rows and writes `data/orders.csv` (~1,000 rows) and `data/tickets.csv` (~30 rows) from a **fixed seed and fixed anchor date**, so the same files come out every run. Columns are exactly the assignment's: 10 order columns, 6 ticket columns.
- Generated data is realistic rather than uniform: repeat customers, statuses that are plausible for the order's age, `packed` rows with no courier/AWB, phones that overflow `int32`, and guaranteed instances of both flags.
- `validate.py` asserts the output is sane: row counts, `price × quantity == total`, no AWB on `packed`, unique AWBs, given rows unchanged, both flags non-empty.
- **Known assumption:** the CSV has no `shipped_at`, so `created_at` is the proxy for "shipped more than 7 days ago". Stated in the README and shown in the UI.

### 5.2 Schema and access

- `schema.sql` in `src/main/resources` owns the schema and runs on boot. `ddl-auto` is not used at all.
- `spring-boot-starter-jdbc` + `JdbcTemplate`, **not JPA**. Hibernate needs a community SQLite dialect and `ddl-auto=validate` is unreliable against SQLite; plain JDBC keeps `schema.sql` as the single source of truth.
- `order_id`, `customer_phone`, `pincode`, `awb` are `TEXT`. Phones like `9876500011` overflow `int32`, AWBs are alphanumeric, and pincodes are identifiers, not quantities.
- Indexes: `orders(customer_phone, created_at DESC)`, unique partial `orders(awb) WHERE awb IS NOT NULL`, `orders(status, created_at)`, `tickets(customer_phone, status)`, `tickets(status, created_at)`.

### 5.3 Features

- **Search** — one box, auto-detects phone / order ID / AWB, resolves to the customer, returns all their orders newest first, and says which key matched.
- **Open-ticket queue** — each open ticket with the customer's latest order and an editable suggested reply keyed on that order's status (`packed`, `shipped`, `delivered`, `returned`). Editing is client-side only; nothing is persisted.
- **Flags** — `shipped` and older than 7 days while not delivered; customers with more than 1 open ticket.

### 5.4 Seeding at runtime

An `ApplicationRunner` loads the two CSVs if the tables are empty. No manual SQL step.

---

## 6. Dependencies

**Part B:** `openai` (OpenAI-compatible client; final runs on NVIDIA), `python-dotenv`, `rank_bm25` (optional — BM25 can be hand-written).

**Part C backend:** `spring-boot-starter-web`, `spring-boot-starter-jdbc`, `org.xerial:sqlite-jdbc`, `spring-boot-starter-test`. No JPA, no Lombok, no Flyway, no Docker.

**Part C frontend:** plain HTML/CSS/JS in `src/main/resources/static/`. No npm, no React, no build step.

**Part C data tooling:** Python 3.10+ standard library only (`csv`, `random`, `sqlite3`, `datetime`). No pandas, no Faker.

---

## 7. Schedule

| Day | Work |
|---|---|
| 1 | Repo + AGENTS.md + KB + questions + expected → pre-flight → run **baseline** |
| 2 | Retrieval + Hinglish aliases + skip-LLM + cache → run improved → tune |
| 3 | Hand-score, table, cost formula, README Part B. Start Part C: seed → SQLite schema → Spring Boot skeleton |
| 4 | Part C backend complete → static HTML/CSS/JS UI → wire up |
| 5 | Tests, `EXPLAIN QUERY PLAN`, `bench.py`, `AI_NOTES.md`, README polish, video |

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
| KB — 18 entries | done (`kb-018` added after the first baseline run) |
| eval/questions.txt + expected.md | done |
| `.env.example`, `.gitignore` | done |
| `llm.py` (provider client) | done — now NVIDIA, same model slug, no daily cap. Abort path prints a clean message. |
| `preflight.py` | done |
| `baseline.py` run | **final (Run B)** — 2026-12-04, 18-entry KB, original prompt. 15/15, **14 good / 1 bad**, avg 1,326 in / 204 out, 6.54 s. Run A kept as superseded. |
| `baseline.py` file | restored to the committed starter via `git checkout` — a formatter had rewritten it |
| `retriever.py` | done — BM25 top-3, threshold 2.5, re-measured on 18 entries. Order-complaint synonyms added so `kb-004` wins Q06. |
| `improved.py` | **three stages run** — retrieval only (15 calls, 15/0), then + skip-LLM + cache (13 calls, 6,306 input tokens, 14/1 and 15/0 across two draws) |
| `shortcuts.py` | done — fixed order-status reply, fires on Q06 and Q08 only |
| `cache.py` | done — config-keyed answer cache; 15/15 hits on a repeat pass, 0 API calls |
| `eval/scores.csv` | done — 60 hand verdicts (4 stages × 15), with a reason per row |
| `report.py` | done — four-column table from the archived files + `scores.csv`, incl. run-to-run variance |
| Measurement + report table | **done** — see `python report.py` |
| README | done — root README covers Parts B and C |
| ai-logs | done — 3 sessions exported read-only from `opencode.db`, raw JSONL + generated transcripts |
| video | pending |
| Part C | done — data (1,000 orders / 28 tickets, validated), Spring Boot + SQLite + JdbcTemplate, status-based replies, three REST endpoints, static UI, 55 tests, 1-lakh bench. Full write-up in `part-c-order-tool/README.md`. Remaining for the assignment: the walkthrough video (re-run the ai-logs export after it). |
