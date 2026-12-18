<!--
Spec templates for domain D3 (ETL pipeline engine). Rendering rules: see domains/d1_rental/spec_templates.md.
-->

@@ CORE
# {{engine_name}}: a data pipeline engine for {{wrapper_desc}}

Build a Python package `{{pkg}}`: an engine that runs declarative data pipelines over in-memory files. It is used to process {{wrapper_desc}}.
There is no network and no real file system: inputs are given as a dict `path → content`, outputs are returned the same way.

## General conventions

- Python 3.11+, standard library only (no pandas). `import {{pkg}}` must work from the repository root.
- The package exports `Pipeline`, `PipelineError`, and the result types below. Result objects may be dataclasses or any objects with the listed attributes.
- Time comes only from the injected clock: `clock.now()` returns a timezone-aware UTC `datetime`.

## Public API

```python
class Pipeline:
    def __init__(self, definition: dict, clock{{state_param}}): ...
    def validate(self) -> list[Issue]          # never raises for a bad definition
    def run(self, inputs: dict[str, str | bytes]) -> RunResult
{{api_extra}}```

- `Issue`: `code` (str), `step` (step id or `None`), `message` (str).
- `RunResult`: `outputs` (dict path → str, the written files), `rejects` (list of `Reject`), `report` (list of `StepReport`, one per executed step in execution order){{runresult_extra}}.
- `Reject`: `step` (id of the step that rejected the row), `source` (input path the row came from), `line` (1-based line number of the row in that input; the header is line 1), `code` (str), `detail` (str).
- `StepReport`: `step`, `rows_in`, `rows_out`, `rows_used`, `filtered` (rows removed by a filter-like step), `rejected` (rows sent to `rejects`). `rows_used` is the number of input rows that contributed to the output: for steps that emit one row per input row it equals `rows_out`; for steps that combine or expand rows (grouping, joins, pivot, unpivot, explode, slowly changing dimension) it counts the input rows that were not filtered or rejected.
- `run` on a definition that has validation errors raises `PipelineError` with attribute `issues` (the list `validate()` returns). Otherwise, a missing input path raises `PipelineError` with one issue `MISSING_INPUT` whose `step` is the reader's id. A definition with an empty `steps` list is valid and produces an empty result. Nothing else ever raises: bad data is rejected row by row.

## Definition format

```python
{"steps": [ {"id": "read_sales", "op": "read_csv", "path": "sales.csv", "schema": {...}}, ... ]}
```

- `steps` is a list; every step has a unique `id` (`DUPLICATE_ID` issue otherwise) and an `op`. Unknown `op` or a missing/unknown parameter → issue `BAD_STEP`.
- Every step except readers consumes one input stream: the output of the step named in its `input` key, which must refer to a step listed **earlier** (default: the step listed just before){{order_note}}. A reference to a non-existent step → issue `UNKNOWN_STEP`.
- Steps run in list order{{order_note2}}. Each step produces a stream of rows; a row is a dict column → value.

**Schema.** Readers declare a schema: an ordered dict column → type, types `int`, `str`, `decimal`, `timestamp`{{types_extra}}. Columns missing in the header → issue-free reject of every row with code `MISSING_COLUMN`{{schema_extra}}.

## Values

- `int`: optional `-`, digits. `decimal`: optional `-`, digits, `.`, digits; the value keeps the written scale. `str`: the text as is. `timestamp`: ISO 8601 `YYYY-MM-DDTHH:MM:SS` followed by `Z` or `±HH:MM`; it is converted to UTC.{{naive_ts_note}}.
- An empty field (`` between delimiters) is **null** for every type{{null_literal_note}}.
- A field that cannot be parsed as its column type is rejected: the row goes to `rejects` with code `BAD_VALUE` and a `detail` text that contains the column name (otherwise free text; the same holds for every reject); it does not continue. `int` accepts nothing else (no `+`, no spaces, no `1.0`).

## Core steps

- `read_csv` — params `path`, `schema`. The first line is the header (column names). Fields are separated by `,`; the CSV format is RFC 4180 (double quotes for fields containing the separator, quotes or newlines; `""` inside quotes is one quote). Lines end with `\n` or `\r\n`. Extra header columns not in the schema are ignored{{extra_cols_note}}. A row with a wrong number of fields is rejected with `BAD_ROW`. Output columns: the schema's columns in schema order.
- `select` — params `columns` (list of names) and optional `rename` (dict old → new). Output: the listed columns in the listed order, renamed. Unknown column → issue `UNKNOWN_COLUMN`.
- `filter` — param `where`: a condition (see below). Rows for which the condition is not true are dropped and counted as `filtered`.
- `write_csv` — params `path`, optional `columns` (default: all, in stream order). Writes a header line (also when the stream is empty) and one line per row; every line, including the last, ends with `\n`; `,` separator, `\n` line endings, minimal RFC 4180 quoting, null as an empty field, `decimal` with its scale, `timestamp` as `YYYY-MM-DDTHH:MM:SSZ` in UTC. The output is also passed on unchanged.

