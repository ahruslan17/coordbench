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
```

- `Issue`: `code` (str), `step` (step id or `None`), `message` (str).
- `RunResult`: `outputs` (dict path → str, the written files), `rejects` (list of `Reject`), `report` (list of `StepReport`, one per executed step in execution order), `quality`, `quality_total` (see "Quality report").
- `Reject`: `step` (id of the step that rejected the row), `source` (input path the row came from), `line` (1-based line number of the row in that input; the header is line 1), `code` (str), `detail` (str).
- `StepReport`: `step`, `rows_in`, `rows_out`, `rows_used`, `filtered` (rows removed by a filter-like step), `rejected` (rows sent to `rejects`). `rows_used` is the number of input rows that contributed to the output: for steps that emit one row per input row it equals `rows_out`; for steps that combine or expand rows (grouping, joins, pivot, unpivot, explode, slowly changing dimension) it counts the input rows that were not filtered or rejected.
- `run` on a definition that has validation errors raises `PipelineError` with attribute `issues` (the list `validate()` returns). Otherwise, a missing input path raises `PipelineError` with one issue `MISSING_INPUT` whose `step` is the reader's id. A definition with an empty `steps` list is valid and produces an empty result. Nothing else ever raises: bad data is rejected row by row.

## Definition format

```python
{"steps": [ {"id": "read_sales", "op": "read_csv", "path": "sales.csv", "schema": {...}}, ... ]}
```

- `steps` is a list; every step has a unique `id` (`DUPLICATE_ID` issue otherwise) and an `op`. Unknown `op` or a missing/unknown parameter → issue `BAD_STEP`.
- Every step except readers consumes one input stream: the output of the step named in its `input` key, which must refer to a step listed **earlier** (default: the step listed just before) — see "Dependency order", which lifts the 'earlier' restriction. A reference to a non-existent step → issue `UNKNOWN_STEP`.
- Steps run in list order (or dependency order, see "Dependency order"). Each step produces a stream of rows; a row is a dict column → value.

**Schema.** Readers declare a schema: an ordered dict column → type, types `int`, `str`, `decimal`, `timestamp`. Columns missing in the header → issue-free reject of every row with code `MISSING_COLUMN` (see "Schema evolution").

## Values

- `int`: optional `-`, digits. `decimal`: optional `-`, digits, `.`, digits; the value keeps the written scale. `str`: the text as is. `timestamp`: ISO 8601 `YYYY-MM-DDTHH:MM:SS` followed by `Z` or `±HH:MM`; it is converted to UTC. A timestamp without offset is interpreted in the time zone given in the global rules..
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

1. **Time.** All timestamps are converted to UTC when read. Timestamps without offset (`YYYY-MM-DDTHH:MM:SS`) are valid and are interpreted in the time zone `America/New_York` (with its daylight saving rules; an ambiguous local time takes the first occurrence, a non-existent one is rejected `BAD_VALUE`). All date and time logic (filters, windows, partitions, watermarks) works in UTC, and every timestamp is written as `YYYY-MM-DDTHH:MM:SSZ`.
2. **Deterministic order.** The output of a run is a pure function of the definition, inputs and clock. Sorting is stable; grouping emits groups in ascending key order (nulls last); joins emit rows in left-input order, and for one left row its matches in right-input order; nothing depends on hashing or dict iteration of keys that were not inserted in input order.
3. **Reconciliation.** For every step: `rows_in = rows_used + filtered + rejected` (for a join, right-side rows are not part of `rows_in`) (so `rows_in = rows_out + filtered + rejected` for every step that emits one row per input row). For the whole run, every input data line is accounted for: it either reaches an output, or is filtered or rejected somewhere, and `report` makes this check possible.

## Requirements

### Requirement 1: JSON Lines input
`read_jsonl` (params `path`, `schema`): one JSON object per line; lines that are empty or contain only whitespace are skipped (and not counted). A `decimal` read from a JSON number keeps the scale as written in the JSON text (`1.50` → scale 2). Nested objects are flattened to columns `a.b.c`. A schema column absent from an object is null; a JSON `null` is null; a value of the wrong JSON type for the column (`int` ← JSON integer, `decimal` ← JSON number or numeric string, `str` ← JSON string, `timestamp` ← JSON string) → `BAD_VALUE`. Invalid JSON → `BAD_ROW`.

**Examples.**
- `read_jsonl` flattens `a.b` and writes `a.b,s\n1,x\n`
- `read_jsonl` keeps the written scale of a decimal: `{"d":1.50}\n{"d":2.0}\n` is written as `d\n1.50\n2.0\n`
- `read_jsonl` skips a blank line, makes an absent column null and counts two data lines


### Requirement 2: Fixed-width input
`read_fixed` (params `path`, `fields`: list of `{"name", "start", "width", "type"}` with 0-based `start`). Each line is cut into fields, which are stripped of spaces (only the space character); an empty field is null. A line shorter than `max(start + width)` over all fields is `BAD_ROW`.

**Examples.**
- `read_fixed` cuts `  1ab \n  2cd \n` into `id` (0..3) and `code` (3..6), strips spaces and writes `id,code\n1,ab\n2,cd\n`
- `read_fixed` rejects a line shorter than the six characters the fields need with `BAD_ROW`


### Requirement 3: Multiple input files
Reader `path` may be a glob pattern with `*` (any characters except `/`). Matching input paths are read in ascending path order (comparing the path strings by code points) and concatenated; `Reject.source` names the actual file. Each file has its own header; columns are matched by name, so files may order them differently. No matching file → `PipelineError` with `MISSING_INPUT`.

**Examples.**
- `read_csv` of the glob `parts/*.csv` reads `parts/a.csv` then `parts/b.csv` in ascending path order, matching columns by name, and writes `id,name\n1,a\n2,b\n`
- `run` raises `PipelineError` with `MISSING_INPUT` when the glob matches no file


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


### Requirement 6: Grouping
`group` step: params `by` (list of columns) and `aggs` (dict output column → `{"fn": sum|avg|min|max|count|count_distinct, "col": c}`; `count` without `col` counts rows). Output: one row per group, columns `by` then `aggs`, groups in ascending key order. `sum` of `int`s is an `int`; `sum` of `decimal`s is a `decimal` with the largest scale among the summed values; `min`/`max` return a value of the column (as written); `count`/`count_distinct` are `int`s (`count_distinct` of no values is 0). `avg` is a `decimal` with scale 2 (half-even). Null values are ignored by every aggregate except `count` without `col`; an aggregate over only nulls is null (`count`: 0).

**Examples.**
- `group` by `g` with `count`, `sum` and `avg` over `v` emits groups in ascending key order and writes `g,n,s,a\na,2,4,2.00\nb,1,2,2.00\n`
- groups with a null key come last; aggregates ignore nulls, so the group `a` sums to 2 and the null group is written last: `g,s,c\na,2,1\n,1,1\n`


### Requirement 7: Joins
`join` step: params `right` (a step id), `on` (list of column pairs `[left, right]`), `how` (`inner` or `left`), optional `suffix` (default `_r`) appended to right columns whose names clash with left ones. Output: left columns, then right columns except the join columns. With `left`, unmatched left rows get nulls for right columns. Right-side rows are not counted in the step's `rows_in`. With `inner`, left rows without a match count as `filtered`; null join keys never match.

**Examples.**
- an `inner` join on `id = rid` keeps left order and writes `id,name,dept\n1,a,x\n3,c,z\n`; the unmatched left row counts as filtered
- a `left` join suffixes the clashing `name` to `name_r` and fills unmatched right columns with null: `id,name,name_r\n1,a,R\n2,b,\n3,c,\n`


### Requirement 8: Time windows
`bucket` step: param `ts` (timestamp column), `size` (`"7d"` or any of `"15m"`, `"1h"`, `"1d"`, `"7d"`), output column `bucket_start` (timestamp) appended. Buckets are aligned to `1970-01-01T00:00:00Z` (weeks start on Thursday, as a consequence). A null timestamp gives a null bucket.

**Examples.**
- `bucket` with size `7d` aligns `2024-05-17T13:47:29Z` to the start of its bucket `2024-05-16T00:00:00Z` and appends the column `bucket_start`
- `bucket` of a null timestamp gives a null bucket and is written as an empty field


### Requirement 9: Slowly changing dimension (type 2)
`scd2` step: params `key`, `tracked` (columns), `current` (a step id with the existing dimension: the key, tracked columns, `valid_from`, `valid_to` (timestamp or null = current)). For each input row: if no current version exists, a new version starts at `now`; if the tracked values differ from the current version, the current version gets `valid_to = now` and a new version starts at `now`; otherwise nothing changes. Several input rows with the same key are applied in input order (each may close the version opened by the previous one; such versions share `valid_from = now` and keep their processing order). The step outputs the whole new dimension sorted by key and `valid_from`, with the columns key, tracked (in the given order), `valid_from`, `valid_to`. Its `rows_used` counts the input rows; `rows_out` the dimension rows.

**Examples.**
- `scd2` closes the current version of a changed key at the clock time and opens a new version for the new key: `id,plan,valid_from,valid_to\n1,basic,2024-01-01T00:00:00Z,2024-03-01T00:00:00Z\n1,pro,2024-03-01T00:00:00Z,\n2,free,2024-03-01T00:00:00Z,\n`
- `scd2` leaves the dimension unchanged when the tracked values of a key match the current version: `id,plan,valid_from,valid_to\n1,basic,2024-01-01T00:00:00Z,\n`


### Requirement 10: String normalization
`normalize` step: param `columns` (dict column → list of operations among `trim`, `lower`, `upper`, `nfc`, `collapse_spaces`), applied in list order to non-null `str` values. `trim` removes leading/trailing spaces, tabs, `\r` and `\n`; `collapse_spaces` replaces every run of those characters by one space; `nfc` is Unicode normalization form C; `lower`/`upper` are Python's Unicode case mappings.

**Examples.**
- `normalize` applies `trim`, `lower` and `collapse_spaces` in list order: `s\na b\nx\n`
- `nfc` composes the decomposed `a` plus combining acute accent and `upper` uppercases it: `s\nÁ\n`


### Requirement 11: Explode and split
`split` step: params `column`, `sep`, `into` (list of new column names, appended; the original column is kept); missing parts are null, extra parts are dropped; a null value gives nulls. New column names (`into` here, `name_col`/`value_col` of `unpivot`, `output` of `lookup`) must not exist in the input stream (`BAD_STEP`). `explode` step: param `column`, `sep`: one output row per part, in order, with the column replaced by the part; an empty or null value gives one row with null.

**Examples.**
- `split` on `,` into three columns pads missing parts with null and keeps the original column: `id,tags,t1,t2,t3\n1,"x,y",x,y,\n2,x,x,,\n`
- `explode` on `;` emits one row per part; an empty value gives one row with null and the step's `rows_used` stays the input row count: `id,tags\n1,x\n1,y\n2,\n`


### Requirement 12: Reject threshold
A definition may set `max_reject_ratio` (default 0.05). After the run, if `total rejects / total input data lines` exceeds it, `run` raises `PipelineError` with issue `TOO_MANY_REJECTS`; the error has attributes `result` (the `RunResult` that would have been returned).

**Examples.**
- the default `max_reject_ratio` is `0.05`: `1` rejected rows out of 20 input lines are at the threshold and allowed; 19 rows are written
- one more reject (2 over 20 lines) makes `run` raise `PipelineError` with `TOO_MANY_REJECTS` and an attribute `result`


### Requirement 13: Quality report
`RunResult.quality`: dict step id → dict reject code → count, including steps with zero rejects (empty dict); and `RunResult.quality_total`: dict code → count over the run. `quality` has an entry for every executed step; `quality_total` lists only codes that occurred.

**Examples.**
- `quality` maps every executed step to its reject codes (an empty dict without rejects) and `quality_total` sums over the run
- each reject code is counted separately in `quality`


### Requirement 14: CSV output options
`write_csv` takes `delimiter` (default `,`), `quoting` (`"minimal"` or `"all"`), `decimal_sep`, `date_format` (default `YYYY-MM-DD`; also used for `date` columns), `null` (string for null, default empty). Header uses the same quoting.

**Examples.**
- `write_csv` with `quoting="all"` and `delimiter=";"` quotes the header and every field: `"id";"name"\n"1";"a;b"\n"2";"c"\n`
- `decimal_sep=","`, `null="NULL"` and `delimiter="|"` change the written decimals and nulls: `x|s\n1,50|NULL\n2,000|z\n`


### Requirement 15: Incremental runs
The constructor takes `state` (a dict-like store the engine reads and updates). A reader with `incremental: {"column": ts_col}` emits only rows with `ts_col > watermark` (the stored maximum of earlier runs for that step) and after the run stores the new maximum. Rows at or below the watermark count as `filtered`. A row whose watermark column is null is not emitted and counts as `filtered`. When `run` raises (any `PipelineError`, including `TOO_MANY_REJECTS`), `state` is left unchanged.

**Examples.**
- a reader with `incremental` emits every row on the first run; the second run over the same file filters all 3 rows and writes an empty file
- a row whose watermark column is null is not emitted, counts as filtered, and the new maximum is stored in `state`


### Requirement 16: Dependency order
`input` (and every step reference) may name any step, also one listed later. Steps run in topological order; among steps that are ready at the same time, the one listed first runs first. A cycle → issue `CYCLE` naming the steps involved in list order. The `CYCLE` issue has `step` = `None` and its `message` contains the ids of the steps in the cycle in list order.

**Examples.**
- a step reference may name a step listed later: `r`, `s`, `w` run in topological order even though `w` is declared first
- a cycle is a `CYCLE` issue with a null `step` whose message names the steps of the cycle in list order
