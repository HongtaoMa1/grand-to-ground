---
name: g2g-draft
description: Make or review a written product of a Grand-to-Ground programme on the writing line — a paper or a section of one, an outline, an abstract, a one-page brief. The orchestrator assembles one pack (the claims copied from the record with their conditions, the human's own words, the limits and disclosures called for, each quoted with the line that calls for it, each known criticism with its answer on record, the human's writing rules); one writer in a clean context writes from the pack alone; one checker pins faults against the pack; one defender reads the whole product for the author's side, answering every unpinned finding and listing every hedge; one revision; then the human reads. Everything lives in g2g/08_drafts/<name>/, and a script traces every change since the first draft. Use when the user says "write it up", "draft the paper", "write the section", "write the abstract", "rewrite the draft", "check this draft", or "g2g draft". The one-line entry "run G2G draft <name>" is g2g-go's, which preflights and routes here. Not for research plans (g2g-plan) and not a tribunal (g2g-tribunal); text leaving the building still passes g2g-plan's Step 4 gate.
---

# G2G Draft — the writing line

One way to make a written product and one way to review it (methodology §8), under one rule: the author's side (methodology §2). Two facts shape the line. Most defensive sentences in a draft are ordered before anyone reviews it — by the brief, the outline, a style sheet — so the line fixes what the writer is given. And a draft checked by many fault-finders with nobody answering for it gains disclaimers from its findings — so the line fixes who reviews, how often, and what a finding must show before it changes a word.

Requires a `g2g/` workspace (without one, run the same line in a folder the user names, and say so). Tiers: the writer takes the charter's `final drafting` row, the checker `checking`, the defender `Defender`.

## Step 0 — Frame (from the human, the plan, or the run-queue item; never invented)

The product, its reader, its venue or use, language, length, and the links of the plan's skeleton it covers. A product is one part — one writer, one checker — unless its pack and record do not fit one seat's context; then cut it into the fewest parts that do, never by checklist item, with the abstract, introduction and conclusion written last. A missing frame item is asked once (attended) or the product waits in the decision bar (unattended), unless the charter or a standing ruling already answers it.

Create `g2g/08_drafts/<name>/` (layout below). A folder that exists means a new version of the same product.

## Step 1 — The pack (`pack.md`, in your own hand; the writer sees nothing else)

The pack is your text and is bound like the draft (methodology §2): it informs and corrects; it orders no hedge.

1. **Claims** — copied from the record, never retyped: where scripts can run, `python "${CLAUDE_PLUGIN_ROOT}/scripts/draft_tool.py" pack` extracts verified nodes' Statements, axioms, definitions, conjectures and cards' surviving sentences verbatim, numbers them locally, marks each *theorem / conditional on … / conjecture / assumption*, and writes `concordance.md` (local number ↔ record ID), which only the checker sees. Dead sentences and unverified candidates are not claims.
2. **The human's words** — verbatim, with location, for what the product should carry.
3. **Limits and disclosures** — only those a line of the record, the human's words or the venue's written requirement states (a null result, a data gap the record names, a scope the human set, a required AI-use statement), each quoted with that source and given its place: one place, or the places the human names. The list is closed: nothing else is disclosed, disclaimed or pre-empted in the text.
4. **Criticisms and answers** — a criticism enters only with its answer on record: the human's ruling first (the attack log's answer column, a verdict's dispositions, the U-series), then a surviving defense piece (DP-n). One with no answer stays out of the pack and goes to the decision bar (Step 4).
5. **Instructions** — structure and order, the examples the human chose, what this product leaves out. These steer the writer and are never content: the pack carries no list of things the text should say it does not claim, and no per-section "what could refute this" slot.
6. **Writing rules** — the human's own, verbatim with location (charter, standing rulings scoped to outward text); then format. You add no rule about a claim's strength, about how often or where to disclose, or about caution: such a rule is a proposal for the human (methodology §2).
7. **Sources** — literature as the ledger holds it, with verbatim originals and locations.

Never in the pack: an earlier draft's body, its change log, old review tables or your rulings on drafts, kill tables, tribunal narrative. For a collaborator or a venue the pack is also stripped of internal vocabulary and of every ID series (g2g-plan Step 5).

## Step 2 — One writer (`g2g-writer`)

Fresh context: the frame, the pack, the file to write. With several parts, continue the same writer part by part where the platform allows; otherwise a fresh writer per part, given the parts already written. It returns a **could-not-write list** — where the pack was thin, which claim found no place. When the last part is in, freeze the first draft: copy the part files into `first/` and never touch them again.

## Step 3 — One review

