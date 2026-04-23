"""AC2–AC5: persistence, retrieval, isolation, file survival."""

from pathlib import Path

import pytest

from src.memory import MemoryStore
from src.persona import Persona, YamlPersonaSource


@pytest.fixture
def persona_xiaoyu(project_root: Path) -> Persona:
    return YamlPersonaSource(project_root / "config" / "personas").get("xiaoyu")


def test_messages_persist_across_runs(project_root: Path, tmp_path: Path) -> None:
    db = tmp_path / "t.db"
    sid: str | None = None
    for round_i in range(5):
        store = MemoryStore(str(db))
        try:
            if sid is None:
                sid = store.create_session("xiaoyu")
            u = f"user-{round_i}"
            a = f"assistant-{round_i}"
            store.save_message(sid, "user", u)
            store.save_message(sid, "assistant", a)
        finally:
            store.close()

    store2 = MemoryStore(str(db))
    try:
        assert sid is not None
        msgs = store2.get_recent_messages(sid, limit=100)
        assert len(msgs) == 10
        assert msgs[-2].content == "user-4"
        assert msgs[-1].content == "assistant-4"
    finally:
        store2.close()


def test_memory_fragment_retrievable_for_prompt(
    project_root: Path, tmp_path: Path, persona_xiaoyu: Persona
) -> None:
    db = tmp_path / "m.db"
    store = MemoryStore(str(db))
    try:
        sid = store.create_session(persona_xiaoyu.id)
        fact = "我喜欢喝美式咖啡"
        store.add_memory_fragment(persona_xiaoyu.id, sid, fact)
        hits = store.search_memories(
            persona_xiaoyu.id, "我平时喝什么咖啡", limit=5
        )
        assert any("咖啡" in h or "美式" in h for h in hits), hits
    finally:
        store.close()


def test_persona_a_memory_not_returned_for_persona_b(
    tmp_path: Path,
) -> None:
    db = tmp_path / "iso.db"
    store = MemoryStore(str(db))
    try:
        s_stub = store.create_session("stub")
        s_xy = store.create_session("xiaoyu")
        store.add_memory_fragment("stub", s_stub, "stub-secret-xyz")
        store.add_memory_fragment("xiaoyu", s_xy, "xiaoyu-secret-abc")
        stub_hits = store.search_memories("stub", "secret", limit=5)
        xy_hits = store.search_memories("xiaoyu", "secret", limit=5)
        assert any("stub-secret" in h for h in stub_hits)
        assert not any("xiaoyu-secret" in h for h in stub_hits)
        assert any("xiaoyu-secret" in h for h in xy_hits)
        assert not any("stub-secret" in h for h in xy_hits)
    finally:
        store.close()


def test_cross_session_same_persona_sees_prior_messages(tmp_path: Path) -> None:
    """新开会话（新 session_id）仍应带上同一 persona 的历史消息供 prompt 使用。"""
    db = tmp_path / "cross.db"
    store = MemoryStore(str(db))
    try:
        sid1 = store.create_session("xiaoyu")
        store.save_message(sid1, "user", "我们昨天聊了猫咪")
        store.save_message(sid1, "assistant", "嗯嗯，我记得你喜欢猫。")
        sid2 = store.create_session("xiaoyu")
        hist = store.get_recent_messages_for_persona("xiaoyu", limit=10)
        assert len(hist) == 2
        assert hist[0].role == "user"
        assert "猫咪" in hist[0].content
        assert hist[1].role == "assistant"
        store.save_message(sid2, "user", "你还记得吗")
        hist2 = store.get_recent_messages_for_persona("xiaoyu", limit=10)
        assert len(hist2) == 3
        assert hist2[-1].content == "你还记得吗"
    finally:
        store.close()


def test_sqlite_file_survives_restart(tmp_path: Path) -> None:
    db = tmp_path / "persist.db"
    sid: str | None = None
    store = MemoryStore(str(db))
    try:
        sid = store.create_session("xiaoyu")
        store.save_message(sid, "user", "ping")
    finally:
        store.close()

    assert db.is_file()
    store2 = MemoryStore(str(db))
    try:
        cur = store2.conn.execute(
            "SELECT COUNT(*) FROM messages WHERE session_id = ?", (sid,)
        )
        assert cur.fetchone()[0] == 1
    finally:
        store2.close()
