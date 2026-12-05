# AGENTS.md — instructions for AI coding tools

This file tells any AI coding tool (Claude Code, Codex, Cursor, OpenCode) how to work in this repo. Read it before touching anything.

---

## 1. What this project is

A take-home assignment for a Tech Intern role. It uses a fictional D2C coffee brand, **Daily Brew**.

- **Part B (mandatory, done):** make the "Brew Buddy" support assistant cheaper without making answers worse, and prove it with numbers.
- **Part C (done):** an internal "Where is my order?" tool for the support team.

The assignment PDF is in the repo root. `PLAN.md` holds the agreed architecture. If this file and `PLAN.md` disagree, ask before coding.

---

## 2. Current phase

**Part C is complete.** Part B is frozen: `baseline.py` is untouched, the runs
are archived, `report.py` builds the table. Part C is written up in
`part-c-order-tool/README.md`. The raw session logs are in `ai-logs/` (see its
README); what remains is the walkthrough video. Re-run
`python ai-logs/export_sessions.py` after the video so the Part C snapshot is
complete. Do not change Part B files.

Work in small steps. Finish one step, explain it, then wait.

---

## 3. Repository map

```
PLAN.md                 agreed plan
AGENTS.md               this file
part-b-brew-buddy/
  kb/                   one markdown file per KB entry
  eval/                 questions.txt, expected.md, scores.csv
  baseline.py           given starter code
  improved.py           our cheaper version
  llm.py                single OpenAI-compatible client (NVIDIA)
  preflight.py          setup checks and one-request smoke test
  retriever.py          BM25 + Hinglish aliases
  report.py             builds the comparison table
part-c-order-tool/      done — Java 21 + Spring Boot + SQLite + static HTML/CSS/JS
```

---

## 4. Hard rules — do not break these

1. **`baseline.py` stays as given.** The only permitted edit is filling in `call_llm()` so it delegates to `llm.py`. Do not refactor it, rename things, or "improve" it. It is the control group.
2. **One LLM config.** Model, base URL and generation settings live as constants in `llm.py`. Both versions import them. Never duplicate a model name or a temperature anywhere else.
3. **Never change the model between runs.** If a model must change, re-run both versions.
4. **Never invent token counts.** Read `usage.prompt_tokens` and `usage.completion_tokens` from the response. If `usage` is missing, abort that call — never store `0`.
5. **Never commit secrets.** `.env` is gitignored. Only `OPENROUTER_API_KEY=` with a placeholder goes in `.env.example`.
6. **No parallel API calls.** The free tier is rate limited; calls are sequential with a small delay.
7. **Never fabricate results, scores or AI notes.** Every number in the README must come from a real run in this repo.
8. **Do not add dependencies** without asking. The list in `PLAN.md` §6 is the approved set.
9. **Do not delete or rewrite user files** that are not part of the current step.
10. **The KB is part of the measurement.** Any change to `kb/` after a baseline run invalidates that run: token counts and every BM25 score depend on the exact set of entries. Re-run the baseline after any KB change, and say in the README which KB version each result was measured on.

---

## 5. Part B conventions

### Knowledge base
- One entry per file: `kb/kb-0NN.md`.
- YAML frontmatter with `id` and `topic`, then the body. No other keys.
- Topics come from the fixed vocabulary: `storage`, `brewing`, `caffeine`, `health-safety`, `orders`, `products`, `offers`, `shipping`, `returns`, `payments`.
- `kb-001` … `kb-005` are given by the assignment and must stay verbatim.
- Body text is 2–3 short sentences. No marketing fluff.
- Prices must match the sample order data: Cold Brew 6-pack ₹540, Beans 250 g ₹399, Instant Coffee ₹249.

### Python
- Python 3.10+. Standard library first.
- `snake_case` for functions and variables, `UPPER_CASE` for module constants.
- Type hints on public functions. Short docstrings that say *why*, not *what*.
- No classes where a function will do.
- Keep modules to one responsibility. Size is a symptom, not the rule: `llm.py` is long because retries, throttling, usage validation and call logging all belong to the provider boundary.
- **Windows encoding rule:** the frozen `baseline.py` opens its output with the locale encoding (cp1252), so it must run with `PYTHONUTF8=1`. Our own scripts always pass `encoding="utf-8"` explicitly and do not depend on the flag.

