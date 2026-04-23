"""Optional app.yaml: db_path, model, recent_limit, retrieval limits."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import yaml


@dataclass
class AppConfig:
    db_path: str
    model: str = "gpt-4o-mini"
    stream: bool = True
    # Per-chunk idle limit (seconds), same idea as nanobot NANOBOT_STREAM_IDLE_TIMEOUT_S; 0 disables.
    stream_idle_timeout_s: float = 90.0
    # openai_compat: OpenAI SDK + any OpenAI-compatible HTTP API (Kimi/Moonshot, etc.)
    llm_provider: str = "openai_compat"
    openai_base_url: str | None = None
    recent_messages_limit: int = 10
    retrieval_limit: int = 5
    inject_memory_fragments_min: int = 2
    inject_memory_fragments_max: int = 3
    memories_command_limit: int = 20


def _defaults(project_root: Path) -> AppConfig:
    return AppConfig(db_path=str(project_root / "data" / "memory.db"))


def load_app_config(project_root: Optional[Path] = None) -> AppConfig:
    root = project_root or Path.cwd()
    path = root / "config" / "app.yaml"
    base = _defaults(root)
    if not path.is_file():
        return base
    with open(path, encoding="utf-8") as f:
        raw: Any = yaml.safe_load(f) or {}
    if not isinstance(raw, dict):
        return base
    kwargs: dict[str, Any] = {}
    if "db_path" in raw:
        kwargs["db_path"] = str(raw["db_path"])
    if "model" in raw:
        kwargs["model"] = str(raw["model"])
    if "stream" in raw:
        kwargs["stream"] = bool(raw["stream"])
    if "stream_idle_timeout_s" in raw and raw["stream_idle_timeout_s"] is not None:
        kwargs["stream_idle_timeout_s"] = float(raw["stream_idle_timeout_s"])
    if "llm_provider" in raw and raw["llm_provider"] is not None:
        kwargs["llm_provider"] = str(raw["llm_provider"])
    if "openai_base_url" in raw:
        v = raw["openai_base_url"]
        kwargs["openai_base_url"] = None if v in (None, "") else str(v)
    for key, attr in (
        ("recent_messages_limit", "recent_messages_limit"),
        ("recent_limit", "recent_messages_limit"),
        ("retrieval_limit", "retrieval_limit"),
        ("inject_memory_fragments_min", "inject_memory_fragments_min"),
        ("inject_memory_fragments_max", "inject_memory_fragments_max"),
        ("memories_command_limit", "memories_command_limit"),
    ):
        if key in raw:
            kwargs[attr] = int(raw[key])
    merged = {**base.__dict__, **kwargs}
    return AppConfig(**merged)
