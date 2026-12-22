#!/usr/bin/env python3
"""draft_tool.py - the writing line's two mechanical steps (docs/METHODOLOGY.md §8, g2g-draft).

``pack``  copies claims from the record, verbatim, into a product folder: the Statement of each
          named proposition node (a bare ID resolves to its highest verified revision), the named
          A-/D- entries of ``axioms.md``, the named CJ- entries of ``conjectures.md`` and the
          "Surviving conclusions" of the named cards.  It numbers them locally, writes
          ``<product>/_work/claims.md`` (no record IDs in the blocks) and ``<product>/concordance.md``
          (local number <-> record ID, for the checker only).
``check`` reads a product folder (``g2g/08_drafts/<name>/``) and reports six things: quotations
          not found where they point, findings applied with no answer from the author's side,
          changes since ``first/`` that no row of ``review.md`` accounts for, repeats, criticisms in
          the pack without an answer, and the tally line computed from the review table.  It reports
          only and never gates.

Pure standard library, Python >= 3.10, UTF-8 file IO.  Usage::

    python scripts/draft_tool.py pack <workspace> --ids P-0041,A-15,D-09,CJ-231 [--cards C-012,...] --out <product folder> [--force]
    python scripts/draft_tool.py check <product folder> [--json]
    python "${CLAUDE_PLUGIN_ROOT}/scripts/draft_tool.py" check g2g/08_drafts/<name>   # the form g2g-draft uses

``<workspace>`` is the ``g2g/`` folder or the folder containing it.  Exit codes: ``pack`` 0 clean,
1 when any named ID is NOT VERIFIED, PENDING (or otherwise not ratified) or not found, 2 on a usage
or IO error (an existing ``concordance.md`` without ``--force`` included; nothing is then written);
``check`` 0 always, 2 on a usage or IO error.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pg_check  # noqa: E402  (shared parsers: frontmatter, sections, registries, table cells, revisions)

VERSION = "0.5.0"
EXIT_OK = 0
EXIT_FLAGGED = 1
EXIT_USAGE = 2
WORKSPACE_DIRNAME = "g2g"
#: Report glyphs and their ASCII fallback, used when stdout could not be switched to UTF-8.
ASCII_FALLBACK = (("—", "-"), ("·", ","), ("→", "->"), ("↔", "<->"), ("…", "..."), ("×", "x"))

P_ID_RE = re.compile(r"^P-\d{4}(?:\.\d+)?$")
AD_ID_RE = re.compile(r"^[AD]-\d{2,}$")
CJ_ID_RE = re.compile(r"^CJ-\d{2,}$")
CARD_ID_RE = re.compile(r"^C-?(\d+)$")
#: Where an A-/D-/CJ- entry's own text ends and its bookkeeping begins (templates: `· source: … · status: …`).
ENTRY_TAIL_RE = re.compile(r"\s+·\s*(?:source|status|来源|状态)\s*[:：]?", re.I)
ENTRY_HEAD_STRIP = " \t*`_·:：—–-|"
LIST_ITEM_RE = re.compile(r"^\s{0,3}(?:\d+[.)]|[-*+])\s+")

PART_SUFFIXES = (".md", ".tex", ".txt")
NOT_PARTS = ("pack.md", "concordance.md", "review.md")
REVIEW_HEADER = ("#", "where", "sentence (quote)", "finding", "against (quote · file — or —)",
                 "author's side", "disposition", "what changed (quote — or —)")
DISPOSITIONS = ("correct", "stand", "reword", "weaken", "strike", "refused", "inert")
NONE_CELLS = ("", "—", "–", "-", "--")
QUOTE_PAIRS = (('"', '"'), ("“", "”"), ("「", "」"), ("『", "』"), ("‘", "’"), ("'", "'"), ("`", "`"))
SKIP_LINE_PREFIXES = ("#", "%", "|", "\\begin", "\\end", "\\label")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？!?])|(?<=\.)(?=\s)")
MIN_SENTENCE = 8
NO_REVIEW = "no review table yet"
NO_FIRST = "no first draft frozen — changes cannot be traced"


class UsageError(Exception):
    """A usage or IO problem: exit 2, nothing written."""


# --------------------------------------------------------------------------- shared helpers
def read_text(path: Path) -> str:
    try:
        return pg_check.read_text(path)
    except UnicodeDecodeError as exc:
        raise UsageError(f"{path}: not UTF-8 ({exc.reason})") from exc
    except OSError as exc:
        raise UsageError(f"{path}: {exc.strerror or exc}") from exc


def norm_ws(text: str) -> str:
    """Runs of whitespace collapsed to one space, ends stripped - the form every "found" test uses."""
    return re.sub(r"\s+", " ", text).strip()


def find_section(sections: dict[str, str], key: str) -> str | None:
    """The section named ``key`` (lower case): ``## Key``, ``## Key (note)``, or the bilingual
    ``## 中文（Key）`` / ``## 中文 (Key)`` form.  ``sections`` comes from ``pg_check.split_sections``."""
    for name, text in sections.items():
        if name == key or name.startswith(key + " ") or name.startswith(key + "(") \
                or f"（{key}" in name or f"({key}" in name:
            return text
    return None


