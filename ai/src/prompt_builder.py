"""Assemble List[Message] for the LLM: system, memory block, history, current user."""

from __future__ import annotations

from typing import List

from .memory import Message
from .persona import Persona


_MEMORY_PREFIX = "以下是与你过去说过的话相关的片段："


class PromptBuilder:
    @staticmethod
    def build(
        persona: Persona,
        retrieved_fragments: List[str],
        recent_messages: List[Message],
        current_user_text: str,
        inject_min: int = 2,
        inject_max: int = 3,
    ) -> List[Message]:
        """
        Order (§8.2): system (persona); optional factual memory list;
        recent user/assistant (no extra system); current user.
        """
        out: List[Message] = [Message(role="system", content=persona.system_prompt)]
        if retrieved_fragments:
            n = max(inject_min, min(inject_max, len(retrieved_fragments)))
            lines = "\n".join(f"- {f}" for f in retrieved_fragments[:n])
            out.append(
                Message(
                    role="system",
                    content=f"{_MEMORY_PREFIX}\n{lines}",
                )
            )
        # recent_messages should already exclude current turn's user if caller passes
        # history without duplicating current_user_text
        out.extend(recent_messages)
        out.append(Message(role="user", content=current_user_text))
        return out
