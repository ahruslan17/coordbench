# Boundary b01_16_explain: S01 (engine, validation, infer) -> S16 (explain)

```python
Pipeline.explain() -> list[PlanStep]
PlanStep(step: str, op: str, inputs: list[str], columns: list[tuple[str, str]])
# S01 validation stores per step: resolved main input id, OpSpec.refs values, inferred columns
# issues -> raise PipelineError(issues) (same list validate() returns)
# inputs order: [main input] + [step[ref] for ref in ("right", "rates", "current", "table") if ref in OpSpec.refs]
```

explain() reads no inputs, does not call clock.now(), and does not modify state.

Error codes: whatever validate() reports (`DUPLICATE_ID`, `BAD_STEP`, `UNKNOWN_STEP`, `UNKNOWN_COLUMN`, `BAD_TYPE`) via PipelineError.issues.

Cross-cutting rules crossing this boundary:
- G1: plan order = execution order = list order; columns in output order.
