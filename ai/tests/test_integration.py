"""AC6: mock LLM integration — call count, last assistant, user before chat."""

from pathlib import Path
from typing import Iterator

from src.config_loader import AppConfig
from src.main import chat_turn
from src.memory import MemoryStore, Message
from src.persona import Persona, YamlPersonaSource


class FakeLLM:
    def __init__(
        self,
        reply: str = "ACK",
        store: MemoryStore | None = None,
        session_id: str | None = None,
    ) -> None:
        self.reply = reply
        self.calls = 0
        self._store = store
        self._session_id = session_id

    def iter_chat_deltas(
        self, messages: list[Message], *, stream: bool = True
    ) -> Iterator[str]:
        self.calls += 1
        assert messages[-1].role == "user"
        # §10.2 / §2.4: user row persisted before LLM
        if self._store is not None and self._session_id is not None:
            row = self._store.conn.execute(
                "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                (self._session_id,),
            ).fetchone()
            assert row is not None and row[0] == "user"
            assert row[1] == messages[-1].content
        yield self.reply


def test_integration_mock_llm_round_trip(project_root: Path, tmp_path: Path) -> None:
    db = tmp_path / "int.db"
    personas = YamlPersonaSource(project_root / "config" / "personas")
    persona: Persona = personas.get("xiaoyu")
    cfg = AppConfig(db_path=str(db), recent_messages_limit=10, retrieval_limit=5)
    store = MemoryStore(cfg.db_path)
    fake = FakeLLM("ACK", store=store, session_id=None)
    try:
        sid = store.create_session(persona.id)
        fake._session_id = sid
        for i in range(3):
            user_before = store.conn.execute(
                "SELECT COUNT(*) FROM messages WHERE session_id = ? AND role = 'user'",
                (sid,),
            ).fetchone()[0]
            chat_turn(store, cfg, persona, sid, f"u{i}", fake)
            user_after = store.conn.execute(
                "SELECT COUNT(*) FROM messages WHERE session_id = ? AND role = 'user'",
                (sid,),
            ).fetchone()[0]
            assert user_after == user_before + 1
        assert fake.calls == 3
        last = store.conn.execute(
            "SELECT role, content FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT 1",
            (sid,),
        ).fetchone()
        assert last[0] == "assistant"
        assert last[1] == "ACK"
        n = store.conn.execute(
            "SELECT COUNT(*) FROM messages WHERE session_id = ?", (sid,)
        ).fetchone()[0]
        assert n == 6
    finally:
        store.close()
