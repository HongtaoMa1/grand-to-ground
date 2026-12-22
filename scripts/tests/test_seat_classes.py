# Regression guard for methodology §2 (the author's side): a new fault-finding seat or stage must be classified here and must point to §2.
"""Seat classes: every agent in agents/ is classified; fault-finding seats are read-only; every skill that
dispatches one names the author's side; the methodology states the rule once.

Run from the plugin root:  python -m pytest -q scripts/tests
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENTS = ROOT / "agents"
SKILLS = ROOT / "skills"
METHODOLOGY = ROOT / "docs" / "METHODOLOGY.md"

CLASSES = {"g2g-logic-critic": "find", "g2g-evidence-critic": "find", "g2g-novelty-critic": "find",
           "g2g-checker": "find", "g2g-defender": "defend", "g2g-writer": "write", "g2g-deducer": "write",
           "g2g-verifier": "gate"}
FIND = sorted(name for name, cls in CLASSES.items() if cls == "find")
WRITE_TOOLS = ("Write", "Edit", "Bash", "NotebookEdit")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def frontmatter_tools(text: str) -> list[str]:
    m = re.match(r"\ufeff?---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return []
    line = next((l for l in m.group(1).splitlines() if l.startswith("tools:")), "tools:")
    return [t.strip() for t in line.split(":", 1)[1].replace("[", "").replace("]", "").split(",") if t.strip()]


class SeatClassTests(unittest.TestCase):
    def test_every_agent_is_classified(self):
        self.assertEqual({p.stem for p in AGENTS.glob("*.md")}, set(CLASSES))

    def test_fault_finding_seats_are_read_only(self):
        for name in FIND:
            tools = frontmatter_tools(read(AGENTS / f"{name}.md"))
            self.assertTrue(tools, f"{name}: no tools: line in the frontmatter")
            self.assertEqual([t for t in tools if t in WRITE_TOOLS], [], name)

    def test_skills_that_dispatch_a_fault_finding_seat_name_the_authors_side(self):
        missing = []
        for skill in sorted(SKILLS.glob("**/SKILL.md")):
            body = read(skill)
            if any(name in body for name in FIND) and "author's side" not in body.lower():
                missing.append(skill.relative_to(ROOT).as_posix())
        self.assertEqual(missing, [])

    def test_the_methodology_states_the_rule_once(self):
        self.assertEqual(read(METHODOLOGY).count("**The author's side.**"), 1)


if __name__ == "__main__":
    unittest.main()
