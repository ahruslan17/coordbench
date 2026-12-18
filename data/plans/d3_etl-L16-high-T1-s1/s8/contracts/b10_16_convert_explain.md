# Boundary b10_16_convert_explain: S10 (convert) -> S16 (explain)

```python
OpSpec("convert").refs == ("rates",)
PlanStep(step="c", op="convert", inputs=[main input, step["rates"]],
         columns=input_columns + [("amount_czk", "decimal")])
```

Error codes: none new (convert validation issues such as `BAD_STEP` for target != 'CZK' make explain() raise PipelineError).

Cross-cutting rules crossing this boundary:
- G1: inputs order fixed (main input, then `rates`); amount_czk is always the last column.
