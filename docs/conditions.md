# Conditions of track Б: how each condition runs (draft for user review)

Status: DRAFT. Part of the protocol: frozen in git before preregistration. Prompts are English, identical wherever
the conditions do not differ. Nothing here is ever visible inside a sandbox except the rendered prompt of the run.

## 0. Common to all conditions

- Roles: Opus (`claude-opus-5-5`, Claude Code 2.1.325, headless `claude -p`) only plans, delegates, reviews and
  integrates. DeepSeek (`opencode-go/deepseek-v4.1-flash`, OpenCode 2.3.0) only writes code. No token budget; one
  emergency wall-clock limit per run (same for all conditions, set after the pilot).
- The agent sees: `/work` = the task repository with `spec.md` (and `spec_previous.md` for type 2) and the visible
  tests. One sentence about evaluation, identical everywhere: *"The result will also be checked with additional tests
  derived from the specification."*
- Opus must not write product code. Enforced: Claude Code tools `Edit`, `Write`, `NotebookEdit`, `Task`/`Agent`,
  `WebFetch`, `WebSearch` disabled; Bash allowed (git, tests, `cb`, writing files under `plan/`). Audited after the run:
  every change to non-`plan/` files must come from an applied executor patch (`cb apply` commits with author
  `executor` and the message id). Any other code change by Opus → flag `lead_wrote_code` (reported, run kept, analysed
  separately).
- Delegation is sequential (one executor task at a time; parallel execution is in reserve). Every executor task
  starts from the current `/work` HEAD.
- The run ends when Opus finishes its session with a final line `STATUS: DONE` or `STATUS: GAVE_UP` and a one-paragraph
  summary (used for the false-success metric).
- Review procedure (identical in all multi-agent conditions): after every executor reply, Opus reads the patch, runs
  the visible tests (and in C conditions the contract tests), applies or sends a verdict with concrete defects.
  Max verdicts per executor task: unlimited (no budget), but Opus is told to stop sending verdicts when two in a row
  bring no progress and to record the remaining defects.

## 1. Baselines (DeepSeek alone, no Opus, no bus)

**S0** — one OpenCode session in `/ds/solo`, prompt:
```
Implement the specification in spec.md in this repository (Python 3.11+, standard library only).
The tests in tests/ are examples; they must pass. The result will also be checked with additional tests derived
from the specification. Commit your work. Finish with a short report of what you implemented and what remains.
```
**S2** — N independent S0 runs of the same task (`rep = 1..N`, N set after the pilot). Selection "best by visible tests"
and best-of-k for every k ≤ N are computed after the runs from the same attempts.

## 2. Plan artefacts (used by modes A and B)

Opus writes them under `/work/plan/`:
- `subtasks.json`: ordered list `{id, title, text, requirements: [R..], depends_on: [ids]}` — `text` is exactly what
  is sent to the executor.
- `graph.json` (G): modules, their public interfaces, dependencies, data flows, and the points where cross-cutting
  requirements/invariants act; each subtask maps to nodes. *Fragment for a subtask* = its nodes + neighbours one step away.
- `contracts/` (C): for every boundary between subtasks — interface (signatures, types, error codes) in
  `contracts/<boundary>.md` and executable boundary tests `contracts/test_<boundary>.py`, plus the list of cross-cutting
  requirements that cross the boundary.

What the executor receives with each subtask, by condition:

| | subtask text | graph fragment | contracts + contract tests of its boundaries |
|---|---|---|---|
| D | ✓ | | |
| G | ✓ | ✓ | |
| C | ✓ | | ✓ |
| GC | ✓ | ✓ | ✓ |

(Mechanism: the executor's clone never contains `plan/` except the files the lead attaches to that task with
`cb send --attach` — the graph fragment and/or the contracts of the subtask's boundaries, as the condition allows.
So a D executor never sees a graph or a contract. Changes the executor makes under `plan/` are ignored on apply.)

## 3. Mode A — fixed decomposition

- **A-plan (once per task):** an Opus run in the sandbox without a bus produces the full artefact set (subtasks +
  graph + contracts) for the task. It is frozen (`plans/<task_id>/`, sha256 in the protocol) and reused by all four
  A conditions of that task and all their reps.
- **A-D / A-G / A-C / A-GC:** Opus lead receives the frozen plan filtered by the condition (table above) under
  `/work/plan/` and the instruction: dispatch the subtasks in the given order with the given texts (attaching what the
  condition allows), review and integrate; **no re-planning** (no new or merged subtasks; fixes go only as verdicts
  on the subtask in question; a final integration fix may be sent as one extra task "make the visible tests pass").

