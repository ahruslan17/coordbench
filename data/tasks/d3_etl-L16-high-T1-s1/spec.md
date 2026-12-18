# Freightflow: a data pipeline engine for shipment records of a logistics company

Build a Python package `freightflow`: an engine that runs declarative data pipelines over in-memory files. It is used to process shipment records of a logistics company.
There is no network and no real file system: inputs are given as a dict `path → content`, outputs are returned the same way.

## General conventions

- Python 3.11+, standard library only (no pandas). `import freightflow` must work from the repository root.
- The package exports `Pipeline`, `PipelineError`, and the result types below. Result objects may be dataclasses or any objects with the listed attributes.
- Time comes only from the injected clock: `clock.now()` returns a timezone-aware UTC `datetime`.

## Public API

```python
class Pipeline:
    def __init__(self, definition: dict, clock, state=None): ...
    def validate(self) -> list[Issue]          # never raises for a bad definition
    def run(self, inputs: dict[str, str | bytes]) -> RunResult
    def explain(self) -> list[PlanStep]
```

- `Issue`: `code` (str), `step` (step id or `None`), `message` (str).
- `RunResult`: `outputs` (dict path → str, the written files), `rejects` (list of `Reject`), `report` (list of `StepReport`, one per executed step in execution order).
- `Reject`: `step` (id of the step that rejected the row), `source` (input path the row came from), `line` (1-based line number of the row in that input; the header is line 1), `code` (str), `detail` (str).
- `StepReport`: `step`, `rows_in`, `rows_out`, `rows_used`, `filtered` (rows removed by a filter-like step), `rejected` (rows sent to `rejects`). `rows_used` is the number of input rows that contributed to the output: for steps that emit one row per input row it equals `rows_out`; for steps that combine or expand rows (grouping, joins, pivot, unpivot, explode, slowly changing dimension) it counts the input rows that were not filtered or rejected.
- `run` on a definition that has validation errors raises `PipelineError` with attribute `issues` (the list `validate()` returns). Otherwise, a missing input path raises `PipelineError` with one issue `MISSING_INPUT` whose `step` is the reader's id. A definition with an empty `steps` list is valid and produces an empty result. Nothing else ever raises: bad data is rejected row by row.

## Definition format

```python
{"steps": [ {"id": "read_sales", "op": "read_csv", "path": "sales.csv", "schema": {...}}, ... ]}
```

- `steps` is a list; every step has a unique `id` (`DUPLICATE_ID` issue otherwise) and an `op`. Unknown `op` or a missing/unknown parameter → issue `BAD_STEP`.
- Every step except readers consumes one input stream: the output of the step named in its `input` key, which must refer to a step listed **earlier** (default: the step listed just before). A reference to a non-existent step → issue `UNKNOWN_STEP`.
- Steps run in list order. Each step produces a stream of rows; a row is a dict column → value.

**Schema.** Readers declare a schema: an ordered dict column → type, types `int`, `str`, `decimal`, `timestamp`, and `date` (see "Type formats"). Columns missing in the header → issue-free reject of every row with code `MISSING_COLUMN` (see "Schema evolution").

## Values

- `int`: optional `-`, digits. `decimal`: optional `-`, digits, `.`, digits; the value keeps the written scale. `str`: the text as is. `timestamp`: ISO 8601 `YYYY-MM-DDTHH:MM:SS` followed by `Z` or `±HH:MM`; it is converted to UTC. A timestamp without offset is rejected with `BAD_VALUE`..
- An empty field (`` between delimiters) is **null** for every type.
- A field that cannot be parsed as its column type is rejected: the row goes to `rejects` with code `BAD_VALUE` and a `detail` text that contains the column name (otherwise free text; the same holds for every reject); it does not continue. `int` accepts nothing else (no `+`, no spaces, no `1.0`).

## Core steps

