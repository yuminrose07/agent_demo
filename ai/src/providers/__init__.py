"""
LLM 后端扩展点。v0.1 仅实现 OpenAI 兼容协议（见 llm.LLMClient）。

后续可为 anthropic、google 等增加独立 Provider，并在 config `llm_provider` 中注册。
"""

from __future__ import annotations

# 已在代码中接线的标识（未列出的值会在启动时拒绝，避免静默走错 SDK）
SUPPORTED_LLM_PROVIDERS: frozenset[str] = frozenset({"openai_compat"})


def ensure_provider_supported(name: str) -> None:
    if name not in SUPPORTED_LLM_PROVIDERS:
        raise ValueError(
            f"不支持的 llm_provider={name!r}。当前仅支持: {sorted(SUPPORTED_LLM_PROVIDERS)}。"
            "多厂商适配请在 src/providers/ 扩展并在 SUPPORTED_LLM_PROVIDERS 注册。"
        )
