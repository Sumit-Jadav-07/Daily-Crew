#!/usr/bin/env python3
"""Export this repo's OpenCode V2 sessions without editing their contents.

OpenCode V2 keeps sessions in one SQLite database, not in per-session files:

    ~/.local/share/opencode/opencode.db

Copying that database would also copy the `credential` and `account` tables,
which is why this script exports only the rows for the requested sessions. For
each session it writes:

  raw/<session-id>.jsonl        every session / message / part row, with the
                                `data` field exactly as stored
  transcripts/<session-id>.md   a generated, human-readable view
  manifest.json                 what was exported and when

The raw JSONL is the evidence. The transcript is only a convenience: it parses
the same `data` strings and formats them, and it skips idle/model-switch
events. Nothing is summarised or rewritten.

Usage (from the repo root):

    python ai-logs/export_sessions.py
    python ai-logs/export_sessions.py --repo "D:/GutBasket/Daily Brew"
    python ai-logs/export_sessions.py --session ses_abc --session ses_def
    python ai-logs/export_sessions.py --db "C:/Users/me/.local/share/opencode/opencode.db"

Standard library only.
"""

from __future__ import annotations

import argparse
import html
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_DB = Path.home() / ".local" / "share" / "opencode" / "opencode.db"
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_REPO = SCRIPT_DIR.parent
DEFAULT_OUT = SCRIPT_DIR


def local_time(ms: int | None) -> str:
    if not ms:
        return "-"
    return datetime.fromtimestamp(ms / 1000).strftime("%Y-%m-%d %H:%M:%S")


def parse_json(value: str | None) -> Any:
    if not value:
        return None
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return None


def find_sessions(
    conn: sqlite3.Connection, repo: Path, wanted: list[str]
) -> list[sqlite3.Row]:
    if wanted:
        placeholders = ",".join("?" for _ in wanted)
        return conn.execute(
            f"SELECT * FROM session_v2 WHERE id IN ({placeholders}) ORDER BY time_created",
            wanted,
        ).fetchall()

    repo_posix = repo.resolve().as_posix()
    return conn.execute(
        """
        SELECT s.*
        FROM session_v2 s
        LEFT JOIN project p ON p.id = s.project_id
        WHERE s.directory = ? OR p.worktree = ?
        ORDER BY s.time_created
        """,
        (repo_posix, repo_posix),
    ).fetchall()


def messages_for(conn: sqlite3.Connection, session_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM session_message WHERE session_id = ? ORDER BY seq",
        (session_id,),
    ).fetchall()