- `read_csv` — params `path`, `schema`. The first line is the header (column names). Fields are separated by `,`; the CSV format is RFC 4180 (double quotes for fields containing the separator, quotes or newlines; `""` inside quotes is one quote). Lines end with `\n` or `\r\n`. Extra header columns not in the schema are ignored (see "Schema evolution"). A row with a wrong number of fields is rejected with `BAD_ROW`. Output columns: the schema's columns in schema order.
- `select` — params `columns` (list of names) and optional `rename` (dict old → new). Output: the listed columns in the listed order, renamed. Unknown column → issue `UNKNOWN_COLUMN`.
- `filter` — param `where`: a condition (see below). Rows for which the condition is not true are dropped and counted as `filtered`.
- `write_csv` — params `path`, optional `columns` (default: all, in stream order). Writes a header line (also when the stream is empty) and one line per row; every line, including the last, ends with `\n`; `,` separator, `\n` line endings, minimal RFC 4180 quoting, null as an empty field, `decimal` with its scale, `timestamp` as `YYYY-MM-DDTHH:MM:SSZ` in UTC. The output is also passed on unchanged.

**Conditions** are JSON trees: `{"col": name, "op": one of == != < <= > >=, "value": literal}`, `{"and": [c, ...]}`, `{"or": [c, ...]}`, `{"not": c}`. Literal types must match the column type (strings for `str`/`decimal`/`timestamp` literals, written as in input files); mismatch → issue `BAD_TYPE`. Any comparison involving null is false (also `!=`); `not` of a comparison with null is true.

## Report and order

- `rows_in` counts rows entering the step (for a reader: data lines of the file, including lines that the reader rejects), `rows_out` the rows it emits.
- Rows keep their input order through every step unless a requirement says otherwise.

**Examples.**
- `read_csv` of `id,name\n1,a\n2,b\n3,c\n` with schema `{id: int, name: str}`, then `filter` `id > 1` and `write_csv`: `id,name\n2,b\n3,c\n`
- `select` of `id`, `name` renamed to `title` over `id,name\n1,"a,b"\n2,"q""q"\n` keeps the RFC 4180 quoting when `write_csv` writes `id,title\n1,"a,b"\n2,"q""q"\n`
- `read_csv` of `id\n1\nx\n3\n` rejects the line `x` with `BAD_VALUE` on line 3 and still writes `id\n1\n3\n`


## Global rules

These rules apply to every part of the system, including all requirements below.

1. **Deterministic order.** The output of a run is a pure function of the definition, inputs and clock. Sorting is stable; grouping emits groups in ascending key order (nulls last); joins emit rows in left-input order, and for one left row its matches in right-input order; nothing depends on hashing or dict iteration of keys that were not inserted in input order.
2. **No crash, no silent loss.** A bad row never stops the run and never disappears: every row that is not emitted by a step is either counted as `filtered` (by a step whose purpose is to drop rows) or appears in `rejects` with a code from the closed list (`BAD_VALUE`, `BAD_ROW`, `MISSING_COLUMN`, `EXTRA_COLUMN`, `NOT_ALLOWED`, `DUPLICATE_KEY`, `NULL_KEY`, `NO_RATE`), the source path and the original line number. Every exception inside a step is turned into a reject of that row.
3. **Reconciliation.** For every step: `rows_in = rows_used + filtered + rejected` (for a join, right-side rows are not part of `rows_in`) (so `rows_in = rows_out + filtered + rejected` for every step that emits one row per input row). For the whole run, every input data line is accounted for: it either reaches an output, or is filtered or rejected somewhere, and `report` makes this check possible.

## Requirements

### Requirement 1: CSV dialects
`read_csv` takes optional `delimiter` (one of `,`, `;`, `\t`, `|`; default `,`) and `encoding` (`"utf-8"` or `"utf-8-sig"`; default `"utf-8"`). With `"utf-8-sig"` a leading BOM (U+FEFF, also in a `str` input) is skipped; with `"utf-8"` a BOM is part of the first header name. Inputs given as `bytes` are decoded with the encoding; invalid bytes make the line a `BAD_ROW` reject.

**Examples.**
- `read_csv` with `delimiter=";"` reads `id;name\n1;a\n2;b\n`; `write_csv` writes commas: `id,name\n1,a\n2,b\n`
- `read_csv` with `encoding="utf-8-sig"` skips the leading BOM of `\ufeffid,name\n1,a\n` and reads column `id`
- `read_csv` turns an invalid UTF-8 byte sequence on line 3 into a `BAD_ROW` reject