def strip_blank_edges(text: str) -> str:
    """The section text verbatim, minus the blank lines around it."""
    lines = text.splitlines()
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines)


def esc_cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ").strip() or "—"


def is_none(cell: str) -> bool:
    return cell.strip() in NONE_CELLS


def unquote(text: str) -> str:
    """One layer of surrounding quotation marks or backticks removed."""
    s = text.strip()
    for opener, closer in QUOTE_PAIRS:
        if len(s) >= 2 and s.startswith(opener) and s.endswith(closer):
            return s[len(opener):-len(closer)].strip()
    return s


def detect_workspace(arg: Path) -> Path:
    """The ``g2g/`` folder for ``g2g/`` itself or the folder containing it."""
    p = arg.resolve()
    if (p / WORKSPACE_DIRNAME).is_dir():
        return p / WORKSPACE_DIRNAME
    if p.is_dir() and (p.name == WORKSPACE_DIRNAME or (p / "07_theory").is_dir() or (p / "03_records").is_dir()):
        return p
    raise UsageError(f"no {WORKSPACE_DIRNAME}/ workspace found at {arg}")


# --------------------------------------------------------------------------- pack
@dataclass
class Claim:
    record_id: str          # the ID as it resolved (P-0002.1, A-01, CJ-01, C-012 #1)
    asked: str              # the ID as given
    label: str              # theorem | conditional on … | conjecture (status …) | assumption | definition | …
    text: str               # verbatim
    file: str               # relative to the folder containing g2g/
    sha: str = ""
    note: str = ""          # e.g. "highest verified revision"
    flag: str = ""          # NOT VERIFIED (status: …) | PENDING | NOT RATIFIED (status: …)
    conditions: list[str] = field(default_factory=list)


def _entry_text(lines: list[str], i: int, match: re.Match[str], entry_re: re.Pattern[str]) -> str:
    """The text of the registry entry on line ``i``: what follows its ID, up to its ``· source:`` /
    ``· status:`` bookkeeping; an entry whose line holds only the ID (a heading) takes the lines
    below it up to the next entry, heading or blank line."""
    rest = lines[i][match.end():].lstrip(ENTRY_HEAD_STRIP)
    if not rest.strip():
        body = []
        for follow in lines[i + 1:]:
            if not follow.strip() or follow.startswith("#") or entry_re.match(follow):
                break
            body.append(follow)
        rest = "\n".join(body)
    tail = ENTRY_TAIL_RE.search(rest)
    return (rest[:tail.start()] if tail else rest).strip()


def registry_entry(path: Path, rid: str, entry_re: re.Pattern[str]) -> str | None:
    if not path.is_file():
        return None
    lines = read_text(path).splitlines()
    for i, line in enumerate(lines):
        m = entry_re.match(line)
        if m and m.group(1) == rid:
            return _entry_text(lines, i, m, entry_re)
    return None


def card_items(text: str) -> list[str]:
    """The items of a card's "Surviving conclusions" section (list markers dropped, continuation
    lines kept verbatim); the whole section as one item when it holds no list."""
    items: list[list[str]] = []
    for line in text.splitlines():
        m = LIST_ITEM_RE.match(line)
        if m:
            items.append([line[m.end():]])
        elif items and line.strip():
            items[-1].append(line)
    if not items:
        whole = strip_blank_edges(text)
        return [whole] if whole else []
    return ["\n".join(item).strip() for item in items if "\n".join(item).strip()]


