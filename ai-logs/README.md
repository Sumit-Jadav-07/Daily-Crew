# AI session logs

Raw OpenCode sessions from this repo, exported from OpenCode V2's SQLite store
without editing the conversation.

## What is here

| Session | When | Covers |
|---|---|---|
| [`ses_dcaea13eeffeFXrfxuRV9ABaYT`](transcripts/ses_dcaea13eeffeFXrfxuRV9ABaYT.md) — Daily Brew KB expansion | 2 Dec, 10:19–14:23 | KB entries, Hinglish aliases, retrieval experiments |
| [`ses_dc95b476bffeTg7UMiQwES1K4U`](transcripts/ses_dc95b476bffeTg7UMiQwES1K4U.md) — Associate Software Engineer assignment plan | 2 Dec 17:34 – 5 Dec 09:57 | assignment plan, Part B implementation, the OpenRouter → NVIDIA switch |
| [`ses_dbb8056d6ffe7Ii820SlkgsN5p`](transcripts/ses_dbb8056d6ffe7Ii820SlkgsN5p.md) — Part C order tool plan | 5 Dec, 10:09–11:15 | Part C: seed, Spring Boot, endpoints, UI, tests, bench, README |

- **`raw/<session-id>.jsonl`** — one JSON object per line for every
  `session_v2`, `session_message` and `session_part` row. The `data` field is
  the exact string stored by OpenCode; nothing is summarised or rewritten. This
  is the evidence.
- **`transcripts/<session-id>.md`** — a generated readable view of the same
  data. It parses the `data` strings and formats them, and it skips `idle` and
  `model-switched` events. If the two disagree, the raw JSONL is correct.
- **`manifest.json`** — session ids, timestamps, row counts and file sizes.

## How they were exported

`export_sessions.py` opens `~/.local/share/opencode/opencode.db` **read-only**,
selects sessions whose `directory` is this repo, and writes the files above. It
does not copy the `account`, `credential` or `control_account` tables — only the
session, message and part rows for these three sessions.

The database is live while OpenCode runs; the exporter uses a read-only
connection and a busy timeout, so it does not disturb the app.

## Re-exporting

From the repo root:

```powershell
python ai-logs/export_sessions.py
```

Other locations or a single session:

```powershell
python ai-logs/export_sessions.py --db "C:/Users/me/.local/share/opencode/opencode.db"
python ai-logs/export_sessions.py --session ses_...
```

The Part C session was still open when this snapshot was taken. Running the
command again after the walkthrough replaces the snapshot with the complete
session.

## What is not in the logs

- **No real API keys.** The logs contain the `.env.example` placeholder
  `sk-or-v1-your-key-here` and documentation examples such as
  `Authorization: Bearer <TOKEN>`, not the values from `.env`. A scan for the
  real `.env` values found none.
- **No `credential` or `account` rows** from the OpenCode database.
- **No browser screenshots or binary attachments.**

The logs do contain full tool output: file contents, shell commands, test
output and build logs. That is the point — they show what the AI actually did,
including the mistakes recorded in `AI_NOTES.md`.