1. **One checker** (`g2g-checker`, read-only; one per part when there are parts): the text, the pack, the concordance, the record files the concordance names. It files faults only, each **pinned** — the draft's sentence quoted beside the pack or record line it contradicts, outruns or falls short of — or, for a passage that cannot be understood, quoted alone and marked unpinned. It proposes no wording. The checker is read-only: file its rows in `review.md` as they come back, the answer and disposition columns still empty.
2. **Verify the pins before anyone answers**: `python "${CLAUDE_PLUGIN_ROOT}/scripts/draft_tool.py" check g2g/08_drafts/<name>` on the checkers' rows and on the pack's list of limits. A pin whose quotations are not found where it says goes to the defender as unpinned; a limit whose source is not found goes onto the defender's hedge list.
3. **One defender for the whole product** (`g2g-defender`, written-product mode): every part, the pack, the checkers' lists. It answers every unpinned finding — stand / reword at the same strength / concede — may contest a pin whose two quotations do not in fact conflict, and files the **hedge list**: each sentence that leaves the text claiming less, or defending itself more, than the record — in the draft, and in the pack that ordered it — with the cut or the restored sentence. It also drafts, from the record, a candidate answer to each criticism Step 1 left out — for the human, not for the text.
4. **You dispose** in `review.md`, one row per finding or hedge-list item, fixed columns (template in g2g-setup's `references/templates.md`): a pinned fault → `correct`; an unpinned finding → as the defender answered it (`stand`, `reword`, `weaken`); a hedge-list item → `strike`; a contested pin → your ruling on its two quotations alone (`correct` or `stand`), provisional, and listed for the human either way. You add no sentence of your own and never overrule the defender toward the weaker text: a disagreement joins the product's one decision-bar item, the stronger text standing meanwhile. A finding nobody answered is `inert`.
5. **One revision** by the writer: the `correct`, `reword`, `weaken` and `strike` rows, nothing else. A correction moves the sentence to what the record says and no further; it never adds a sentence beside it. The writer may refuse a correction on the record (`refused`, listed for the human).
6. **Landing**: run the same `check` again — sentences changed since `first/` that no row accounts for, and the tally line — and have the checker re-read every sentence the revision changed against its row: landed, or not. An untraced sentence is reverted or gets its row. A row not carried out goes back to the writer once, for that row alone; what still stands wrong is listed in the product's decision-bar item with its quotations. Without scripts, make the same checks by hand and say so.

Then stop. A reviewed version is not reviewed again, and no further seat is opened — a blind reader, a layout pass, a second check are each the human's call (attended: offer once; unattended: never).

## Step 4 — Hand to the human

The draft's path, the could-not-write list, and the tally line, which also goes to `04_log.md`:

`DRAFT <name> v<n> · parts p · findings n = c corrected + s stand + r reworded + w weakened + q refused + k unanswered · pins contested t · hedges struck h · next: <one clause>`

One decision-bar item per product (default: the draft as it stands): claims weakened after a conceded defense; pins the defender contested, each with its two quotations and your provisional ruling; corrections the writer refused or that did not land; your disagreements with the defender; and the criticisms left out, each with the defender's candidate answer. A draft the human has not read goes nowhere.

## Leaving the building

Before a version goes to a collaborator, a venue or the public: g2g-plan Step 4 — the plan tribunal with its qualifier-fidelity audit, at submission severity. That gate is a stage of its own, not a second round of this review. Its rows are corrections: the writer applies them in one pass, rows only, and the checker re-reads those sentences. Sending is an outward action (the charter's pre-authorized table; default none).

## Folder — `g2g/08_drafts/<name>/`, the only place a product's files live

`pack.md` · `concordance.md` · the part files (`<part>.md` or `.tex`), edited in place · `first/` (the frozen first draft) · `review.md` · sources such as `refs.bib` · `out/` (built PDFs) · `_work/` (seat scratch and build files, emptied when the version is handed over). A new version moves the old part files, `first/` and `review.md` into `_old/v<n>/`. Nothing of a product is written to a session's temp folder, beside the plan, or anywhere else.

## Unattended

One pass of Steps 1–4 per queued product; each part lands on disk before the next is dispatched; from the moment a checker is dispatched the run's resume line names the defender as a pending seat. At the budget fence finish the part in hand; a review whose defender has not sat applies its pinned corrections only — every other finding stays inert and the text stands (methodology §2). Then stop for the human's reading.

## Never

Open a seat per checklist item · run a second round unprompted · give the writer an old draft · put a criticism in the pack without its answer · list a limit without the line that calls for it · order a disclaimer, a count of caveats or a "does not say" list in a pack · apply an unpinned finding the defender did not concede · add or rewrite a sentence of the draft yourself.