def collect_claims(workspace: Path, ids: list[str], cards: list[str]) -> tuple[list[Claim], list[str]]:
    """Every named record, in the order given; returns (claims, IDs not found)."""
    root = workspace.parent
    theory = workspace / "07_theory"
    try:
        prog = pg_check.load_programme(root, theory) if theory.is_dir() else None
    except (OSError, UnicodeDecodeError) as exc:
        raise UsageError(f"{theory}: {exc}") from exc
    claims: list[Claim] = []
    missing: list[str] = []
    for rid in ids:
        if P_ID_RE.match(rid):
            node = pg_check.resolve_ref(prog, rid) if prog else None
            text = find_section(node.sections, "statement") if node else None
            if node is None or text is None or not strip_blank_edges(text):
                missing.append(rid if node is None else f"{rid} (no Statement section in {node.rel})")
                continue
            claim = Claim(node.id, rid, "definition" if node.kind == "definition" else "theorem",
                          strip_blank_edges(text), node.rel, sha=node.content_sha,
                          conditions=list(node.conditional_on))
            if node.id != rid:
                claim.note = ("highest verified revision" if node.status == "verified"
                              else "no verified revision; highest current revision")
            if node.status != "verified":
                claim.flag = f"NOT VERIFIED (status: {node.status or 'empty'})"
            claims.append(claim)
        elif AD_ID_RE.match(rid) or CJ_ID_RE.match(rid):
            is_cj = rid.startswith("CJ-")
            path = theory / ("conjectures.md" if is_cj else "axioms.md")
            entry_re = pg_check.CJ_ENTRY_RE if is_cj else pg_check.AXIOM_ENTRY_RE
            text = registry_entry(path, rid, entry_re)
            if not text:
                missing.append(rid)
                continue
            status_re = pg_check.CJ_STATUS_RE if is_cj else pg_check.AXIOM_STATUS_RE
            status = pg_check.parse_registry(read_text(path), entry_re, status_re).get(rid, "unknown")
            rel = pg_check.relpath(path, root)
            if is_cj:
                claims.append(Claim(rid, rid, f"conjecture (status {status})", text, rel))
            else:
                claim = Claim(rid, rid, "assumption" if rid.startswith("A-") else "definition", text, rel)
                if status == "pending":
                    claim.flag = "PENDING"
                elif status != "ratified":
                    claim.flag = f"NOT RATIFIED (status: {status})"
                claims.append(claim)
    for cid in cards:
        digits = CARD_ID_RE.match(cid).group(1)
        path = workspace / "03_records" / f"card-C{digits}.md"
        if not path.is_file():
            missing.append(cid)
            continue
        _, body = pg_check.parse_frontmatter(read_text(path))
        section = find_section(pg_check.split_sections(body), "surviving conclusions")
        items = card_items(section) if section is not None else []
        if not items:
            missing.append(f"{cid} (no Surviving conclusions in {pg_check.relpath(path, root)})")
            continue
        for k, item in enumerate(items, 1):
            claims.append(Claim(f"C-{digits} #{k}", cid, "surviving conclusion", item, pg_check.relpath(path, root)))
    return claims, missing


def label_of(claim: Claim, local: dict[str, int]) -> str:
    """The block's label; a condition on a conjecture that is in the pack is cited by its local number."""
    label = claim.label
    if claim.conditions:
        refs = [f"[{local[c]}]" if c in local else c for c in claim.conditions]
        label = "conditional on " + ", ".join(refs)
    return label + (f" — {claim.flag}" if claim.flag else "")


def render_claims(claims: list[Claim]) -> str:
    local = {c.record_id: n for n, c in enumerate(claims, 1)}
    blocks = [f"[{n}] {label_of(c, local)} — {c.text}" for n, c in enumerate(claims, 1)]
    head = ("# Claims (copied from the record by draft_tool.py pack, never retyped; local numbers — "
            "the map to record IDs is concordance.md)")
    return head + "\n\n" + "\n\n".join(blocks) + "\n"