**Conditions** are JSON trees: `{"col": name, "op": one of == != < <= > >=, "value": literal}`, `{"and": [c, ...]}`, `{"or": [c, ...]}`, `{"not": c}`. Literal types must match the column type (strings for `str`/`decimal`/`timestamp` literals, written as in input files); mismatch → issue `BAD_TYPE`. Any comparison involving null is false (also `!=`); `not` of a comparison with null is true{{cond_extra}}.

## Report and order

- `rows_in` counts rows entering the step (for a reader: data lines of the file, including lines that the reader rejects), `rows_out` the rows it emits.
- Rows keep their input order through every step unless a requirement says otherwise.

@@ G1
**Null semantics.** Null is the same everywhere: an empty field{{g1_literal}} is null for every type; comparisons with null are false; null never equals null (also as a join or group key: null keys never match{{g1_group}}); arithmetic with a null operand gives null{{g1_agg}}; null is written as an empty field.

@@ G2
**Time.** All timestamps are converted to UTC when read. Timestamps without offset (`YYYY-MM-DDTHH:MM:SS`) are valid and are interpreted in the time zone `{{zone}}` (with its daylight saving rules; an ambiguous local time takes the first occurrence, a non-existent one is rejected `BAD_VALUE`). All date and time logic (filters, windows, partitions, watermarks) works in UTC, and every timestamp is written as `YYYY-MM-DDTHH:MM:SSZ`.

@@ G3
**Deterministic order.** The output of a run is a pure function of the definition, inputs and clock. Sorting is stable; grouping emits groups in ascending key order (nulls last); joins emit rows in left-input order, and for one left row its matches in right-input order; nothing depends on hashing or dict iteration of keys that were not inserted in input order.

@@ G4
**No crash, no silent loss.** A bad row never stops the run and never disappears: every row that is not emitted by a step is either counted as `filtered` (by a step whose purpose is to drop rows) or appears in `rejects` with a code from the closed list ({{reject_codes}}), the source path and the original line number. Every exception inside a step is turned into a reject of that row.

@@ G5
**Reconciliation.** For every step: `rows_in = rows_used + filtered + rejected`{{g5_extra}} (so `rows_in = rows_out + filtered + rejected` for every step that emits one row per input row). For the whole run, every input data line is accounted for: it either reaches an output, or is filtered or rejected somewhere, and `report` makes this check possible.

@@ R01
### CSV dialects
`read_csv` takes optional `delimiter` (one of {{delims}}; default `,`) and `encoding` (`"utf-8"` or `"utf-8-sig"`; default `"utf-8"`). With `"utf-8-sig"` a leading BOM (U+FEFF, also in a `str` input) is skipped; with `"utf-8"` a BOM is part of the first header name. Inputs given as `bytes` are decoded with the encoding; invalid bytes make the line a `BAD_ROW` reject.

@@ R02
### JSON Lines input
`read_jsonl` (params `path`, `schema`): one JSON object per line; lines that are empty or contain only whitespace are skipped (and not counted). A `decimal` read from a JSON number keeps the scale as written in the JSON text (`1.50` → scale 2). Nested objects are flattened to columns `a.b.c`. A schema column absent from an object is null; a JSON `null` is null; a value of the wrong JSON type for the column (`int` ← JSON integer, `decimal` ← JSON number or numeric string, `str` ← JSON string, `timestamp` ← JSON string) → `BAD_VALUE`. Invalid JSON → `BAD_ROW`.

@@ R03
### Fixed-width input
`read_fixed` (params `path`, `fields`: list of `{"name", "start", "width", "type"}` with 0-based `start`). Each line is cut into fields, which are stripped of spaces (only the space character); an empty field is null. A line shorter than `max(start + width)` over all fields is `BAD_ROW`.

@@ R04
### Multiple input files
Reader `path` may be a glob pattern with `*` (any characters except `/`). Matching input paths are read in ascending path order (comparing the path strings by code points) and concatenated; `Reject.source` names the actual file. Each file has its own header; columns are matched by name, so files may order them differently. No matching file → `PipelineError` with `MISSING_INPUT`.