### Requirement 2: Fixed-width input
`read_fixed` (params `path`, `fields`: list of `{"name", "start", "width", "type"}` with 0-based `start`). Each line is cut into fields, which are stripped of spaces (only the space character); an empty field is null. A line shorter than `max(start + width)` over all fields is `BAD_ROW`.

**Examples.**
- `read_fixed` cuts `  1ab \n  2cd \n` into `id` (0..3) and `code` (3..6), strips spaces and writes `id,code\n1,ab\n2,cd\n`
- `read_fixed` rejects a line shorter than the six characters the fields need with `BAD_ROW`


### Requirement 3: Type formats
Schema entries may be dicts: `{"type": "decimal", "decimal_sep": ","}`, `{"type": "date", "format": "MM/DD/YYYY"}` for a new type `date` (written as `YYYY-MM-DD`), and `{"type": "timestamp", "format": "YYYY/MM/DD HH:MM:SS"}` (a timestamp read with a format has no offset and is interpreted as UTC). Format codes: `DD`, `MM`, `YYYY`, `HH` (24 h), `MM` after `HH:` means minutes, `SS`.

**Examples.**
- `read_csv` with `{"type": "decimal", "decimal_sep": ","}` reads `1,50` as the decimal `1.50` and `write_csv` writes `d\n1.50\n`
- a `date` read with the format `MM/DD/YYYY` from `03/07/2024` is written in ISO form `d\n2024-03-07\n`


### Requirement 4: Schema evolution
Readers accept `defaults` (column → literal) and `on_extra` (`"ignore"` or `"error"`, default `"ignore"`). Defaults are written as in input files and parsed with the column type (`"7"` for an `int`). A schema column missing from a file's header (for `read_jsonl`: a column absent from an object) is filled with its default (or null without default) instead of rejecting every row. With `on_extra = "error"` a header containing columns not in the schema rejects every row of that file with `EXTRA_COLUMN` (for `read_jsonl`: every object that has a flattened key not in the schema). `read_fixed` ignores both options.

**Examples.**
- `read_csv` fills the schema column `name`, missing from the header, with the default `x` and writes `id,name\n1,x\n2,x\n`
- `on_extra="ignore"` ignores the header column `extra` that is not in the schema and writes `id\n1\n`
- `on_extra="error"` rejects every row of a file whose header has the extra column `extra` with `EXTRA_COLUMN`


### Requirement 5: Allowed values
Schema entries may be `{"type": "str", "allowed": [...]}`; any other non-null value is rejected with `NOT_ALLOWED`. Comparison is exact (case-sensitive) unless `"ignore_case": true`, in which case the value is replaced by the first matching spelling in the `allowed` list.

**Examples.**
- `allowed` values are compared exactly: `c` on line 3 is rejected with `NOT_ALLOWED` and `s\na\n` is written
- with `ignore_case` the value `GOLD` is replaced by the first matching spelling `Gold`


### Requirement 6: Primary keys
Readers accept `key` (list of columns). Duplicate keys within one reader's output are handled by `default policy `first``: `first` keeps the first row, `last` keeps the last, `reject` rejects every row after the first with `DUPLICATE_KEY`. The policy can be overridden by `on_duplicate`. Rows with a null key column are rejected with `NULL_KEY`. Dropped duplicates under `first`/`last` count as `filtered`; a kept row stays at its own position (under `last`, at the position of the last occurrence). Duplicates are detected over the reader's whole output (all files of a glob). `NULL_KEY` is checked first; rejected null-key rows take no part in duplicate detection.

**Examples.**
- `read_csv` with `key=["id"]` applies the default policy `first` to `id,name\n1,a\n1,b\n2,c\n,d\n`: it keeps 2 of 4 rows, filters 1 duplicate and rejects 1 row (null key) and writes `id,name\n1,a\n2,c\n`
- `on_duplicate="reject"` rejects every row after the first with the same key with `DUPLICATE_KEY`