def render_concordance(claims: list[Claim]) -> str:
    rows = []
    for n, c in enumerate(claims, 1):
        rid = c.record_id if not c.note else f"{c.record_id} (bare {c.asked}: {c.note})"
        if c.flag:
            rid += f" · {c.flag}"
        rows.append(f"| {n} | {esc_cell(rid)} | {esc_cell(c.file)} | {esc_cell(c.sha)} |")
    head = ["# Concordance — local number ↔ record ID (the checker sees this file; the writer does not)", "",
            "| n | record ID | file | content_sha (if any) |", "|---|---|---|---|"]
    return "\n".join(head + rows) + "\n"


def split_ids(raw: str | None) -> list[str]:
    return [x.strip() for x in (raw or "").split(",") if x.strip()]


def run_pack(workspace_arg: Path, ids: list[str], cards: list[str], out: Path, force: bool) -> dict[str, object]:
    bad = [x for x in ids if not (P_ID_RE.match(x) or AD_ID_RE.match(x) or CJ_ID_RE.match(x))]
    bad += [x for x in cards if not CARD_ID_RE.match(x)]
    if bad:
        raise UsageError("not a P-, A-, D-, CJ- or card ID: " + ", ".join(bad))
    if not ids and not cards:
        raise UsageError("nothing to pack: give --ids and/or --cards")
    workspace = detect_workspace(workspace_arg)
    concordance = out / "concordance.md"
    if concordance.exists() and not force:
        raise UsageError(f"{concordance} exists; not overwritten (pass --force to replace it)")
    claims, missing = collect_claims(workspace, list(dict.fromkeys(ids)), list(dict.fromkeys(cards)))
    try:
        (out / "_work").mkdir(parents=True, exist_ok=True)
        (out / "_work" / "claims.md").write_text(render_claims(claims), encoding="utf-8", newline="\n")
        concordance.write_text(render_concordance(claims), encoding="utf-8", newline="\n")
    except OSError as exc:
        raise UsageError(f"{out}: {exc.strerror or exc}") from exc
    flagged = [f"{c.asked} {c.flag}" for c in claims if c.flag] + [f"{m} not found" for m in missing]
    return {"claims": claims, "missing": missing, "flagged": flagged,
            "exit_code": EXIT_FLAGGED if flagged else EXIT_OK}


def render_pack(result: dict[str, object], out: Path) -> str:
    claims: list[Claim] = result["claims"]  # type: ignore[assignment]
    lines = [f"pack: {len(claims)} claim(s) → {out / '_work' / 'claims.md'} · {out / 'concordance.md'}"]
    local = {c.record_id: n for n, c in enumerate(claims, 1)}
    for n, c in enumerate(claims, 1):
        how = f"{c.asked} → {c.record_id} ({c.note})" if c.note else c.record_id
        lines.append(f"  [{n}] {how} · {label_of(c, local)}")
        outside = [cj for cj in c.conditions if cj not in local]
        if outside:
            lines.append(f"      condition not in the pack: {', '.join(outside)} (add it to --ids to cite it by number)")
    for m in result["missing"]:  # type: ignore[union-attr]
        lines.append(f"  not found: {m}")
    flagged = result["flagged"]
    lines.append("flagged: " + ("; ".join(flagged) if flagged else "none"))  # type: ignore[arg-type]
    return "\n".join(lines)


# --------------------------------------------------------------------------- check: reading
@dataclass
class Row:
    num: str
    where: str
    sentence: str
    finding: str
    against: str
    author: str
    disposition: str
    changed: str

    @property
    def disp(self) -> str:
        words = self.disposition.strip().strip("`*").split()
        return words[0].strip("`*.,;").lower() if words else ""

    @property
    def is_hedge(self) -> bool:
        return self.finding.strip().strip("`*").lower().startswith("hedge")

    @property
    def contested(self) -> bool:
        return self.author.strip().strip("`*").lower().startswith("pin contested")


def _cells(line: str) -> list[str]:
    return [c.replace("\\|", "|") for c in pg_check._cells(line)]


def _header_key(cells: list[str]) -> tuple[str, ...]:
    return tuple(norm_ws(c.replace("’", "'")).lower() for c in cells)