def parts_for(conn: sqlite3.Connection, session_id: str) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT p.*
        FROM session_part p
        JOIN session_message m ON m.id = p.message_id
        WHERE p.session_id = ?
        ORDER BY m.seq, p.ordinal
        """,
        (session_id,),
    ).fetchall()


def write_raw(
    path: Path, session: sqlite3.Row, messages: list[sqlite3.Row], parts: list[sqlite3.Row]
) -> None:
    """One JSON object per line; `data` is the exact string from the database."""
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps({"table": "session_v2", "row": dict(session)}, ensure_ascii=False) + "\n")
        for message in messages:
            handle.write(json.dumps({"table": "session_message", "row": dict(message)}, ensure_ascii=False) + "\n")
        for part in parts:
            handle.write(json.dumps({"table": "session_part", "row": dict(part)}, ensure_ascii=False) + "\n")


def pre(text: str) -> str:
    return "<pre>" + html.escape(text) + "</pre>"


def tool_block(part: sqlite3.Row, payload: dict[str, Any]) -> str:
    state = payload.get("state") or {}
    name = payload.get("name") or "tool"
    status = state.get("status") or "unknown"
    chunks = [f"<details><summary>tool: {html.escape(str(name))} — {html.escape(str(status))}</summary>", ""]

    tool_input = state.get("input")
    if tool_input is not None:
        chunks += ["Input:", pre(json.dumps(tool_input, indent=2, ensure_ascii=False)), ""]

    content = state.get("content") or []
    output = "\n".join(
        item.get("text", "")
        for item in content
        if isinstance(item, dict) and item.get("type") == "text"
    )
    if not output and state.get("output") is not None:
        output = str(state["output"])
    if output:
        chunks += ["Output:", pre(output), ""]

    metadata = state.get("metadata")
    if metadata:
        chunks += ["Metadata:", pre(json.dumps(metadata, indent=2, ensure_ascii=False)), ""]

    chunks.append("</details>")
    return "\n".join(chunks)


def write_transcript(
    path: Path,
    session: sqlite3.Row,
    messages: list[sqlite3.Row],
    parts: list[sqlite3.Row],
) -> None:
    by_message: dict[str, list[sqlite3.Row]] = {}
    for part in parts:
        by_message.setdefault(part["message_id"], []).append(part)

    model = parse_json(session["model"]) or {}
    model_name = f"{model.get('providerID', '?')}/{model.get('id', '?')}"

    lines = [
        f"# {session['title']}",
        "",
        f"- Session: `{session['id']}`",
        f"- Directory: `{session['directory']}`",
        f"- Created: {local_time(session['time_created'])}",
        f"- Updated: {local_time(session['time_updated'])}",
        f"- Model: `{model_name}`",
        f"- Messages: {len(messages)} · parts: {len(parts)}",
        f"- Raw log: [`../raw/{session['id']}.jsonl`](../raw/{session['id']}.jsonl)",
        "",
        "> Generated from the raw JSONL. The raw file is authoritative; this view",
        "> only formats it, and omits idle / model-switch events.",
        "",
        "---",
        "",
    ]

    for message in messages:
        kind = message["type"]
        payload = parse_json(message["data"]) or {}

        if kind == "user":
            text = (
                (payload.get("metadata") or {}).get("displayText")
                or payload.get("text")
                or ""
            )
            lines += ["## User", "", text, ""]
        elif kind in ("system", "synthetic"):
            text = payload.get("text") or (payload.get("metadata") or {}).get("displayText") or ""
            if text:
                lines += [
                    f"<details><summary>{kind} message</summary>",
                    "",
                    pre(text),
                    "",
                    "</details>",
                    "",
                ]
        elif kind == "compaction":
            summary = payload.get("summary") or ""
            if summary:
                lines += [
                    "<details><summary>context compaction summary</summary>",
                    "",
                    pre(summary),
                    "",
                    "</details>",
                    "",
                ]
        elif kind == "model-switched":
            current = payload.get("model") or {}
            lines += [
                f"> model switched to `{current.get('providerID', '?')}/{current.get('id', '?')}`",
                "",
            ]
        elif kind == "assistant":
            lines += ["## Assistant", ""]
            for part in by_message.get(message["id"], []):
                part_payload = parse_json(part["data"]) or {}
                part_type = part["type"]
                if part_type == "text":
                    lines += [part_payload.get("text", ""), ""]
                elif part_type == "reasoning":
                    lines += [
                        "<details><summary>reasoning</summary>",
                        "",
                        pre(part_payload.get("text", "")),
                        "",
                        "</details>",
                        "",
                    ]
                elif part_type == "tool":
                    lines += [tool_block(part, part_payload), ""]
                else:
                    lines += [
                        f"<details><summary>part: {html.escape(part_type)}</summary>",
                        "",
                        pre(part["data"]),
                        "",
                        "</details>",
                        "",
                    ]
        # idle and unknown message types carry no conversation text.

    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Export OpenCode sessions for this repo.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="path to opencode.db")
    parser.add_argument("--repo", type=Path, default=DEFAULT_REPO, help="repo directory stored in the session")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output directory (default: ai-logs/)")
    parser.add_argument("--session", action="append", default=[], help="export this session id (repeatable)")
    args = parser.parse_args()

    if not args.db.exists():
        print(f"database not found: {args.db}", file=sys.stderr)
        return 1

    conn = sqlite3.connect(f"file:{args.db.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 5000")

    sessions = find_sessions(conn, args.repo, args.session)
    if not sessions:
        print(f"no sessions found for {args.repo}", file=sys.stderr)
        return 1

    raw_dir = args.out / "raw"
    transcript_dir = args.out / "transcripts"
    raw_dir.mkdir(parents=True, exist_ok=True)
    transcript_dir.mkdir(parents=True, exist_ok=True)

    manifest = {
        "exported_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "source": "opencode.db (read-only)",
        "repo": args.repo.resolve().as_posix(),
        "sessions": [],
    }

    for session in sessions:
        messages = messages_for(conn, session["id"])
        parts = parts_for(conn, session["id"])
        raw_path = raw_dir / f"{session['id']}.jsonl"
        transcript_path = transcript_dir / f"{session['id']}.md"

        write_raw(raw_path, session, messages, parts)
        write_transcript(transcript_path, session, messages, parts)

        manifest["sessions"].append(
            {
                "id": session["id"],
                "title": session["title"],
                "directory": session["directory"],
                "created": local_time(session["time_created"]),
                "updated": local_time(session["time_updated"]),
                "messages": len(messages),
                "parts": len(parts),
                "raw_bytes": raw_path.stat().st_size,
                "transcript_bytes": transcript_path.stat().st_size,
            }
        )
        print(
            f"{session['id']}  {len(messages):4} messages  {len(parts):4} parts"
            f"  {raw_path.stat().st_size / 1024:8.1f} KB  {session['title']}"
        )

    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"\nwrote {args.out / 'manifest.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