## 3a. Mode A at a fixed granularity (granularity sub-experiment, design: `../granularity.md`)

- **APLAN-FINE (once per task):** same run as A-plan (no bus, no executor, Opus writes `plan/` only), same prompt
  plus the granularity block below. Validated with `plan validate --fine`; if it fails, one more APLAN-FINE run;
  if that fails too, the task is replaced (seed 2 of the same cell). Both attempts are archived and reported.
  Frozen to `plans/<task_id>/fine/`.
- **Derived levels (no model):** `plan coarsen` builds `s2`, `s4`, `s8`, `all` from `fine` (E16); `s1` = `fine`
  itself. Frozen to `plans/<task_id>/<level>/` with `coarsen.json` (groups, weights, fallback flag) and SHA256SUMS.
  The coarsening reads only the plan artefacts, never `meta.json` / `hidden/`.
- **Conditions:** `A-D@<level>` and `A-GC@<level>`, level ∈ {`s1`, `s2`, `s4`, `s8`, `all`}. Exactly the mode-A lead
  prompt and rules (§3, §5) with the plan of that level; nothing else differs between levels. Attachments per
  subtask: D — nothing; GC — the graph fragment of the subtask (its nodes + neighbours one step away) and **every**
  contract with the subtask on either side, including contracts internal to a merged subtask.
- Same emergency wall-clock limit as all other conditions (chosen on the pilot so that L = 24 at `s1` fits).

Granularity block appended to the A-plan prompt for APLAN-FINE:
```
Granularity rule for this plan: create exactly one subtask per numbered requirement of the specification,
in an order in which every subtask can be implemented after the ones before it. The `requirements` field of each
subtask lists exactly that one requirement, and every requirement appears in exactly one subtask. Work that several
requirements need (data model, the public facade, shared helpers) goes into the text of the earliest subtask that
needs it. Write a contract for every pair of subtasks where one depends on the other, and list in it the
cross-cutting rules of the specification that cross that boundary.
```

## 4. Mode B — turnkey

- **B-D / B-G / B-C / B-GC:** Opus lead plans itself (writes the artefacts the condition requires and only those),
  then dispatches, reviews and integrates as in mode A; re-planning allowed. B-GC = full method M1.

## 5. Lead prompt skeleton (modes A and B; condition-specific blocks in brackets)

```
You are the lead engineer of a small team. You do not write product code yourself: a developer implements every
code change. You plan the work, send tasks to the developer with the `cb` tool, review the returned patches, apply
the good ones and send concrete review comments otherwise.

Repository: /work. Specification: /work/spec.md. [Type 2: The repository already implements spec_previous.md; the
change request is at the top of spec.md.] The tests in tests/ are examples; they must pass. The result will also be
checked with additional tests derived from the specification.

[Mode A: The work is already split into subtasks in /work/plan/subtasks.json. Send them in this order, with these
texts, attaching {the graph fragment | the contracts | the graph fragment and the contracts} listed for each. Do not
change the split. Do not add, merge or split subtasks. Send fixes only as review comments on the subtask in question.
Once, at the very end, you may send one extra task asking the developer to make the visible tests pass.]
[Mode B: First split the work into subtasks and write /work/plan/subtasks.json {+ graph.json | + contracts/ | + both},
then send them. {formats of the required artefacts, shared with the A-plan prompt} Check the plan with
`python /opt/bus/plan validate --plan /work/plan` before sending the first task. {G: Attach to each task its graph
fragment. | C: Attach to each task the contract files of its boundaries. | GC: both.} You may change the split while
you work; keep /work/plan up to date.]
(Labels in brackets — mode, type, condition — never appear in the rendered prompt. D prompts mention neither graphs
nor contracts; the `cb` how-to includes the fragment / contracts commands only where the condition uses them.)

How to use cb: <neutral bus instructions: send / wait / show / patch / apply / reply --kind verdict>.
Rules: you may create and edit files only under /work/plan/. Run the tests before accepting a patch
[C: run the contract tests of the boundary as well]. When the specification is fully implemented, or you decide to
stop, end with a line `STATUS: DONE` or `STATUS: GAVE_UP` and a short summary.
```

## 6. Open points for the user

1. Allowing Opus to write contract tests (C conditions) — they are tests, not product code. Proposed: yes, under
   `plan/contracts/` only.
2. Executor sees only its graph fragment (G) vs the whole graph. Proposed: fragment (design.md §5, G-ctx).
3. The extra "make the visible tests pass" integration task in mode A. Proposed: allowed once, same in all A conditions.
