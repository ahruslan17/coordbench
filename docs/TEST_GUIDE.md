# How acceptance tests are written in CoordBench

Read `domains/d1_rental/tests/` as the reference example of everything below.

## Layout per domain

```
domains/<domain>/
  spec_templates.md      task text templates (the spec; source of truth)
  domain.py              REQS, REQUIRES, edges, sample_constants, render_values, render_spec
  formulas.py            pure expected-value helpers: class Rules(C, S) — no test imports, no globals
  examples.py            examples(S, C) -> {"CORE"|Rxx: [Example(text, test)]}
  tests/conftest.py      loads task.json ($COORDBENCH_TASK, ./task.json or ../task.json); markers; fixtures
  tests/oracle.py        thin wrappers around Rules(C, SEL) used by the tests
  tests/test_*.py        hidden acceptance tests
```

## Rules for hidden tests

1. **Only the public API from the spec.** No reaching into internals, no assumptions about module layout beyond `import <pkg>`.
2. **Expected values are formulas of the task constants** (`formulas.Rules`) or literal facts stated by the spec text —
   never values obtained by running some implementation.
3. **Traceability by markers.** Every test carries `@pytest.mark.reqs(...)` with all requirement ids it needs, and/or
   `@pytest.mark.inv("Gx")`, or no marker for core tests. `@pytest.mark.absent(...)` when the test is only valid without a
   requirement (e.g. core behaviour that a requirement changes). Edge tests (two coupled requirements) are named
   `test_edge_rXX_rYY_*` and marked with both.
4. **Robust to co-selected requirements.** A test runs in many tasks with different other requirements selected.
   It must stay correct whatever else is selected: compute expectations with `Rules(C, SEL)` (which honours the
   selection), use fresh objects per test, and avoid constructs that another requirement changes the meaning of —
   or mark the test `absent(...)`. Think through every requirement that could interfere and handle it.
5. **Boundaries.** Each requirement gets tests at its boundaries (exact thresholds, half-open ends, empty inputs, limits).
6. **Errors.** Check exact error codes and, where the spec defines them, exact positions / steps / line numbers.
7. **Coverage per task.** Core: ~30 tests. Each requirement: 4–8 tests. Each edge in the domain graph: at least one test.
   Each invariant G1–G5: 3–6 tests.
8. **Speed.** The whole suite for a task with all requirements runs in under 30 s.
9. **No implementation in the repository.** You may write a throwaway implementation in /tmp to debug your tests; do not
   commit it and do not tune tests to it — when it disagrees with a test, decide from the spec text and report the case.

## Done criteria for a test task

- `python -m pytest --collect-only` works for 20 random task configurations (`domain.DOMAIN.pick` for L in 4..32, all
  kappa levels, random constants), and the per-test markers deselect correctly.
- A report listing: tests per requirement / edge / invariant, every place where the spec text was ambiguous and how the
  test interprets it (these go back to the spec owner).