def review_rows(text: str) -> list[Row]:
    """Every row of every table in ``review.md`` whose header is the review-table header."""
    rows: list[Row] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].strip().startswith("|") and _header_key(_cells(lines[i])) == REVIEW_HEADER:
            i += 1
            while i < len(lines) and lines[i].strip().startswith("|"):
                if not pg_check._is_sep_row(lines[i].strip()):
                    cells = (_cells(lines[i]) + [""] * 8)[:8]
                    rows.append(Row(*cells))
                i += 1
            continue
        i += 1
    return rows


def review_title(text: str) -> tuple[str, str] | None:
    m = re.search(r"^#\s+(?:Review|Pack)\s*[—–-]\s*(.+?)\s+v(\S+)\s*$", text, re.M)
    return (m.group(1).strip(), m.group(2)) if m else None


def pack_section(text: str, number: int) -> str:
    out, inside = [], False
    for line in text.splitlines():
        if re.match(r"^##\s", line):
            inside = bool(re.match(rf"^##\s+{number}\.", line))
            continue
        if inside:
            out.append(line)
    return "\n".join(out)


def table_body(text: str) -> list[list[str]]:
    """The data rows of the Markdown tables in ``text`` (header and separator rows skipped)."""
    lines = [l.strip() for l in text.splitlines()]
    rows = []
    for i, line in enumerate(lines):
        if not line.startswith("|") or pg_check._is_sep_row(line):
            continue
        if i + 1 < len(lines) and pg_check._is_sep_row(lines[i + 1]):
            continue  # header row
        rows.append(_cells(line))
    return rows


def sentences(text: str) -> list[tuple[str, int]]:
    """``(sentence, line number)``: split at 。！？!? and at a ``.`` followed by whitespace, and at
    every line break; lines starting with # % | \\begin \\end \\label dropped; whitespace collapsed;
    sentences shorter than 8 characters dropped."""
    out = []
    for no, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(SKIP_LINE_PREFIXES):
            continue
        for piece in SENTENCE_SPLIT_RE.split(line):
            s = norm_ws(piece)
            if len(s) >= MIN_SENTENCE:
                out.append((s, no))
    return out


@dataclass
class Product:
    folder: Path
    bases: list[Path]
    pack: str | None
    parts: dict[str, str]
    first: dict[str, str] | None
    review: str | None


def load_product(folder: Path) -> Product:
    folder = folder.resolve()
    if not folder.is_dir():
        raise UsageError(f"no product folder at {folder}")
    bases = [folder]
    for anc in folder.parents:
        if anc.name == WORKSPACE_DIRNAME:
            bases += [anc.parent, anc]
            break

    def part_files(d: Path) -> dict[str, str]:
        return {p.name: read_text(p) for p in sorted(d.iterdir())
                if p.is_file() and p.suffix.lower() in PART_SUFFIXES and p.name not in NOT_PARTS}

    first_dir = folder / "first"
    return Product(folder=folder, bases=bases,
                   pack=read_text(folder / "pack.md") if (folder / "pack.md").is_file() else None,
                   parts=part_files(folder),
                   first=part_files(first_dir) if first_dir.is_dir() else None,
                   review=read_text(folder / "review.md") if (folder / "review.md").is_file() else None)


def resolve_file(prod: Product, name: str) -> Path | None:
    """A named file, relative to the product folder, then the workspace root (the folder holding
    ``g2g/``, then ``g2g/`` itself), then as an absolute path; a ``:line`` suffix or a trailing note
    after the file name is tolerated."""
    raw = unquote(name.strip())
    tries = [raw, re.sub(r":\d+(?:[-–]\d+)?$", "", raw), re.split(r"[\s,;§#]", raw, maxsplit=1)[0]]
    for cand in dict.fromkeys(t for t in tries if t):
        cand = re.sub(r":\d+(?:[-–]\d+)?$", "", cand)
        for base in prod.bases:
            p = base / cand
            if p.is_file():
                return p
        p = Path(cand)
        if p.is_absolute() and p.is_file():
            return p
    return None


def split_quote_file(cell: str) -> tuple[str, str]:
    """``quote · file`` -> (quote, file), split at the last `` · ``; no separator -> (quote, "")."""
    head, sep, tail = cell.rpartition(" · ")
    return (unquote(head), tail.strip()) if sep else (unquote(cell), "")


