"""Unit tests for scripts/draft_tool.py (the writing line's pack and check).

Run from the plugin root:  python -m pytest -q scripts/tests

Both fixtures are fictional workspaces:
fixture_draft_en/ - English: a node with a verified revision and a newer revision still under the gate,
                    a conditional theorem, a proposed candidate, ratified and pending A-/D- entries,
                    an open conjecture, a card with two surviving conclusions (one over two lines),
                    and the product 08_drafts/brief/ whose pack, first draft, draft and review table
                    trip each of the six check sections at least once
fixture_draft_zh/ - Chinese: Chinese status words, a bilingual card heading, and the product
                    08_drafts/简报/ on which every check section is clean (the negative control)
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
sys.path.insert(0, str(SCRIPTS))
import draft_tool as dt  # noqa: E402

EN = HERE / "fixture_draft_en"
ZH = HERE / "fixture_draft_zh"
EN_PRODUCT = EN / "g2g" / "08_drafts" / "brief"
ZH_PRODUCT = ZH / "g2g" / "08_drafts" / "简报"
EN_LINE = ("DRAFT brief v1 · parts 1 · findings 9 = 3 corrected + 2 stand + 1 reworded + 1 weakened + 1 refused + "
           "1 unanswered · pins contested 2 · hedges struck 3")
ZH_LINE = ("DRAFT 简报 v2 · parts 1 · findings 2 = 1 corrected + 1 stand + 0 reworded + 0 weakened + 0 refused + "
           "0 unanswered · pins contested 0 · hedges struck 1")


def run_cli(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([sys.executable, str(SCRIPTS / "draft_tool.py"), *args], capture_output=True,
                          env=env if env is not None else {**os.environ, "PYTHONIOENCODING": "utf-8"})


def statement(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return text.split("## Statement\n", 1)[1].split("\n## ", 1)[0].strip()


def rows_of(found: list[dict[str, str]]) -> list[tuple[str, str]]:
    return [(f["row"], f["what"]) for f in found]


class TempMixin:
    def tmpdir(self) -> Path:
        tmp = Path(tempfile.mkdtemp(prefix="draft_tool_"))
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        return tmp

    def copy_product(self, src: Path, leave_out: tuple[str, ...] = ()) -> Path:
        """A copy of the whole fixture workspace (minus the names in ``leave_out``); returns the
        product folder inside it."""
        workspace = src.parents[2]
        dst = self.tmpdir() / workspace.name
        shutil.copytree(workspace, dst, ignore=shutil.ignore_patterns(*leave_out) if leave_out else None)
        return dst / src.relative_to(workspace)

    def make_product(self, files: dict[str, str]) -> Path:
        folder = self.tmpdir() / "g2g" / "08_drafts" / "p"
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text, encoding="utf-8")
        return folder


# --------------------------------------------------------------------------- pack
class PackTests(TempMixin, unittest.TestCase):
    IDS = ["P-0002", "P-0003", "A-01", "D-01", "CJ-01"]

    def pack(self, workspace: Path, ids: list[str], cards: list[str] | None = None, force: bool = False,
             out: Path | None = None) -> tuple[dict, Path]:
        out = out or self.tmpdir() / "product"
        return dt.run_pack(workspace, ids, cards or [], out, force), out

    def test_verbatim_copy_and_no_record_ids_in_blocks(self):
        result, out = self.pack(EN, self.IDS, ["C-001"])
        self.assertEqual(result["exit_code"], dt.EXIT_OK)
        claims = (out / "_work" / "claims.md").read_text(encoding="utf-8")
        theory = EN / "g2g" / "07_theory" / "propositions"
        self.assertIn("[1] theorem — " + statement(theory / "P-0002.1.md") + "\n", claims)
        self.assertIn("[2] conditional on [5] — " + statement(theory / "P-0003.md") + "\n", claims)
        self.assertIn("[3] assumption — Every agent i has a consumption level x_i ≥ 0.\n", claims)
        self.assertIn("[4] definition — The reference level r_i > 0 is the mean consumption of agent i's peer group.\n",
                      claims)
        self.assertIn("[5] conjecture (status open) — The peer group of every agent is fixed over the horizon.\n", claims)
        self.assertIn("[7] surviving conclusion — The association holds within each of the three income bands\n"
                      "   surveyed in 2025.\n", claims)
        self.assertNotIn("Derivation", claims)
        self.assertNotIn("Step 1", claims)
        self.assertIsNone(re.search(r"\b(?:P-\d{4}|[AD]-\d{2}|CJ-\d{2}|C-\d{3})", claims), claims)

    def test_concordance(self):
        _, out = self.pack(EN, self.IDS, ["C-001"])
        rows = (out / "concordance.md").read_text(encoding="utf-8").splitlines()
        self.assertIn("| n | record ID | file | content_sha (if any) |", rows)
        self.assertEqual(rows[-7:], [
            "| 1 | P-0002.1 (bare P-0002: highest verified revision) | g2g/07_theory/propositions/P-0002.1.md | 3c4d5e6f7081 |",
            "| 2 | P-0003 | g2g/07_theory/propositions/P-0003.md | 4d5e6f708192 |",
            "| 3 | A-01 | g2g/07_theory/axioms.md | — |",
            "| 4 | D-01 | g2g/07_theory/axioms.md | — |",
            "| 5 | CJ-01 | g2g/07_theory/conjectures.md | — |",
            "| 6 | C-001 #1 | g2g/03_records/card-C001.md | — |",
            "| 7 | C-001 #2 | g2g/03_records/card-C001.md | — |"])

    def test_revision_resolution(self):
        result, _ = self.pack(EN / "g2g", ["P-0002", "P-0002.1", "P-0002.2"])
        got = [(c.asked, c.record_id, c.note, c.flag) for c in result["claims"]]
        self.assertEqual(got, [("P-0002", "P-0002.1", "highest verified revision", ""),
                               ("P-0002.1", "P-0002.1", "", ""),
                               ("P-0002.2", "P-0002.2", "", "NOT VERIFIED (status: proposed)")])
        self.assertEqual(result["exit_code"], dt.EXIT_FLAGGED)

    def test_unverified_pending_and_missing_exit_1(self):
        out = self.tmpdir() / "product"
        result = run_cli("pack", str(EN), "--ids", "P-0004,A-02,P-0099", "--cards", "C-009", "--out", str(out))
        self.assertEqual(result.returncode, dt.EXIT_FLAGGED, result.stderr)
        text = result.stdout.decode("utf-8")
        self.assertIn("[1] P-0004 · conditional on CJ-01 — NOT VERIFIED (status: proposed)", text)
        self.assertIn("condition not in the pack: CJ-01", text)
        self.assertIn("[2] A-02 · assumption — PENDING", text)
        self.assertIn("not found: P-0099", text)
        self.assertIn("not found: C-009", text)
        self.assertTrue(text.rstrip().endswith("flagged: P-0004 NOT VERIFIED (status: proposed); A-02 PENDING; "
                                               "P-0099 not found; C-009 not found"))
        claims = (out / "_work" / "claims.md").read_text(encoding="utf-8")
        self.assertIn("[1] conditional on CJ-01 — NOT VERIFIED (status: proposed) — Mean satisfaction", claims)
        self.assertIn("[2] assumption — PENDING — Utility U", claims)

    def test_clean_pack_exit_0(self):
        result = run_cli("pack", str(EN / "g2g"), "--ids", "P-0001,A-01", "--out", str(self.tmpdir() / "p"))
        self.assertEqual(result.returncode, dt.EXIT_OK, result.stderr)
        self.assertTrue(result.stdout.decode("utf-8").rstrip().endswith("flagged: none"))

    def test_concordance_not_overwritten_without_force(self):
        out = self.tmpdir() / "product"
        self.assertEqual(run_cli("pack", str(EN), "--ids", "P-0001", "--out", str(out)).returncode, dt.EXIT_OK)
        before = (out / "concordance.md").read_bytes()
        result = run_cli("pack", str(EN), "--ids", "A-01,D-01", "--out", str(out))
        self.assertEqual((result.returncode, result.stdout), (dt.EXIT_USAGE, b""))
        self.assertIn(b"error:", result.stderr)
        self.assertIn(b"--force", result.stderr)
        self.assertEqual((out / "concordance.md").read_bytes(), before)
        self.assertEqual(run_cli("pack", str(EN), "--ids", "A-01,D-01", "--out", str(out), "--force").returncode,
                         dt.EXIT_OK)
        self.assertIn("| 2 | D-01 |", (out / "concordance.md").read_text(encoding="utf-8"))

    def test_chinese_workspace(self):
        result, out = self.pack(ZH, ["P-0001", "CJ-01", "A-01", "A-02"], ["C-003"])
        self.assertEqual(result["exit_code"], dt.EXIT_FLAGGED)  # A-02 is 待批
        claims = (out / "_work" / "claims.md").read_text(encoding="utf-8")
        self.assertIn("[1] conditional on [2] — 在同伴群体固定的条件下（[GUESS]）：同一群体中消费相等的两个主体，其比率相等。\n",
                      claims)
        self.assertIn("[2] conjecture (status open) — 同伴群体在整个时段内固定不变。\n", claims)
        self.assertIn("[3] assumption — 每个主体 i 的消费水平 x_i ≥ 0。\n", claims)
        self.assertIn("[4] assumption — PENDING — 效用对自身消费严格递增。\n", claims)
        self.assertIn("[5] surviving conclusion — 在调查样本中，参照水平较高的家庭在消费相同时报告的满意度较低。\n", claims)
        self.assertEqual(result["flagged"], ["A-02 PENDING"])

    def test_usage_errors(self):
        out = self.tmpdir() / "p"
        for args in (("pack", str(EN), "--ids", "X-1", "--out", str(out)),
                     ("pack", str(EN), "--out", str(out)),
                     ("pack", str(HERE / "fixture_ok" / "g2g" / "07_theory"), "--ids", "A-01", "--out", str(out)),
                     ("pack", str(EN), "--ids", "A-01")):
            result = run_cli(*args)
            self.assertEqual(result.returncode, dt.EXIT_USAGE, args)
        self.assertFalse(out.exists())


# --------------------------------------------------------------------------- check
class CheckSectionTests(TempMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = dt.run_check(EN_PRODUCT)
        cls.zh = dt.run_check(ZH_PRODUCT)

    def test_1_quotations_not_where_they_point(self):
        self.assertEqual(rows_of(self.en["sections"]["quotes"]), [
            ("pack §3", "limit with no source line (no one called for it)"),
            ("pack §3", "source quotation not found in g2g/00_programme.md"),
            ("pack §3", "source file not found: notes/missing.md"),
            ("5", "correction with no pin (against is —)"),
            ("6", "sentence not found in first/"),
            ("6", "against: quotation not found in pack.md"),
            ("7", "against: file not found: notes/nowhere.md")])
        self.assertEqual(self.zh["sections"]["quotes"], [])

    def test_2_applied_with_no_answer(self):
        self.assertEqual([f["row"] for f in self.en["sections"]["unanswered_applied"]], ["4", "12"])
        self.assertEqual(self.zh["sections"]["unanswered_applied"], [])

    def test_3_untraced_changes(self):
        self.assertEqual([(f["row"], f["quote"]) for f in self.en["sections"]["untraced"]],
                         [("brief.md:7", "This sentence was quietly added by the writer."),
                          ("first/brief.md:8", "This sentence was quietly dropped by the writer.")])
        self.assertEqual(self.zh["sections"]["untraced"], [])

    def test_4_repeats(self):
        rep = self.en["sections"]["repeats"]
        self.assertEqual(rep["sentences"], [{"sentence": "Agents compare their consumption with a reference level.",
                                             "count": 2, "where": ["brief.md:3", "brief.md:8"]}])
        self.assertEqual(rep["openings"], [{"opening": "agents compare their consumption", "count": 3}])
        self.assertEqual(self.zh["sections"]["repeats"], {"sentences": [], "openings": []})

    def test_4_chinese_openings(self):
        # the opening is the first 6 characters: these three differ in the 6th, so nothing is reported
        folder = self.make_product({"a.md": "本结论只在甲市场成立。本结论只在乙市场成立。\n本结论只在丙市场成立。\n本结论成立。\n"})
        self.assertEqual(dt.run_check(folder)["sections"]["repeats"], {"sentences": [], "openings": []})
        folder = self.make_product({"a.md": "本结论只在市场甲成立。本结论只在市场乙成立。\n本结论只在市场丙成立。\n"})
        rep = dt.run_check(folder)["sections"]["repeats"]
        self.assertEqual(rep["openings"], [{"opening": "本结论只在市", "count": 3}])

    def test_5_criticisms_without_answer(self):
        self.assertEqual([f["quote"] for f in self.en["sections"]["criticisms_without_answer"]],
                         ["no out-of-sample test (evidence critic)"])
        self.assertEqual(self.zh["sections"]["criticisms_without_answer"], [])

    def test_6_tally_line(self):
        self.assertEqual(self.en["line"], EN_LINE)
        self.assertEqual(self.en["tally"], {"n": 9, "c": 3, "s": 2, "r": 1, "w": 1, "t": 2, "q": 1, "h": 3, "k": 1})
        self.assertEqual(self.en["uncounted"], [{"row": "13", "what": "hedge row with disposition 'stand' "
                                                                       "(only strike is counted)"}])
        self.assertEqual(self.zh["line"], ZH_LINE)
        self.assertEqual(self.zh["uncounted"], [])

    def test_escaped_pipe_in_a_cell(self):
        rows = dt.review_rows((EN_PRODUCT / "review.md").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 13)  # two tables
        self.assertEqual(rows[10].author, 'reword at the same strength: "held constant | fixed"')
        self.assertEqual(rows[10].disp, "reword")


class CheckStateTests(TempMixin, unittest.TestCase):
    def test_no_review_table_yet(self):
        folder = self.copy_product(EN_PRODUCT, leave_out=("review.md",))
        res = dt.run_check(folder)
        self.assertEqual([f["row"] for f in res["sections"]["quotes"]], ["pack §3"] * 3)
        self.assertEqual(res["sections"]["unanswered_applied"], dt.NO_REVIEW)
        self.assertEqual(res["sections"]["untraced"], dt.NO_REVIEW)
        self.assertEqual(res["line"], "DRAFT brief v1 · parts 1 · findings 0 = 0 corrected + 0 stand + 0 reworded + "
                                      "0 weakened + 0 refused + 0 unanswered · pins contested 0 · hedges struck 0")
        text = dt.render_check(res)
        self.assertIn("  review rows: no review table yet", text)
        self.assertEqual(text.splitlines()[-1], res["line"])

    def test_no_first_draft(self):
        folder = self.copy_product(EN_PRODUCT, leave_out=("first",))
        res = dt.run_check(folder)
        self.assertEqual(res["sections"]["untraced"], dt.NO_FIRST)
        self.assertIn(("1", "sentence not found in the current draft"), rows_of(res["sections"]["quotes"]))
        self.assertEqual(res["line"], EN_LINE)

    def test_name_falls_back_to_the_folder(self):
        folder = self.make_product({"a.md": "One sentence that is long enough.\n"})
        self.assertTrue(dt.run_check(folder)["line"].startswith("DRAFT p v? · parts 1 · findings 0 = "))

    def test_crlf_and_bom(self):
        folder = self.copy_product(ZH_PRODUCT)
        for path in folder.rglob("*.md"):
            text = path.read_text(encoding="utf-8")
            path.write_bytes(b"\xef\xbb\xbf" + text.replace("\n", "\r\n").encode("utf-8"))
        res = dt.run_check(folder)
        self.assertEqual(res["line"], ZH_LINE)
        self.assertEqual(res["sections"]["untraced"], [])

    def test_sentence_split(self):
        text = ("# Title is dropped entirely here\n% a LaTeX comment that is long\n| a | table | row |\n"
                "\\begin{theorem} long enough\n\\label{thm:one-two-three}\n"
                "First sentence here.  Second   sentence\there! Third? e.g.\n"
                "中文第一句在这里。第二句也够长吗？短。\n")
        self.assertEqual(dt.sentences(text), [("First sentence here.", 6), ("Second sentence here!", 6),
                                              ("中文第一句在这里。", 7), ("第二句也够长吗？", 7)])


class CheckCliTests(unittest.TestCase):
    def test_text_output_and_exit_code(self):
        result = run_cli("check", str(EN_PRODUCT))
        self.assertEqual(result.returncode, dt.EXIT_OK, result.stderr)
        lines = result.stdout.decode("utf-8").splitlines()
        self.assertEqual(lines[-1], EN_LINE)
        for head in ("1. quotations", "2. applied", "3. changes", "4. repeats", "5. criticisms", "6. tally"):
            self.assertTrue(any(l.startswith(head) for l in lines), head)

    def test_json(self):
        result = run_cli("check", str(EN_PRODUCT), "--json")
        data = json.loads(result.stdout.decode("utf-8"))
        self.assertEqual(result.returncode, dt.EXIT_OK)
        self.assertEqual(set(data["sections"]), {"quotes", "unanswered_applied", "untraced", "repeats",
                                                 "criticisms_without_answer"})
        self.assertEqual((data["line"], data["exit_code"], data["name"], data["draft_version"]),
                         (EN_LINE, 0, "brief", "1"))

    def test_nothing_is_written(self):
        before = {p: p.read_bytes() for p in EN.rglob("*") if p.is_file()}
        run_cli("check", str(EN_PRODUCT))
        run_cli("check", str(EN_PRODUCT), "--json")
        self.assertEqual(before, {p: p.read_bytes() for p in EN.rglob("*") if p.is_file()})

    def test_usage_error(self):
        result = run_cli("check", str(HERE / "no_such_product"))
        self.assertEqual((result.returncode, result.stdout), (dt.EXIT_USAGE, b""))
        self.assertIn(b"error:", result.stderr)

    def test_utf8_without_pythonioencoding(self):
        env = {k: v for k, v in os.environ.items() if k != "PYTHONIOENCODING"}
        result = run_cli("check", str(ZH_PRODUCT), env=env)
        self.assertEqual(result.returncode, dt.EXIT_OK, result.stderr)
        self.assertEqual(result.stdout.decode("utf-8").splitlines()[-1], ZH_LINE)

    def test_version(self):
        self.assertEqual(run_cli("--version").stdout.decode("utf-8").strip(), f"draft_tool {dt.VERSION}")
        self.assertEqual(dt.VERSION, "0.5.1")

    def test_console_fallback_never_raises(self):
        with mock.patch.object(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="cp1252")):
            self.assertEqual(dt._console_safe("DRAFT 简报 v2 · parts 1 — ×2 → ok", False),
                             "DRAFT ?? v2 , parts 1 - x2 -> ok")


if __name__ == "__main__":
    unittest.main()