### Requirement 7: Computed columns
`compute` step: param `columns` (dict new name → expression). Expressions are JSON trees: `{"col": c}`, `{"lit": v, "type": t}`, `{"op": "+"|"-"|"*"|"/", "args": [a, b]}`, `{"op": "concat", "args": [...]}`, `{"op": "if", "args": [cond, a, b]}` (cond is a condition tree). `/` on `int`s is exact division producing a `decimal` with scale 4 (half-even); division by zero gives null and is not an error. `+ - *` on two `int`s give an `int`; with a `decimal` operand the result is a `decimal` (an `int` counts as scale 0) with scale `max(s1, s2)` for `+ -` and `s1 + s2` for `*`; `/` with a `decimal` operand also gives scale 4. Arithmetic with a null operand gives null. `concat` turns its arguments into text as `write_csv` writes them (null → empty) and gives a `str`. Both branches of `if` must have the same type. Types are checked at validation (`BAD_TYPE`). New columns are appended in the given order; a name equal to an existing column replaces it in place.

**Examples.**
- `compute` of `a / b` over `7` and `2` gives the decimal `3.5000` with scale 4 and writes `a,b,q\n7,2,3.5000\n`
- `d + 0.5` keeps the largest scale (`2.00`) and `d * 0.5` sums the scales (`0.750`) for `d = 1.50`


### Requirement 8: Grouping
`group` step: params `by` (list of columns) and `aggs` (dict output column → `{"fn": sum|avg|min|max|count|count_distinct, "col": c}`; `count` without `col` counts rows). Output: one row per group, columns `by` then `aggs`, groups in ascending key order. `sum` of `int`s is an `int`; `sum` of `decimal`s is a `decimal` with the largest scale among the summed values; `min`/`max` return a value of the column (as written); `count`/`count_distinct` are `int`s (`count_distinct` of no values is 0). `avg` is a `decimal` with scale 4 (half-even). Null values are ignored by every aggregate except `count` without `col`; an aggregate over only nulls is null (`count`: 0).

**Examples.**
- `group` by `g` with `count`, `sum` and `avg` over `v` emits groups in ascending key order and writes `g,n,s,a\na,2,4,2.0000\nb,1,2,2.0000\n`
- groups with a null key come last; aggregates ignore nulls, so the group `a` sums to 2 and the null group is written last: `g,s,c\na,2,1\n,1,1\n`


### Requirement 9: Joins
`join` step: params `right` (a step id), `on` (list of column pairs `[left, right]`), `how` (`inner` or `left`), optional `suffix` (default `_r`) appended to right columns whose names clash with left ones. Output: left columns, then right columns except the join columns. With `left`, unmatched left rows get nulls for right columns. Right-side rows are not counted in the step's `rows_in`. With `inner`, left rows without a match count as `filtered`; null join keys never match.

**Examples.**
- an `inner` join on `id = rid` keeps left order and writes `id,name,dept\n1,a,x\n3,c,z\n`; the unmatched left row counts as filtered
- a `left` join suffixes the clashing `name` to `name_r` and fills unmatched right columns with null: `id,name,name_r\n1,a,R\n2,b,\n3,c,\n`


### Requirement 10: Currency conversion
`convert` step: params `amount` (decimal column), `currency` (column), `at` (timestamp column), `rates` (a step id whose rows have `currency`, `valid_from` (timestamp), `rate` (decimal)), `target` (`"CZK"`). The rate used is the one with the greatest `valid_from <= at` for that currency (an "as-of" match); the target currency itself has rate 1. If several rates of a currency have the same `valid_from`, the last one in the rates step's order wins. The result column `amount_czk` (appended) = amount × rate rounded to 2 decimals half-even; a null amount gives null. No applicable rate (also a null currency, a null `at`, or a matching rate row whose `rate` is null) → reject `NO_RATE`; this is checked before the amount, so a null amount with an applicable rate gives null.

**Examples.**
- `convert` picks the as-of rate (the greatest `valid_from` not after `at`), multiplies, rounds half-even to 2 decimals and appends `amount_czk`: `amount,currency,at,amount_czk\n10.00,X,2024-03-01T00:00:00Z,20.00\n5.00,Y,2024-07-01T00:00:00Z,2.50\n,X,2024-07-01T00:00:00Z,\n`
- `convert` rejects a row with no applicable rate with `NO_RATE`