def found_in(prod: Product, quote: str, path: Path) -> bool:
    return norm_ws(quote) in norm_ws(read_text(path))


def _core(text: str) -> str:
    return norm_ws(unquote(text)).rstrip(".。!?！？").strip()


def _matches(sentence: str, cell: str) -> bool:
    """A sentence and a table cell account for each other when one contains the other (whitespace
    collapsed, surrounding quotes and final stop ignored)."""
    if is_none(cell):
        return False
    s, c = _core(sentence), norm_ws(cell)
    cc = _core(cell)
    return bool(s) and (s in c or (len(cc) >= MIN_SENTENCE and cc in norm_ws(sentence)))


# --------------------------------------------------------------------------- check: the six sections
def check_quotes(prod: Product, rows: list[Row] | None) -> list[dict[str, str]]:
    out = []
    if prod.pack is None:
        out.append({"row": "pack", "what": "no pack.md in the product folder", "quote": ""})
    else:
        for cells in table_body(pack_section(prod.pack, 3)):
            limit = cells[0] if cells else ""
            source = cells[1] if len(cells) > 1 else ""
            if is_none(source):
                out.append({"row": "pack §3", "what": "limit with no source line (no one called for it)",
                            "quote": limit})
                continue
            quote, name = split_quote_file(source)
            path = resolve_file(prod, name) if name else None
            if not name:
                out.append({"row": "pack §3", "what": "source line names no file", "quote": limit})
            elif path is None:
                out.append({"row": "pack §3", "what": f"source file not found: {name}", "quote": limit})
            elif not found_in(prod, quote, path):
                out.append({"row": "pack §3", "what": f"source quotation not found in {name}", "quote": quote})
    if rows is None:
        return out
    draft = prod.first if prod.first is not None else prod.parts
    draft_text = norm_ws("\n".join(draft.values()))
    where_draft = "first/" if prod.first is not None else "the current draft"
    for r in rows:
        sentence = unquote(r.sentence)
        if is_none(r.sentence):
            out.append({"row": r.num, "what": "no sentence quoted", "quote": ""})
        else:
            in_pack = "pack.md" in r.where and prod.pack is not None and norm_ws(sentence) in norm_ws(prod.pack)
            if norm_ws(sentence) not in draft_text and not in_pack:
                out.append({"row": r.num, "what": f"sentence not found in {where_draft}", "quote": sentence})
        if is_none(r.against):
            if r.disp == "correct":
                out.append({"row": r.num, "what": "correction with no pin (against is —)", "quote": sentence})
            continue
        quote, name = split_quote_file(r.against)
        path = resolve_file(prod, name) if name else None
        if not name:
            out.append({"row": r.num, "what": "against names no file", "quote": quote})
        elif path is None:
            out.append({"row": r.num, "what": f"against: file not found: {name}", "quote": quote})
        elif not found_in(prod, quote, path):
            out.append({"row": r.num, "what": f"against: quotation not found in {name}", "quote": quote})
    return out


def check_unanswered(rows: list[Row]) -> list[dict[str, str]]:
    return [{"row": r.num, "what": f"{r.disp} with no pin and no answer from the author's side",
             "quote": unquote(r.sentence)}
            for r in rows if is_none(r.against) and r.disp in ("reword", "weaken", "strike") and is_none(r.author)]


def check_untraced(prod: Product, rows: list[Row]) -> list[dict[str, str]]:
    first = [(s, f"first/{name}:{no}") for name, text in prod.first.items() for s, no in sentences(text)]
    now = [(s, f"{name}:{no}") for name, text in prod.parts.items() for s, no in sentences(text)]
    first_set, now_set = {s for s, _ in first}, {s for s, _ in now}
    removed_rows = [r for r in rows if r.disp in ("correct", "reword", "weaken", "strike")]
    out = []
    for s, where in now:
        if s not in first_set and not any(_matches(s, r.changed) for r in rows):
            out.append({"row": where, "what": "new since first/, no row's 'what changed' accounts for it", "quote": s})
    for s, where in first:
        if s not in now_set and not any(_matches(s, r.sentence) for r in removed_rows):
            out.append({"row": where, "what": "gone since first/, no correct / reword / weaken / strike row "
                                              "quotes it", "quote": s})
    return out