@@ R05
### Type formats
Schema entries may be dicts: `{"type": "decimal", "decimal_sep": "{{decimal_sep}}"}`, `{"type": "date", "format": "{{date_format_name}}"}` for a new type `date` (written as `YYYY-MM-DD`), and `{"type": "timestamp", "format": "{{ts_format_name}}"}` (a timestamp read with a format has no offset and is{{r05_tz}}). Format codes: {{format_codes}}.

@@ R06
### Schema evolution
Readers accept `defaults` (column → literal) and `on_extra` (`"ignore"` or `"error"`, default `"{{extra_default}}"`). Defaults are written as in input files and parsed with the column type (`"7"` for an `int`). A schema column missing from a file's header (for `read_jsonl`: a column absent from an object) is filled with its default (or null without default) instead of rejecting every row. With `on_extra = "error"` a header containing columns not in the schema rejects every row of that file with `EXTRA_COLUMN` (for `read_jsonl`: every object that has a flattened key not in the schema). `read_fixed` ignores both options.

@@ R07
### Allowed values
Schema entries may be `{"type": "str", "allowed": [...]}`; any other non-null value is rejected with `NOT_ALLOWED`. Comparison is exact (case-sensitive) unless `"ignore_case": true`, in which case the value is replaced by the first matching spelling in the `allowed` list.

@@ R08
### Primary keys
Readers accept `key` (list of columns). Duplicate keys within one reader's output are handled by `{{dup_policy}}`: `first` keeps the first row, `last` keeps the last, `reject` rejects every row after the first with `DUPLICATE_KEY`. The policy can be overridden by `on_duplicate`. Rows with a null key column are rejected with `NULL_KEY`. Dropped duplicates under `first`/`last` count as `filtered`; a kept row stays at its own position (under `last`, at the position of the last occurrence). Duplicates are detected over the reader's whole output (all files of a glob). `NULL_KEY` is checked first; rejected null-key rows take no part in duplicate detection.

@@ R09
### Computed columns
`compute` step: param `columns` (dict new name → expression). Expressions are JSON trees: `{"col": c}`, `{"lit": v, "type": t}`, `{"op": "+"|"-"|"*"|"/", "args": [a, b]}`, `{"op": "concat", "args": [...]}`, `{"op": "if", "args": [cond, a, b]}` (cond is a condition tree). `/` on `int`s is exact division producing a `decimal` with scale {{div_scale}} (half-even); division by zero gives null and is not an error. `+ - *` on two `int`s give an `int`; with a `decimal` operand the result is a `decimal` (an `int` counts as scale 0) with scale `max(s1, s2)` for `+ -` and `s1 + s2` for `*`; `/` with a `decimal` operand also gives scale {{div_scale}}. Arithmetic with a null operand gives null. `concat` turns its arguments into text as `write_csv` writes them (null → empty) and gives a `str`. Both branches of `if` must have the same type. Types are checked at validation (`BAD_TYPE`). New columns are appended in the given order; a name equal to an existing column replaces it in place.

@@ R10
### Grouping
`group` step: params `by` (list of columns) and `aggs` (dict output column → `{"fn": sum|avg|min|max|count|count_distinct, "col": c}`; `count` without `col` counts rows). Output: one row per group, columns `by` then `aggs`, groups in ascending key order. `sum` of `int`s is an `int`; `sum` of `decimal`s is a `decimal` with the largest scale among the summed values; `min`/`max` return a value of the column (as written); `count`/`count_distinct` are `int`s (`count_distinct` of no values is 0). `avg` is a `decimal` with scale {{avg_scale}} (half-even). Null values are ignored by every aggregate except `count` without `col`; an aggregate over only nulls is null (`count`: 0).

@@ R11
### Joins
`join` step: params `right` (a step id), `on` (list of column pairs `[left, right]`), `how` (`inner` or `left`), optional `suffix` (default `_r`) appended to right columns whose names clash with left ones. Output: left columns, then right columns except the join columns. With `left`, unmatched left rows get nulls for right columns. Right-side rows are not counted in the step's `rows_in`. With `inner`, left rows without a match count as `filtered`; null join keys never match.

@@ R12
### Window functions
`window` step: params `partition` (columns), `order` (list of `[column, "asc"|"desc"]`), `fns` (dict new column → `{"fn": running_sum|rank|dense_rank|lag|row_number, "col": c, "offset": n}`). Rows are emitted in their input order with the new columns appended. `rank` gives equal values the same rank with gaps; ties in `order` are broken by input order; nulls sort last for `asc` and first for `desc`. `running_sum` skips null values: it is null until the first non-null value of the partition, and a later null row shows the sum so far. `lag` takes `offset` (default 1) and gives null before the start of the partition.

