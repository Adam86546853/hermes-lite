from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from .paths import ensure_home


SCHEMA_VERSION = 1


class StateStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or ensure_home() / "state.db"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema()

    def close(self) -> None:
        self.conn.close()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
              id TEXT PRIMARY KEY,
              source TEXT NOT NULL,
              source_key TEXT,
              title TEXT,
              model TEXT,
              created_at REAL NOT NULL,
              updated_at REAL NOT NULL,
              archived INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS messages (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_id TEXT NOT NULL,
              role TEXT NOT NULL,
              content TEXT,
              tool_calls TEXT,
              tool_call_id TEXT,
              tool_name TEXT,
              created_at REAL NOT NULL,
              FOREIGN KEY(session_id) REFERENCES sessions(id)
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(content, content='messages', content_rowid='id');

            CREATE TABLE IF NOT EXISTS conversation_summaries (
              session_id TEXT PRIMARY KEY,
              summary TEXT NOT NULL,
              covered_message_id INTEGER,
              updated_at REAL NOT NULL,
              FOREIGN KEY(session_id) REFERENCES sessions(id)
            );

            CREATE TABLE IF NOT EXISTS memories (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              content TEXT NOT NULL,
              source_session_id TEXT,
              source_message_id INTEGER,
              tags TEXT,
              created_at REAL NOT NULL,
              updated_at REAL NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(content, tags, content='memories', content_rowid='id');

            CREATE TABLE IF NOT EXISTS todos (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_id TEXT NOT NULL,
              content TEXT NOT NULL,
              status TEXT NOT NULL DEFAULT 'pending',
              priority INTEGER DEFAULT 0,
              created_at REAL NOT NULL,
              updated_at REAL NOT NULL,
              completed_at REAL
            );

            CREATE TABLE IF NOT EXISTS approval_rules (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              scope TEXT NOT NULL,
              tool_name TEXT NOT NULL,
              normalized_target TEXT,
              action TEXT,
              pattern TEXT,
              decision TEXT NOT NULL,
              session_id TEXT,
              workspace_root TEXT,
              created_at REAL NOT NULL,
              expires_at REAL
            );

            CREATE TABLE IF NOT EXISTS checkpoints (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_id TEXT,
              path TEXT NOT NULL,
              old_content TEXT,
              created_at REAL NOT NULL,
              reason TEXT
            );

            CREATE TABLE IF NOT EXISTS tool_outputs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_id TEXT,
              tool_name TEXT NOT NULL,
              content TEXT NOT NULL,
              preview TEXT,
              created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS usage_events (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_id TEXT,
              model TEXT,
              input_tokens INTEGER DEFAULT 0,
              output_tokens INTEGER DEFAULT 0,
              total_tokens INTEGER DEFAULT 0,
              created_at REAL NOT NULL
            );

            CREATE TABLE IF NOT EXISTS meta (
              key TEXT PRIMARY KEY,
              value TEXT
            );
            """
        )
        self.conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('schema_version', ?)", (str(SCHEMA_VERSION),))
        self.conn.commit()

    def create_session(self, source: str = "cli", source_key: str | None = None, model: str | None = None) -> str:
        session_id = str(uuid.uuid4())
        now = time.time()
        self.conn.execute(
            "INSERT INTO sessions(id, source, source_key, model, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?)",
            (session_id, source, source_key, model, now, now),
        )
        self.conn.commit()
        return session_id

    def get_or_create_session(self, source: str, source_key: str | None, model: str | None = None) -> str:
        if source_key:
            row = self.conn.execute(
                "SELECT id FROM sessions WHERE source=? AND source_key=? AND archived=0 ORDER BY updated_at DESC LIMIT 1",
                (source, source_key),
            ).fetchone()
            if row:
                return str(row["id"])
        return self.create_session(source=source, source_key=source_key, model=model)

    def list_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM sessions WHERE archived=0 ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(row) for row in rows]

    def append_message(self, session_id: str, message: dict[str, Any]) -> int:
        now = time.time()
        cur = self.conn.execute(
            """
            INSERT INTO messages(session_id, role, content, tool_calls, tool_call_id, tool_name, created_at)
            VALUES(?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                message.get("role", ""),
                message.get("content"),
                json.dumps(message.get("tool_calls"), ensure_ascii=False) if message.get("tool_calls") is not None else None,
                message.get("tool_call_id"),
                message.get("name") or message.get("tool_name"),
                now,
            ),
        )
        rowid = int(cur.lastrowid)
        content = message.get("content") or ""
        if content:
            self.conn.execute("INSERT INTO messages_fts(rowid, content) VALUES(?, ?)", (rowid, content))
        self.conn.execute("UPDATE sessions SET updated_at=? WHERE id=?", (now, session_id))
        return rowid

    def persist_turn(
        self,
        session_id: str,
        messages: list[dict[str, Any]],
        tool_outputs: list[dict[str, Any]] | None = None,
        usage: dict[str, int] | None = None,
        model: str | None = None,
    ) -> None:
        with self.conn:
            for message in messages:
                self.append_message(session_id, message)
            now = time.time()
            for output in tool_outputs or []:
                self.conn.execute(
                    "INSERT INTO tool_outputs(session_id, tool_name, content, preview, created_at) VALUES(?, ?, ?, ?, ?)",
                    (session_id, output["tool_name"], output["content"], output.get("preview"), now),
                )
            if usage:
                self.conn.execute(
                    """
                    INSERT INTO usage_events(session_id, model, input_tokens, output_tokens, total_tokens, created_at)
                    VALUES(?, ?, ?, ?, ?, ?)
                    """,
                    (
                        session_id,
                        model,
                        int(usage.get("input_tokens", 0)),
                        int(usage.get("output_tokens", 0)),
                        int(usage.get("total_tokens", 0)),
                        now,
                    ),
                )

    def load_recent_messages(self, session_id: str, limit: int = 40) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            "SELECT * FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
        messages: list[dict[str, Any]] = []
        for row in reversed(rows):
            message: dict[str, Any] = {"role": row["role"], "content": row["content"]}
            if row["tool_calls"]:
                message["tool_calls"] = json.loads(row["tool_calls"])
            if row["tool_call_id"]:
                message["tool_call_id"] = row["tool_call_id"]
            if row["tool_name"]:
                message["name"] = row["tool_name"]
            messages.append(message)
        return messages

    def search_messages(self, query: str, limit: int = 10) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT m.* FROM messages_fts f
            JOIN messages m ON m.id=f.rowid
            WHERE messages_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (query, limit),
        ).fetchall()
        return [dict(row) for row in rows]

    def get_summary(self, session_id: str) -> str:
        row = self.conn.execute("SELECT summary FROM conversation_summaries WHERE session_id=?", (session_id,)).fetchone()
        return str(row["summary"]) if row else ""

    def save_summary(self, session_id: str, summary: str, covered_message_id: int | None = None) -> None:
        now = time.time()
        self.conn.execute(
            """
            INSERT INTO conversation_summaries(session_id, summary, covered_message_id, updated_at)
            VALUES(?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET summary=excluded.summary, covered_message_id=excluded.covered_message_id, updated_at=excluded.updated_at
            """,
            (session_id, summary, covered_message_id, now),
        )
        self.conn.commit()

    def add_memory(self, content: str, tags: str = "", session_id: str | None = None, message_id: int | None = None) -> int:
        now = time.time()
        cur = self.conn.execute(
            "INSERT INTO memories(content, source_session_id, source_message_id, tags, created_at, updated_at) VALUES(?, ?, ?, ?, ?, ?)",
            (content, session_id, message_id, tags, now, now),
        )
        rowid = int(cur.lastrowid)
        self.conn.execute("INSERT INTO memories_fts(rowid, content, tags) VALUES(?, ?, ?)", (rowid, content, tags))
        self.conn.commit()
        return rowid

    def clear_memories(self, scope: str = "all", session_id: str | None = None) -> int:
        if scope not in {"all", "session"}:
            raise ValueError("scope must be 'all' or 'session'")
        if scope == "session" and not session_id:
            raise ValueError("session_id is required for session scope")
        if scope == "session":
            rows = self.conn.execute("SELECT id FROM memories WHERE source_session_id=?", (session_id,)).fetchall()
            memory_ids = [int(row["id"]) for row in rows]
            if memory_ids:
                placeholders = ",".join("?" for _ in memory_ids)
                self.conn.execute(f"DELETE FROM memories WHERE id IN ({placeholders})", memory_ids)
        else:
            count = int(self.conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0])
            self.conn.execute("DELETE FROM memories")
            memory_ids = list(range(count))
        self.conn.execute("DELETE FROM memories_fts")
        self.conn.execute("INSERT INTO memories_fts(rowid, content, tags) SELECT id, content, tags FROM memories")
        self.conn.commit()
        return len(memory_ids)

    def search_memories(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        rows = []
        try:
            rows = self.conn.execute(
                """
                SELECT m.* FROM memories_fts f
                JOIN memories m ON m.id=f.rowid
                WHERE memories_fts MATCH ?
                ORDER BY rank
                LIMIT ?
                """,
                (query, limit),
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []
        if rows:
            return [dict(row) for row in rows]

        pattern = f"%{query}%"
        fallback_rows = self.conn.execute(
            """
            SELECT * FROM memories
            WHERE content LIKE ? OR tags LIKE ?
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (pattern, pattern, limit),
        ).fetchall()
        if fallback_rows:
            return [dict(row) for row in fallback_rows]

        terms = self._memory_query_terms(query)
        if not terms:
            return []
        candidates = self.conn.execute(
            "SELECT * FROM memories ORDER BY updated_at DESC LIMIT 200",
        ).fetchall()
        scored: list[tuple[int, dict[str, Any]]] = []
        for row in candidates:
            item = dict(row)
            haystack = f"{item.get('content', '')} {item.get('tags', '')}".lower()
            score = sum(1 for term in terms if term in haystack)
            if score > 0:
                scored.append((score, item))
        scored.sort(key=lambda pair: (pair[0], pair[1].get("updated_at", 0)), reverse=True)
        return [item for _, item in scored[:limit]]

    def _memory_query_terms(self, query: str) -> list[str]:
        terms: list[str] = []
        terms.extend(term.lower() for term in re.findall(r"[A-Za-z0-9_]{2,}", query))
        for block in re.findall(r"[\u4e00-\u9fff]+", query):
            if len(block) <= 4:
                terms.append(block)
            terms.extend(block[index : index + 2] for index in range(max(0, len(block) - 1)))
        seen: set[str] = set()
        output: list[str] = []
        for term in terms:
            if term not in seen:
                seen.add(term)
                output.append(term)
        return output

    def add_checkpoint(self, session_id: str | None, path: str, old_content: str, reason: str = "") -> int:
        cur = self.conn.execute(
            "INSERT INTO checkpoints(session_id, path, old_content, created_at, reason) VALUES(?, ?, ?, ?, ?)",
            (session_id, path, old_content, time.time(), reason),
        )
        self.conn.commit()
        return int(cur.lastrowid)

    def latest_checkpoint(self, path: str | None = None) -> dict[str, Any] | None:
        if path:
            row = self.conn.execute(
                "SELECT * FROM checkpoints WHERE path=? ORDER BY created_at DESC LIMIT 1",
                (path,),
            ).fetchone()
        else:
            row = self.conn.execute("SELECT * FROM checkpoints ORDER BY created_at DESC LIMIT 1").fetchone()
        return dict(row) if row else None