def _opening(sentence: str) -> str:
    compact = re.sub(r"\s+", "", sentence)
    if compact and "\u3400" <= compact[0] <= "\u9fff":
        return compact[:6]
    return " ".join(sentence.lower().split()[:4])


def check_repeats(prod: Product) -> dict[str, list[dict[str, object]]]:
    places: dict[str, list[str]] = {}
    for name, text in prod.parts.items():
        for s, no in sentences(text):
            places.setdefault(s, []).append(f"{name}:{no}")
    repeated = [{"sentence": s, "count": len(w), "where": w} for s, w in places.items() if len(w) >= 2]
    openings = Counter(_opening(s) for s, w in places.items() for _ in w)
    return {"sentences": repeated,
            "openings": [{"opening": o, "count": n} for o, n in openings.items() if n >= 3 and o]}


def check_criticisms(prod: Product) -> list[dict[str, str]]:
    if prod.pack is None:
        return [{"row": "pack", "what": "no pack.md in the product folder", "quote": ""}]
    return [{"row": "pack §4", "what": "criticism with no answer on record", "quote": cells[0] if cells else ""}
            for cells in table_body(pack_section(prod.pack, 4))
            if len(cells) < 2 or is_none(cells[1])]


def tally(rows: list[Row]) -> tuple[dict[str, int], list[dict[str, str]]]:
    t = dict.fromkeys(("n", "c", "s", "r", "w", "t", "q", "h", "k"), 0)
    key = {"correct": "c", "stand": "s", "reword": "r", "weaken": "w", "refused": "q", "inert": "k"}
    uncounted = []
    for r in rows:
        if r.is_hedge:
            if r.disp == "strike":
                t["h"] += 1
            else:
                uncounted.append({"row": r.num, "what": f"hedge row with disposition '{r.disp or 'empty'}' "
                                                        "(only strike is counted)"})
            continue
        if r.disp not in key:
            uncounted.append({"row": r.num, "what": f"finding row with disposition '{r.disp or 'empty'}' "
                                                    f"(not one of {' / '.join(key)})"})
            continue
        t[key[r.disp]] += 1
        if r.contested:
            t["t"] += 1
    t["n"] = t["c"] + t["s"] + t["r"] + t["w"] + t["q"] + t["k"]
    return t, uncounted


def tally_line(name: str, version: str, parts: int, t: dict[str, int]) -> str:
    """The tally line: n = c + s + r + w + q + k holds as written; pins contested (t) is counted apart,
    since a contested pin is also counted under its own disposition (c or s)."""
    return (f"DRAFT {name} v{version} · parts {parts} · findings {t['n']} = {t['c']} corrected + {t['s']} stand + "
            f"{t['r']} reworded + {t['w']} weakened + {t['q']} refused + {t['k']} unanswered · "
            f"pins contested {t['t']} · hedges struck {t['h']}")


def run_check(folder: Path) -> dict[str, object]:
    prod = load_product(folder)
    rows = review_rows(prod.review) if prod.review is not None else None
    title = (review_title(prod.review) if prod.review else None) or \
            (review_title(prod.pack) if prod.pack else None) or (prod.folder.name, "?")
    counts, uncounted = tally(rows or [])
    sections: dict[str, object] = {
        "quotes": check_quotes(prod, rows),
        "unanswered_applied": check_unanswered(rows) if rows is not None else NO_REVIEW,
        "untraced": (NO_REVIEW if rows is None else NO_FIRST if prod.first is None else check_untraced(prod, rows)),
        "repeats": check_repeats(prod),
        "criticisms_without_answer": check_criticisms(prod),
    }
    return {"version": VERSION, "product": str(prod.folder), "name": title[0], "draft_version": title[1],
            "review_table": rows is not None, "first_draft": prod.first is not None,
            "parts": sorted(prod.parts), "rows": len(rows or []),
            "quotes_review_note": NO_REVIEW if rows is None else "",
            "sections": sections, "tally": counts, "uncounted": uncounted if rows is not None else [],
            "line": tally_line(title[0], title[1], len(prod.parts), counts), "exit_code": EXIT_OK}


