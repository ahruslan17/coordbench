# Boundary b09_16_join_explain: S09 (join) -> S16 (explain)

```python
OpSpec("join").refs == ("right",)
PlanStep(step="j", op="join", inputs=[step["input"] or previous step, step["right"]],
         columns=infer_join(...))   # left columns, then right columns minus right join columns, clashes + suffix
```

The columns reported by explain must equal the stream columns that run() produces for the join (same names, order and types).

Error codes: none new (join validation issues propagate through PipelineError).

Cross-cutting rules crossing this boundary:
- G1: inputs list order is fixed: main input first, then `right`.
