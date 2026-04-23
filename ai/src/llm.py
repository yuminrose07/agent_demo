"""OpenAI Chat Completions client (sync + stream)."""

from __future__ import annotations

import os
import queue
import threading
from typing import Any, Iterator, List, Protocol

from openai import OpenAI

from .config_loader import AppConfig
from .memory import Message
from .providers import ensure_provider_supported

_END = object()


def _env_stream_idle_timeout_s() -> float:
    """Match nanobot: NANOBOT_STREAM_IDLE_TIMEOUT_S; project override: AI_SECRETARY_STREAM_IDLE_TIMEOUT_S."""
    for key in ("AI_SECRETARY_STREAM_IDLE_TIMEOUT_S", "NANOBOT_STREAM_IDLE_TIMEOUT_S"):
        v = os.environ.get(key)
        if v is not None and v.strip() != "":
            return float(v)
    return 90.0


def _env_stream_idle_overrides_yaml() -> bool:
    for key in ("AI_SECRETARY_STREAM_IDLE_TIMEOUT_S", "NANOBOT_STREAM_IDLE_TIMEOUT_S"):
        v = os.environ.get(key)
        if v is not None and v.strip() != "":
            return True
    return False


def _iter_chunks_with_idle_timeout(
    stream: Any, *, idle_s: float
) -> Iterator[Any]:
    """Nanobot-style per-chunk wait; raises StreamStalledError if no chunk within *idle_s*."""
    q: queue.Queue[Any] = queue.Queue()
    err: list[Exception] = []

    def run() -> None:
        try:
            for c in stream:
                q.put(c)
        except Exception as e:
            err.append(e)
        finally:
            q.put(_END)

    threading.Thread(target=run, daemon=True).start()
    while True:
        try:
            item = q.get(timeout=idle_s)
        except queue.Empty:
            raise StreamStalledError(idle_s) from None
        if item is _END:
            if err:
                raise err[0]
            return
        yield item


class StreamStalledError(Exception):
    """Stream produced no data for longer than the configured idle timeout."""

    def __init__(self, idle_s: float) -> None:
        self.idle_s = idle_s
        super().__init__(
            f"流式输出超过 {int(idle_s)} 秒无新数据（与 nanobot 的 stream idle 超时行为一致）"
        )


class LLMClient:
    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gpt-4o-mini",
        base_url: str | None = None,
        stream_idle_timeout_s: float | None = None,
    ) -> None:
        key = api_key or os.environ.get("OPENAI_API_KEY")
        if not key:
            raise ValueError(
                "OPENAI_API_KEY is not set. Add it to .env or the environment."
            )
        kwargs: dict = {"api_key": key}
        b = base_url or os.environ.get("OPENAI_BASE_URL")
        if b:
            kwargs["base_url"] = b
        self._client = OpenAI(**kwargs)
        self._model = model
        self._stream_idle_timeout_s = (
            stream_idle_timeout_s
            if stream_idle_timeout_s is not None
            else _env_stream_idle_timeout_s()
        )

    @classmethod
    def for_config(cls, cfg: AppConfig) -> LLMClient:
        """从 AppConfig 构造；非 openai_compat 的厂商在后续版本接 Provider。"""
        ensure_provider_supported(cfg.llm_provider)
        base = cfg.openai_base_url or os.environ.get("OPENAI_BASE_URL")
        # 与 nanobot 一致：非空环境变量覆盖 yaml（NANOBOT_STREAM_IDLE_TIMEOUT_S 兼容）
        if _env_stream_idle_overrides_yaml():
            stream_idle: float = _env_stream_idle_timeout_s()
        else:
            stream_idle = cfg.stream_idle_timeout_s
        return cls(
            model=cfg.model,
            base_url=base,
            stream_idle_timeout_s=stream_idle,
        )

    def _payload(self, messages: List[Message]) -> list[dict[str, str]]:
        return [{"role": m.role, "content": m.content} for m in messages]

    def iter_chat_deltas(
        self, messages: List[Message], *, stream: bool = True
    ) -> Iterator[str]:
        payload = self._payload(messages)
        if not stream:
            resp = self._client.chat.completions.create(
                model=self._model,
                messages=payload,
            )
            content = (resp.choices[0].message.content or "")
            if content:
                yield content
            return
        create_kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": payload,
            "stream": True,
            # nanobot providers/openai_compat_provider.py
            "stream_options": {"include_usage": True},
        }
        s = self._client.chat.completions.create(**create_kwargs)
        idle = self._stream_idle_timeout_s
        chunk_iter = (
            s if idle <= 0 else _iter_chunks_with_idle_timeout(s, idle_s=idle)
        )
        for chunk in chunk_iter:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            c = getattr(delta, "content", None) if delta else None
            if c:
                yield c

    def chat(
        self, messages: List[Message], *, stream: bool = True
    ) -> str:
        return "".join(self.iter_chat_deltas(messages, stream=stream)).strip()


class LLMClientProto(Protocol):
    def chat(
        self, messages: List[Message], *, stream: bool = True
    ) -> str: ...

    def iter_chat_deltas(
        self, messages: List[Message], *, stream: bool = True
    ) -> Iterator[str]: ...
