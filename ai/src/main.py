"""CLI entry: persona pick, chat loop, /exit /switch /memories."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Iterator, List, Literal, Protocol

from dotenv import load_dotenv

from .config_loader import AppConfig, load_app_config
from .llm import LLMClient
from .memory import MemoryStore, Message
from .persona import Persona, YamlPersonaSource, default_personas_dir
from .prompt_builder import PromptBuilder


class _LLM(Protocol):
    def iter_chat_deltas(
        self, messages: List[Message], *, stream: bool = True
    ) -> Iterator[str]: ...


def _print_banner() -> None:
    print("AI 情感陪伴秘书 v0.1")
    print("====================")
    print()


def _choose_persona(source: YamlPersonaSource) -> Persona:
    personas = source.list_personas()
    if not personas:
        print("未找到任何人格配置（config/personas/*.yaml）。", file=sys.stderr)
        sys.exit(1)
    print("请选择人格：")
    for i, p in enumerate(personas, start=1):
        print(f"{i}. {YamlPersonaSource.display_line(p)}")
    while True:
        raw = input("> ").strip()
        if not raw.isdigit():
            print("请输入序号数字。")
            continue
        idx = int(raw)
        if 1 <= idx <= len(personas):
            return personas[idx - 1]
        print("序号超出范围。")


def _opening_greeting(persona: Persona, store: MemoryStore) -> None:
    # 开场白不写入 messages；回访用户用不同文案（仍符合人格由后续轮次体现）
    print(f"\n[正在加载{persona.name}的记忆...]\n")
    short_name = persona.name.split()[0] if persona.name else persona.id
    if store.persona_prior_message_count(persona.id) == 0:
        print(f"你好呀，我是{persona.name}... 很高兴认识你。")
        print("今天想聊点什么？\n")
    else:
        print(f"{short_name}又和你聊上了… 之前聊过的我都记在心里的，你想从哪继续？")
        print("今天想聊点什么？\n")


def _handle_memories(store: MemoryStore, persona_id: str, limit: int) -> None:
    rows = store.list_recent_fragments(persona_id, limit=limit)
    if not rows:
        print("(暂无记忆片段)")
        return
    print(f"-- 近期记忆片段（{persona_id}），最多 {limit} 条 --")
    for i, r in enumerate(rows, start=1):
        preview = r.replace("\n", " ")[:120]
        print(f"{i}. {preview}")


def chat_turn(
    store: MemoryStore,
    cfg: AppConfig,
    persona: Persona,
    session_id: str,
    user_text: str,
    llm: _LLM,
) -> str | None:
    """
    One user utterance: save user → retrieve → prompt → LLM → save assistant → fragment.
    Returns assistant text, or None if LLM fails. User row is always persisted first (§2.4).
    """
    store.save_message(session_id, "user", user_text)
    cap = cfg.recent_messages_limit
    # 跨会话同一 persona 延续短期记忆（新 session_id 也能看到上次对话）
    recent = store.get_recent_messages_for_persona(persona.id, limit=cap + 1)
    history_for_prompt = recent[:-1][-cap:] if len(recent) > 1 else []
    current_user = recent[-1].content if recent else user_text

    fragments = store.search_memories(
        persona.id, user_text, limit=cfg.retrieval_limit
    )
    messages = PromptBuilder.build(
        persona,
        fragments,
        history_for_prompt,
        current_user,
        inject_min=cfg.inject_memory_fragments_min,
        inject_max=cfg.inject_memory_fragments_max,
    )
    parts: list[str] = []
    try:
        for delta in llm.iter_chat_deltas(messages, stream=cfg.stream):
            if delta:
                print(delta, end="", flush=True)
                parts.append(delta)
    except Exception:
        if parts:
            print()
        raise

    reply = "".join(parts).strip()
    if parts:
        print()
    if reply:
        store.save_message(session_id, "assistant", reply)
        store.add_memory_fragment(persona.id, session_id, user_text)
    return reply if reply else None


def run_session(
    store: MemoryStore,
    cfg: AppConfig,
    persona: Persona,
    llm: _LLM,
) -> Literal["exit", "switch"]:
    session_id = store.create_session(persona.id)
    prompt_name = persona.name.split()[0] if persona.name else persona.id
    _opening_greeting(persona, store)

    while True:
        try:
            raw = input(f"{prompt_name}> ")
        except EOFError:
            print("\n[会话已保存]")
            return "exit"
        line = raw.rstrip("\n")
        text = line.strip()

        if text == "/exit":
            print("好的，那我先不打扰你了... 想聊的时候随时找我。")
            print("[会话已保存]")
            return "exit"

        if text == "/switch":
            print("[已结束当前会话，切换人格]")
            return "switch"

        if text == "/memories":
            _handle_memories(store, persona.id, cfg.memories_command_limit)
            continue

        if not text:
            continue

        try:
            chat_turn(store, cfg, persona, session_id, text, llm)
        except Exception as e:
            print(f"[LLM 调用失败] {e}", file=sys.stderr)
            continue


def main() -> None:
    load_dotenv()
    _print_banner()
    root = Path.cwd()
    cfg = load_app_config(root)
    personas_dir = default_personas_dir(root)
    source = YamlPersonaSource(personas_dir)

    try:
        llm: _LLM = LLMClient.for_config(cfg)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)

    while True:
        persona = _choose_persona(source)
        store = MemoryStore(cfg.db_path)
        try:
            outcome = run_session(store, cfg, persona, llm)
        finally:
            store.close()

        if outcome == "exit":
            sys.exit(0)


if __name__ == "__main__":
    main()
