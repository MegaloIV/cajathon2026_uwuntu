"""El nombre y la agencia del asesor (de `perfiles`) se muestran al gerente, pero nunca van al LLM.

Regla 7 de AGENTS.md: el LLM no recibe nombres. Lo que llega al LLM sale de `CommitteeFacts`
(sustento para el comité) y de `ScheduleToExplain` (explicación al cliente), que se arman
con la solicitud y el resultado del motor, no con el historial ni con los perfiles.
"""

import ast
from dataclasses import fields
from pathlib import Path

import pytest

from app.agent.committee import CommitteeFacts
from app.agent.explanation import ScheduleToExplain

AGENT_DIR = Path(__file__).parents[2] / "app" / "agent"
STAFF_SOURCES = ("app.db.evaluations", "app.db.restructuring", "app.db.profiles")


@pytest.mark.parametrize("facts", [CommitteeFacts, ScheduleToExplain])
def test_llm_inputs_have_no_advisor_fields(facts):
    assert not [f.name for f in fields(facts) if "advisor" in f.name or "agency" in f.name]


@pytest.mark.parametrize("module", sorted(AGENT_DIR.glob("*.py")), ids=lambda p: p.name)
def test_agent_does_not_read_profiles_or_saved_history(module):
    tree = ast.parse(module.read_text(encoding="utf-8"))
    imported = {
        node.module
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module is not None
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert not imported & set(STAFF_SOURCES)
    assert "perfiles" not in module.read_text(encoding="utf-8")