@@ R13
### Deduplication
`dedupe` step: params `key` (columns) and `keep` (`"first"`, `"last"`, or `{"max": column}` / `{"min": column}`). Kept rows stay at the position of the first row of their key group; removed rows count as `filtered`. With `max`/`min`, ties keep the earliest row; null never wins (a group with only nulls keeps its first row). Rows with a null in a key column are never duplicates of each other (G1-style): each is kept.

@@ R14
### Pivot and unpivot
`pivot` (params `index`, `column`, `value`, `agg` one of sum|count|first): one row per distinct index value, in ascending index order, with the `index` column first and then a column per distinct non-null value of `column` in ascending order (named by the value as written). `first` takes the first non-null value in input order. A missing cell (or one with only null values) is null for `sum`/`first` and 0 for `count`. A null index value forms its own row, placed last. Rows with a null `column` value are filtered. `unpivot` (params `keep`, `columns`, `name_col`, `value_col`): one output row per input row and listed column, in column order, with the columns `keep` (in the given order), then `name_col` (`str`), then `value_col`; all listed columns must have the same type (`BAD_TYPE`).

@@ R15
### Time windows
`bucket` step: param `ts` (timestamp column), `size` (`"{{bucket_size}}"` or any of `"15m"`, `"1h"`, `"1d"`, `"7d"`), output column `bucket_start` (timestamp) appended. Buckets are aligned to `1970-01-01T00:00:00Z` (weeks start on Thursday, as a consequence). A null timestamp gives a null bucket.

@@ R16
### Currency conversion
`convert` step: params `amount` (decimal column), `currency` (column), `at` (timestamp column), `rates` (a step id whose rows have `currency`, `valid_from` (timestamp), `rate` (decimal)), `target` (`"{{target_currency}}"`). The rate used is the one with the greatest `valid_from <= at` for that currency (an "as-of" match); the target currency itself has rate 1. If several rates of a currency have the same `valid_from`, the last one in the rates step's order wins. The result column `amount_{{target_lower}}` (appended) = amount × rate rounded to 2 decimals half-even; a null amount gives null. No applicable rate (also a null currency, a null `at`, or a matching rate row whose `rate` is null) → reject `NO_RATE`; this is checked before the amount, so a null amount with an applicable rate gives null.

@@ R17
### Slowly changing dimension (type 2)
`scd2` step: params `key`, `tracked` (columns), `current` (a step id with the existing dimension: the key, tracked columns, `valid_from`, `valid_to` (timestamp or null = current)). For each input row: if no current version exists, a new version starts at `now`; if the tracked values differ from the current version, the current version gets `valid_to = now` and a new version starts at `now`; otherwise nothing changes. Several input rows with the same key are applied in input order (each may close the version opened by the previous one; such versions share `valid_from = now` and keep their processing order). The step outputs the whole new dimension sorted by key and `valid_from`, with the columns key, tracked (in the given order), `valid_from`, `valid_to`. Its `rows_used` counts the input rows; `rows_out` the dimension rows.

@@ R18
### String normalization
`normalize` step: param `columns` (dict column → list of operations among `trim`, `lower`, `upper`, `nfc`, `collapse_spaces`), applied in list order to non-null `str` values. `trim` removes leading/trailing spaces, tabs, `\r` and `\n`; `collapse_spaces` replaces every run of those characters by one space; `nfc` is Unicode normalization form C; `lower`/`upper` are Python's Unicode case mappings.

@@ R19
### Lookup tables
`lookup` step: params `table` (a step id with columns `from`, `to`), `column`, `output` (new column), `default` (literal or null). The `output` column (appended; the original column is kept) gets the first matching `to` in the table's order; no match or a null value → default.

@@ R20
### Explode and split
`split` step: params `column`, `sep`, `into` (list of new column names, appended; the original column is kept); missing parts are null, extra parts are dropped; a null value gives nulls. New column names (`into` here, `name_col`/`value_col` of `unpivot`, `output` of `lookup`) must not exist in the input stream (`BAD_STEP`). `explode` step: param `column`, `sep`: one output row per part, in order, with the column replaced by the part; an empty or null value gives one row with null.