### Results files
- `results_baseline.json` is written by the untouched starter code, so it keeps exactly the fields that code produces: `question`, `answer`, `input_tokens`, `output_tokens`, `latency_s`. Do not change this shape.
- `results_improved.json` is written by our code and adds `model`, `finish_reason`, `status`, plus run-level metadata (`model`, `base_url`, `settings`, `timestamp`).
- `improved.py` writes incrementally — one entry saved as soon as it completes. `baseline.py` writes once at the end because it must stay as given, so resilience lives in `llm.py` retries instead.
- Token counts always come from the provider response, never from estimates.

### Prompts
- The safety policy (never give medical advice; if it is not in the KB, say you are not sure and offer support) lives in the **system prompt**, not in the KB.
- The baseline and the improved version may differ in *what they retrieve*, never in *how they generate*.
- **Recorded exception, 2026-12-04.** `improved.py` carries two extra system-prompt rules the baseline does not have: a severe allergy must be referred to a doctor, and the reply must stay in the customer's language and script. This was a deliberate choice over editing `kb-017`, which is frozen so the comparison holds. Consequence: any quality change those two rules cause is a **prompt** win, not a retrieval win, and the README has to attribute it that way.

---

## 6. Part C conventions

### Stack
- Java 21, Spring Boot 3.5+, Maven. Package root `com.dailybrew.ordertool`.
- Layers: `domain`, `repository`, `service`, `web`, `config`, `seed`.
- **SQLite**, not Postgres. No Docker, no `docker-compose.yml`.
- **`JdbcTemplate`, not JPA.** Hibernate needs a community SQLite dialect and `ddl-auto=validate` is unreliable on SQLite. `schema.sql` owns the schema and runs on boot; `ddl-auto` is never set.
- **Static HTML/CSS/JS in `src/main/resources/static/`.** No React, no npm, no build step, no router, no UI library. `fetch` only.
- DTOs are `record`s. No Lombok.

### Data and schema
- `schema.sql` owns the schema. Tables are `orders` and `tickets`.
- `order_id`, `customer_phone`, `pincode`, `awb` are `TEXT`, never numeric: phones like `9876500011` overflow `int32`, AWBs are alphanumeric, pincodes are identifiers.
- CSV files keep the assignment's original columns exactly: 10 order columns, 6 ticket columns.
- `data/given/*.csv` are the assignment's 4 orders and 2 tickets, **verbatim**. Never edit them.
- `data/orders.csv` and `data/tickets.csv` are generated by `seed.py` from a fixed seed and a fixed anchor date. Same input, same output. Never hand-edit a generated row.
- `created_at` is the proxy for "shipped at" because the CSV has no `shipped_at`. Say so wherever the 7-day flag is explained.
- `python validate.py` must pass before the app is run or any number is written down.

### Part C Python tooling
- Standard library only. `encoding="utf-8"` passed explicitly, per §5.
- `seed.py` is idempotent: it rewrites the generated CSVs and never appends to them.

---

## 7. Commands

Part B, run from `part-b-brew-buddy/` — the starter code reads `kb/*` and `eval/questions.txt` relative to the working directory.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
$env:PYTHONUTF8 = "1"
python preflight.py --check
python preflight.py --smoke
python baseline.py
python improved.py
python report.py
```

Part C, run from `part-c-order-tool/`:

```
python seed.py          # writes data/orders.csv and data/tickets.csv
python validate.py      # checks the generated data, exits non-zero on failure
mvn spring-boot:run     # http://localhost:8080
mvn test                # JUnit
python bench.py         # 1 lakh row timing for the README answer
```

`mvn` may be replaced with `.\mvnw.cmd` (or `./mvnw`) — the wrapper is committed, so a clean
checkout does not need Maven installed.

Two things that bite:

- The `data/` directory must exist before the app starts, because SQLite creates the file but
  not its parent directory. It does, as long as the CSVs are there.
- `schema.sql` only uses `CREATE ... IF NOT EXISTS`, so it never migrates an existing file.
  After editing `schema.sql`, delete `data/dailybrew.db`. For tests, `mvn clean` removes the
  test databases under `target/`.

---

## 8. Definition of done, per step

A step is done when:

1. It runs without errors on a clean checkout.
2. Its output can be checked by a command or by opening a file.
3. It is explained in plain English, including what could go wrong.
4. Anything the AI got wrong during the step is noted for `AI_NOTES.md`.

---

## 9. AI session logging

- Keep `ai-logs/` updated with raw exports or copy-pasted sessions.
- When the AI produces something wrong or sub-optimal, note it immediately: what it said, how it was caught, how it was fixed. Three of these are needed for `AI_NOTES.md`.
- Also note one decision where a human overruled the AI, and why.

Do not write these from memory at the end. They are discussed in the live interview.
