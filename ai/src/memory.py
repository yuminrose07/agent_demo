"""MemoryStore, Message model, and FTS-backed MemoryRetriever (+ LIKE fallback)."""

from __future__ import annotations

import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from .database import open_db

# ASSUMPTION: §8.2 单条 fragment 上限 2000 字符
_MAX_FRAGMENT_LEN = 2000


@dataclass
class Message:
    role: str  # 'user' | 'assistant' | 'system'
    content: str
    timestamp: Optional[datetime] = None


def _parse_ts(val: object) -> Optional[datetime]:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val
    s = str(val)
    # SQLite CURRENT_TIMESTAMP format
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt)
        except ValueError:
            continue
    return None


def _search_terms(query: str) -> List[str]:
    """Tokens for FTS / LIKE: word runs, CJK unigrams, CJK bigrams."""
    terms: List[str] = []
    for m in re.finditer(r"[\w]+", query, re.UNICODE):
        w = m.group(0)
        if len(w) >= 1:
            terms.append(w)
    chars = [c for c in query if "\u4e00" <= c <= "\u9fff"]
    terms.extend(chars)
    for i in range(len(chars) - 1):
        terms.append(chars[i] + chars[i + 1])
    # de-dupe, keep longer strings preferentially (sort unique by len desc then take)
    seen: set[str] = set()
    out: List[str] = []
    for t in sorted(set(terms), key=len, reverse=True):
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def _fts_quote(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


class MemoryRetriever:
    """v0.1: FTS5 + LIKE fallback (§5.3)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def search(self, persona_id: str, query: str, limit: int = 5) -> List[str]:
        terms = _search_terms(query)
        if not terms:
            return []
        # FTS OR query
        match_expr = " OR ".join(_fts_quote(t) for t in terms if t.strip())
        rows: List[str] = []
        if match_expr:
            try:
                cur = self._conn.execute(
                    """
                    SELECT mf.content FROM memory_fragments mf
                    WHERE mf.persona_id = ?
                      AND mf.id IN (
                          SELECT rowid FROM memory_fragments_fts
                          WHERE memory_fragments_fts MATCH ?
                      )
                    ORDER BY mf.id DESC
                    LIMIT ?
                    """,
                    (persona_id, match_expr, limit),
                )
                rows = [str(r[0]) for r in cur.fetchall()]
            except sqlite3.OperationalError:
                rows = []
        if len(rows) >= limit:
            return rows[:limit]
        # LIKE fallback for CJK / tokenizer gaps (§5.3)
        have = set(rows)
        for term in terms:
            if len(term) < 2 and not term.isascii():
                continue
            cur = self._conn.execute(
                """
                SELECT content FROM memory_fragments
                WHERE persona_id = ? AND content LIKE ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (persona_id, f"%{term}%", limit),
            )
            for (content,) in cur.fetchall():
                c = str(content)
                if c not in have:
                    have.add(c)
                    rows.append(c)
                    if len(rows) >= limit:
                        return rows[:limit]
        return rows[:limit]


class MemoryStore:
    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._conn = open_db(db_path)
        self._retriever = MemoryRetriever(self._conn)

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    @property
    def retriever(self) -> MemoryRetriever:
        return self._retriever

    def create_session(self, persona_id: str) -> str:
        sid = str(uuid.uuid4())
        self._conn.execute(
            "INSERT INTO sessions (id, persona_id) VALUES (?, ?)", (sid, persona_id)
        )
        self._conn.commit()
        return sid

    def save_message(self, session_id: str, role: str, content: str) -> None:
        self._conn.execute(
            "INSERT INTO messages (session_id, role, content) VALUES (?, ?, ?)",
            (session_id, role, content),
        )
        self._conn.commit()

    def get_recent_messages(self, session_id: str, limit: int = 10) -> List[Message]:
        """Last `limit` user/assistant messages in one session, oldest-first."""
        cur = self._conn.execute(
            """
            SELECT role, content, timestamp FROM messages
            WHERE session_id = ? AND role IN ('user', 'assistant')
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        )
        rows = list(cur.fetchall())
        rows.reverse()
        out: List[Message] = []
        for role, content, ts in rows:
            out.append(Message(role=str(role), content=str(content), timestamp=_parse_ts(ts)))
        return out

    def get_recent_messages_for_persona(
        self, persona_id: str, limit: int = 10
    ) -> List[Message]:
        """
        Last `limit` user/assistant rows for this persona across **all** sessions,
        oldest-first. Same-persona new chat still sees prior dialogue (product expectation).
        """
        cur = self._conn.execute(
            """
            SELECT m.role, m.content, m.timestamp
            FROM messages m
            JOIN sessions s ON m.session_id = s.id
            WHERE s.persona_id = ? AND m.role IN ('user', 'assistant')
            ORDER BY m.id DESC
            LIMIT ?
            """,
            (persona_id, limit),
        )
        rows = list(cur.fetchall())
        rows.reverse()
        out: List[Message] = []
        for role, content, ts in rows:
            out.append(Message(role=str(role), content=str(content), timestamp=_parse_ts(ts)))
        return out

    def persona_prior_message_count(self, persona_id: str) -> int:
        """How many user/assistant messages already exist for this persona (any session)."""
        cur = self._conn.execute(
            """
            SELECT COUNT(*) FROM messages m
            JOIN sessions s ON m.session_id = s.id
            WHERE s.persona_id = ? AND m.role IN ('user', 'assistant')
            """,
            (persona_id,),
        )
        return int(cur.fetchone()[0])

    def add_memory_fragment(
        self,
        persona_id: str,
        session_id: str,
        content: str,
        tier: Optional[str] = None,
        salience: Optional[float] = None,
    ) -> None:
        text = content[:_MAX_FRAGMENT_LEN]
        self._conn.execute(
            """
            INSERT INTO memory_fragments (persona_id, session_id, content, tier, salience)
            VALUES (?, ?, ?, ?, ?)
            """,
            (persona_id, session_id, text, tier, salience),
        )
        self._conn.commit()

    def add_memory_trace(
        self, persona_id: str, session_id: str, content: str
    ) -> None:  # noqa: ARG002
        """v0.1 optional; no memory_traces table — no-op (§5.5)."""
        return

    def search_memories(self, persona_id: str, query: str, limit: int = 5) -> List[str]:
        return self._retriever.search(persona_id, query, limit)

    def list_recent_fragments(self, persona_id: str, limit: int = 20) -> List[str]:
        cur = self._conn.execute(
            """
            SELECT content FROM memory_fragments
            WHERE persona_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (persona_id, limit),
        )
        return [str(r[0]) for r in cur.fetchall()]

    def get_session_persona_id(self, session_id: str) -> Optional[str]:
        cur = self._conn.execute(
            "SELECT persona_id FROM sessions WHERE id = ?", (session_id,)
        )
        row = cur.fetchone()
        return str(row[0]) if row else None

    def close(self) -> None:
        self._conn.close()