def render_check(res: dict[str, object]) -> str:
    sec = res["sections"]

    def items(found: object) -> list[str]:
        if isinstance(found, str):
            return [f"  {found}"]
        return [f"  {i['row']} · {i['what']}" + (f": “{i['quote']}”" if i["quote"] else "") for i in found] \
            or ["  none"]  # type: ignore[union-attr]

    lines = [f"== draft_tool check: {res['name']} v{res['draft_version']} · {res['product']} ==",
             "1. quotations not where they point"] + items(sec["quotes"])
    if res["quotes_review_note"]:
        lines.append(f"  review rows: {res['quotes_review_note']}")
    lines += ["2. applied with no answer from the author's side"] + items(sec["unanswered_applied"])
    lines += ["3. changes since first/ with no row"] + items(sec["untraced"])
    rep = sec["repeats"]
    lines.append("4. repeats (a list for the defender, not a verdict)")
    lines += [f"  ×{r['count']} “{r['sentence']}” at {', '.join(r['where'])}" for r in rep["sentences"]]
    lines += [f"  opening “{o['opening']}…” ×{o['count']}" for o in rep["openings"]]
    if not rep["sentences"] and not rep["openings"]:
        lines.append("  none")
    lines += ["5. criticisms in the pack without an answer"] + items(sec["criticisms_without_answer"])
    lines.append("6. tally (computed from the review table)")
    if not res["review_table"]:
        lines.append(f"  {NO_REVIEW}")
    lines += [f"  not counted: {u['row']} · {u['what']}" for u in res["uncounted"]]
    lines.append(res["line"])
    return "\n".join(lines)


# --------------------------------------------------------------------------- CLI
def _console_safe(text: str, utf8_console: bool) -> str:
    """``text`` as the console can print it: unchanged on UTF-8; otherwise the ASCII glyph fallback,
    and any character the console's code page lacks replaced rather than raising."""
    if utf8_console:
        return text
    for glyph, plain in ASCII_FALLBACK:
        text = text.replace(glyph, plain)
    encoding = getattr(sys.stdout, "encoding", None) or "ascii"
    try:
        return text.encode(encoding, "replace").decode(encoding, "replace")
    except LookupError:
        return text.encode("ascii", "replace").decode("ascii")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="draft_tool.py",
        description="G2G writing line (METHODOLOGY.md §8, g2g-draft): 'pack' copies claims from the record "
                    "verbatim into a product folder; 'check' reports on a product folder and never gates.")
    parser.add_argument("--version", action="version", version=f"draft_tool {VERSION}")
    sub = parser.add_subparsers(dest="command", required=True)
    p_pack = sub.add_parser("pack", help="copy claims from the record into <out>/_work/claims.md and <out>/concordance.md")
    p_pack.add_argument("workspace", help="the g2g/ folder or the folder containing it")
    p_pack.add_argument("--ids", default="", help="comma-separated P-, A-, D-, CJ- IDs, in pack order")
    p_pack.add_argument("--cards", default="", help="comma-separated card IDs (C-012,…): their Surviving conclusions")
    p_pack.add_argument("--out", required=True, help="the product folder (g2g/08_drafts/<name>/)")
    p_pack.add_argument("--force", action="store_true", help="replace an existing concordance.md")
    p_check = sub.add_parser("check", help="report on a product folder (report only, never a gate)")
    p_check.add_argument("product", help="the product folder (g2g/08_drafts/<name>/)")
    p_check.add_argument("--json", action="store_true", help="machine-readable output instead of lines")
    args = parser.parse_args(argv)
    utf8_console = pg_check._utf8_console()
    try:
        if args.command == "pack":
            out = Path(args.out)
            result = run_pack(Path(args.workspace), split_ids(args.ids), split_ids(args.cards), out, args.force)
            print(_console_safe(render_pack(result, out), utf8_console))
            return int(result["exit_code"])
        result = run_check(Path(args.product))
    except (UsageError, OSError, UnicodeDecodeError) as exc:
        print(_console_safe(f"error: {exc}", utf8_console), file=sys.stderr)
        return EXIT_USAGE
    if args.json:
        print(_console_safe(json.dumps(result, ensure_ascii=False, indent=2), utf8_console))
    else:
        print(_console_safe(render_check(result), utf8_console))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
