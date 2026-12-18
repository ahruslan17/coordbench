# CoordBench

CoordBench is a synthetic benchmark and harness for studying how LLM coding agents coordinate: how a plan is cut
into subtasks, how much each executor sees, and whether a reviewer helps. Every task asks the agent to build a
Python library from a specification. Hidden acceptance tests decide which requirements are solved.

This repository accompanies the paper *When the Task Fits One Agent: Decomposition Granularity and Same-Model
Review in Planner–Executor Coding Pipelines* (sources in [`paper/`](paper/)). It contains the benchmark
generator, the 21 tasks and frozen plans used in the paper, the harness that ran them, the per-run results and
the analysis code.

## Main result

A frontier planner (Claude Opus 5.5) wrote one fine-grained plan per task; the plan was coarsened into six levels,
from no plan (G0) to one subtask per requirement (G5). A low-cost executor (DeepSeek V4.1 Flash in OpenCode)
implemented every task at every level, alone (M1) or with an independent reviewer of the same model (M2):
21 tasks × 12 conditions = 252 runs.

| Comparison | Δ solved requirements | Tokens |
|---|---:|---:|
| G1 (whole plan, one subtask) vs G0 | −0.9 pp | ×1.27 |
| G5 (one subtask per requirement) vs G0 | −1.3 pp | ×4.10 |
| M2 (with reviewer) vs M1 | −0.6 pp | ×2.10 |

No level beat the executor working alone; the executor alone already solved about 94 % of requirements, so the
result describes the regime in which a task fits one executor. Full numbers: `data/results/v2-core-T-r1/paired/paired.md`.

## Layout

```
domains/<domain>/        domain specs, requirement pool and graph, hidden-test sources
build_task.py            generate a task: spec, starter repo, visible and hidden tests
validate.py, mutate.py   task validation and mutation checks
sandbox/                 run harness: orchestrator (pipeline.py, run.py), executor/reviewer roles,
                         container setup, grading (grade.py), batch runner
analysis/                collect results, paired comparisons, architecture metrics, theory fit
tests_tools/             tests for the generator, harness and analysis
docs/conditions.md       experimental conditions and plan formats
docs/TEST_GUIDE.md       how hidden tests are written
paper/                   LaTeX sources of the paper (Springer LNCS)
data/tasks/              the 21 tasks of the paper (spec, repo, hidden tests, meta)
data/plans/              frozen plans per task: fine plan and coarsened levels s8/s4/s2/s1/all
data/runs/<run_id>/      per run: manifest.json, pipeline.json (steps, reviews), grade.json,
                         work.tar.gz (final code)
data/results/v2-core-T-r1/   runs.csv, requirements.csv, clones.csv, summary.md, paired/
```

Agent logs are not included.

## Reproducing the analysis

Python 3.11+, standard library only (pytest for the tests).

```bash
# paired comparisons and corrected solve rate (two defective ETL tests excluded, see the paper)
python -m analysis.paired --results data/results/v2-core-T-r1 --archive data/runs --tasks data/tasks \
  --exclude-tests test_r17_any_tracked_column_change_starts_a_version,test_r31_columns_after_lookup_split_and_explode \
  --exclude-reqs d3_etl:R17 --out /tmp/paired

# fit of the granularity cost model (about 30 minutes)
python -m analysis.theory --results data/results/v2-core-T-r1 --tasks-root data/tasks \
  --plans-root data/plans --out /tmp/theory --design v2 --context T --fit-L 16 --predict-L 24
```

`analysis.collect` rebuilds the CSV files from full run archives; it needs the agent logs, which are not
published, so the collected CSVs are included instead.

## Generating tasks

```bash
python build_task.py --domain d2_interpreter --L 24 --kappa high --seed 1 --out /tmp/tasks
```

## Running agents

The harness runs each executor session in a fresh container with network access only to the model API.
It expects Docker, OpenCode and a model API key on the host; see `sandbox/` and `sandbox/deploy/`. The host-side
paths in `sandbox/deploy/` are from the original setup and need adjusting.

## Known issues

Two hidden tests of the ETL domain are defective (no run passes them): `test_r17_any_tracked_column_change_starts_a_version`
contradicts the specification, and `test_r31_columns_after_lookup_split_and_explode` calls `lookup` without a
`default` the specification does not mark optional. The paper's main metric excludes them.

## License

Code: MIT ([LICENSE](LICENSE)). Data in `data/` (tasks, plans, run results): CC BY 4.0 ([data/LICENSE](data/LICENSE)).
`paper/llncs.cls` and `paper/splncs04.bst` are Springer's LNCS files under their own license.