@@ R21
### Quality checks
`check` step: param `rules`: list of `{"col", "rule": not_null|range|regex|unique, "min", "max", "pattern", "level": "error"|"warn"}`. A row violating an `error` rule is rejected with code `CHECK_<RULE>` (e.g. `CHECK_RANGE`); `warn` violations keep the row and are listed in `RunResult.warnings` (step, source, line, rule). `unique` considers the step's input rows in order; the second and later occurrences violate it. `level` defaults to `"error"`. `regex` must match the whole value (`re.fullmatch`). A null value violates only `not_null` (it never violates `range`, `regex` or `unique`; `unique` ignores nulls). A row with several `error` violations is rejected once, with the code of the first violated rule in `rules` order. In `warnings`, `rule` is the rule name (`not_null`, `range`, `regex`, `unique`), not the `CHECK_*` code.

@@ R22
### Reject threshold
A definition may set `max_reject_ratio` (default {{reject_ratio}}). After the run, if `total rejects / total input data lines` exceeds it, `run` raises `PipelineError` with issue `TOO_MANY_REJECTS`; the error has attributes `result` (the `RunResult` that would have been returned).

@@ R23
### Quality report
`RunResult.quality`: dict step id → dict reject code → count, including steps with zero rejects (empty dict); and `RunResult.quality_total`: dict code → count over the run. `quality` has an entry for every executed step; `quality_total` lists only codes that occurred.

@@ R24
### CSV output options
`write_csv` takes `delimiter` (default `,`), `quoting` (`"minimal"` or `"all"`), `decimal_sep`, `date_format` (default `YYYY-MM-DD`; also used for `date` columns), `null` (string for null, default empty). Header uses the same quoting.

@@ R25
### JSON Lines output
`write_jsonl` (params `path`, optional `columns`, `nest`: true to turn `a.b` columns back into nested objects). `int` → JSON integer, `decimal` → JSON string with its scale, timestamps as in CSV, null → JSON `null`, keys in column order, compact separators `,` and `:`.

@@ R26
### Partitioned output
Writers take `partition_by` (a column; for a timestamp column the partition value is the UTC date). The path becomes `<dir>/<column>=<value>/part.csv` (`<dir>` = the path without its file name) for each distinct value in ascending order; null → `__null__`. The partition column is not written inside the files. The null partition `__null__` is written last. For `write_jsonl` the file is `part.jsonl`.

@@ R27
### Top-N summary
`top` step: params `by` (numeric column), `n` (default {{top_n}}), `desc` (default true), optional `group` (column: top `n` per group). Ties at the boundary are resolved by input order; rows with a null `by` value and rows outside the top `n` count as `filtered` (`rows_used = rows_out`). Output rows are ordered by rank (within each group; groups in ascending order). `top` emits the selected input rows unchanged (no rank column).

@@ R28
### Incremental runs
The constructor takes `state` (a dict-like store the engine reads and updates). A reader with `incremental: {"column": ts_col}` emits only rows with `ts_col > watermark` (the stored maximum of earlier runs for that step) and after the run stores the new maximum. Rows at or below the watermark count as `filtered`. A row whose watermark column is null is not emitted and counts as `filtered`. When `run` raises (any `PipelineError`, including `TOO_MANY_REJECTS`), `state` is left unchanged.

@@ R29
### Idempotent outputs
Running the same pipeline twice on the same inputs and state-before-run gives identical outputs. With `mode: "merge"` and `key` on a writer, the writer merges rows into the existing output given in `inputs` under the same path: rows with an existing key replace the old row in place, new rows are appended in input order; running a merge twice with the same input leaves the output unchanged. If the output path is not in `inputs`, a merge writer writes from scratch. A writer's `rows_out` is the number of rows of its input stream, not the size of the resulting file.

@@ R30
### Late data
With `incremental`, a reader may set `grace` (`"{{grace}}"`): rows with `watermark - grace < ts <= watermark` are emitted again (re-processed) instead of filtered; combined with merge writers they correct earlier outputs.

@@ R31
### Explain
`explain()` returns the execution plan without reading inputs: list of `PlanStep(step, op, inputs, columns)` in execution order, where `columns` is the ordered list of `(name, type)` the step outputs. Issues make `explain()` raise `PipelineError` like `run`. `inputs` lists the main `input` first, then the other step references of the step (`right`, `rates`, `current`, `table`) in that order. For `pivot` (whose columns depend on the data) `columns` lists only the `index` column.

@@ R32
### Dependency order
`input` (and every step reference) may name any step, also one listed later. Steps run in topological order; among steps that are ready at the same time, the one listed first runs first. A cycle → issue `CYCLE` naming the steps involved in list order. The `CYCLE` issue has `step` = `None` and its `message` contains the ids of the steps in the cycle in list order.
