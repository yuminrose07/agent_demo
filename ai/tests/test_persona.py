"""AC1: persona YAML loading."""

from pathlib import Path

from src.persona import YamlPersonaSource


def test_cli_or_persona_lists_all_yaml_personas(project_root: Path) -> None:
    src = YamlPersonaSource(project_root / "config" / "personas")
    ids = {p.id for p in src.list_personas()}
    assert "xiaoyu" in ids
    assert "stub" in ids