### Requirement 11: String normalization
`normalize` step: param `columns` (dict column → list of operations among `trim`, `lower`, `upper`, `nfc`, `collapse_spaces`), applied in list order to non-null `str` values. `trim` removes leading/trailing spaces, tabs, `\r` and `\n`; `collapse_spaces` replaces every run of those characters by one space; `nfc` is Unicode normalization form C; `lower`/`upper` are Python's Unicode case mappings.

**Examples.**
- `normalize` applies `trim`, `lower` and `collapse_spaces` in list order: `s\na b\nx\n`
- `nfc` composes the decomposed `a` plus combining acute accent and `upper` uppercases it: `s\nÁ\n`


### Requirement 12: JSON Lines output
`write_jsonl` (params `path`, optional `columns`, `nest`: true to turn `a.b` columns back into nested objects). `int` → JSON integer, `decimal` → JSON string with its scale, timestamps as in CSV, null → JSON `null`, keys in column order, compact separators `,` and `:`.

**Examples.**
- `write_jsonl` writes a decimal as a JSON string with its scale, a timestamp as in CSV, null as `null` and compact separators: `{"i":1,"d":"1.50","t":"2024-05-17T13:47:29Z","s":"x"}\n{"i":null,"d":null,"t":null,"s":null}\n`
- `nest=true` turns the `a.b` column back into a nested object
- an empty stream writes an empty JSON Lines file


### Requirement 13: Top-N summary
`top` step: params `by` (numeric column), `n` (default 5), `desc` (default true), optional `group` (column: top `n` per group). Ties at the boundary are resolved by input order; rows with a null `by` value and rows outside the top `n` count as `filtered` (`rows_used = rows_out`). Output rows are ordered by rank (within each group; groups in ascending order). `top` emits the selected input rows unchanged (no rank column).

**Examples.**
- `top` with `n=2` resolves ties at the boundary by input order, filters a null `by` value and emits the selected rows unchanged: `g,v\na,1\na,1\n`
- `top` with `group` takes the two largest rows per group, groups in ascending order: `g,v\na,3\na,2\nb,5\nb,4\n`


### Requirement 14: Incremental runs
The constructor takes `state` (a dict-like store the engine reads and updates). A reader with `incremental: {"column": ts_col}` emits only rows with `ts_col > watermark` (the stored maximum of earlier runs for that step) and after the run stores the new maximum. Rows at or below the watermark count as `filtered`. A row whose watermark column is null is not emitted and counts as `filtered`. When `run` raises (any `PipelineError`, including `TOO_MANY_REJECTS`), `state` is left unchanged.

**Examples.**
- a reader with `incremental` emits every row on the first run; the second run over the same file filters all 3 rows and writes an empty file
- a row whose watermark column is null is not emitted, counts as filtered, and the new maximum is stored in `state`


### Requirement 15: Idempotent outputs
Running the same pipeline twice on the same inputs and state-before-run gives identical outputs. With `mode: "merge"` and `key` on a writer, the writer merges rows into the existing output given in `inputs` under the same path: rows with an existing key replace the old row in place, new rows are appended in input order; running a merge twice with the same input leaves the output unchanged. If the output path is not in `inputs`, a merge writer writes from scratch. A writer's `rows_out` is the number of rows of its input stream, not the size of the resulting file.

**Examples.**
- a `mode="merge"` writer with `key=["id"]` replaces the existing row `2` in place and appends the new row: `id,name\n1,a\n2,B\n3,c\n4,d\n`
- running the same merge twice with the same input leaves the output unchanged, and the writer's `rows_out` counts its input rows, not the file rows


### Requirement 16: Explain
`explain()` returns the execution plan without reading inputs: list of `PlanStep(step, op, inputs, columns)` in execution order, where `columns` is the ordered list of `(name, type)` the step outputs. Issues make `explain()` raise `PipelineError` like `run`. `inputs` lists the main `input` first, then the other step references of the step (`right`, `rates`, `current`, `table`) in that order. For `pivot` (whose columns depend on the data) `columns` lists only the `index` column.

**Examples.**
- `explain()` returns `r`, `f`, `w` in execution order with `inputs` equal to the step references, and the reader's `columns` are `[("id", "int")]`
- for a `join` the `inputs` list has the main `input` first and then `right`
- `explain()` raises `PipelineError` with the validation issues like `run`
