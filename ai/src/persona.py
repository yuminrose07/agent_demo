"""Persona dataclass and YAML-backed PersonaSource."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import List

import yaml


@dataclass
class Persona:
    id: str
    name: str
    system_prompt: str
    traits: List[str]


class PersonaSource(ABC):
    @abstractmethod
    def list_personas(self) -> List[Persona]:
        ...

    @abstractmethod
    def get(self, persona_id: str) -> Persona:
        ...


def _one_line_blurb(persona: Persona) -> str:
    if persona.traits:
        return str(persona.traits[0])
    for line in persona.system_prompt.splitlines():
        s = line.strip()
        if s:
            return s[:80] + ("…" if len(s) > 80 else "")
    return persona.name


class YamlPersonaSource(PersonaSource):
    """Load all personas from config/personas/*.yaml; never writes to DB."""

    def __init__(self, personas_dir: str | Path) -> None:
        self._dir = Path(personas_dir)
        self._by_id: dict[str, Persona] = {}
        self._load_all()

    def _load_all(self) -> None:
        self._by_id.clear()
        if not self._dir.is_dir():
            return
        for path in sorted(self._dir.glob("*.yaml")):
            with open(path, encoding="utf-8") as f:
                raw = yaml.safe_load(f)
            if not raw or not isinstance(raw, dict):
                continue
            pid = str(raw.get("id", "")).strip()
            if not pid:
                continue
            persona = Persona(
                id=pid,
                name=str(raw.get("name", pid)),
                system_prompt=str(raw.get("system_prompt", "")).strip(),
                traits=list(raw.get("traits") or []),
            )
            self._by_id[persona.id] = persona

    def list_personas(self) -> List[Persona]:
        return sorted(self._by_id.values(), key=lambda p: p.id)

    def get(self, persona_id: str) -> Persona:
        if persona_id not in self._by_id:
            raise KeyError(f"Unknown persona_id: {persona_id!r}")
        return self._by_id[persona_id]

    @staticmethod
    def display_line(persona: Persona) -> str:
        """CLI one-line: name - blurb."""
        return f"{persona.name} - {_one_line_blurb(persona)}"


def default_personas_dir(project_root: Path | None = None) -> Path:
    """config/personas relative to project root (cwd for `python -m src.main`)."""
    root = project_root or Path.cwd()
    return root / "config" / "personas"
