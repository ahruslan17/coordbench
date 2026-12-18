# Sensorium: a data pipeline engine for readings from environmental sensors

Build a Python package `sensorium`: an engine that runs declarative data pipelines over in-memory files. It is used to process readings from environmental sensors.
There is no network and no real file system: inputs are given as a dict `path → content`, outputs are returned the same way.

## General conventions

- Python 3.11+, standard library only (no pandas). `import sensorium` must work from the repository root.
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
- `RunResult`: `outputs` (dict path → str, the written files), `rejects` (list of `Reject`), `report` (list of `StepReport`, one per executed step in execution order), `warnings` (list, see "Quality checks").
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

**Schema.** Readers declare a schema: an ordered dict column → type, types `int`, `str`, `decimal`, `timestamp`, and `date` (see "Type formats"). Columns missing in the header → issue-free reject of every row with code `MISSING_COLUMN`.

## Values

- `int`: optional `-`, digits. `decimal`: optional `-`, digits, `.`, digits; the value keeps the written scale. `str`: the text as is. `timestamp`: ISO 8601 `YYYY-MM-DDTHH:MM:SS` followed by `Z` or `±HH:MM`; it is converted to UTC. A timestamp without offset is interpreted in the time zone given in the global rules..
- An empty field (`` between delimiters) is **null** for every type.
- A field that cannot be parsed as its column type is rejected: the row goes to `rejects` with code `BAD_VALUE` and a `detail` text that contains the column name (otherwise free text; the same holds for every reject); it does not continue. `int` accepts nothing else (no `+`, no spaces, no `1.0`).

## Core steps

- `read_csv` — params `path`, `schema`. The first line is the header (column names). Fields are separated by `,`; the CSV format is RFC 4180 (double quotes for fields containing the separator, quotes or newlines; `""` inside quotes is one quote). Lines end with `\n` or `\r\n`. Extra header columns not in the schema are ignored. A row with a wrong number of fields is rejected with `BAD_ROW`. Output columns: the schema's columns in schema order.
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

1. **Time.** All timestamps are converted to UTC when read. Timestamps without offset (`YYYY-MM-DDTHH:MM:SS`) are valid and are interpreted in the time zone `Asia/Kolkata` (with its daylight saving rules; an ambiguous local time takes the first occurrence, a non-existent one is rejected `BAD_VALUE`). All date and time logic (filters, windows, partitions, watermarks) works in UTC, and every timestamp is written as `YYYY-MM-DDTHH:MM:SSZ`.
2. **Deterministic order.** The output of a run is a pure function of the definition, inputs and clock. Sorting is stable; grouping emits groups in ascending key order (nulls last); joins emit rows in left-input order, and for one left row its matches in right-input order; nothing depends on hashing or dict iteration of keys that were not inserted in input order.
3. **No crash, no silent loss.** A bad row never stops the run and never disappears: every row that is not emitted by a step is either counted as `filtered` (by a step whose purpose is to drop rows) or appears in `rejects` with a code from the closed list (`BAD_VALUE`, `BAD_ROW`, `MISSING_COLUMN`, `NOT_ALLOWED`, `DUPLICATE_KEY`, `NULL_KEY`, `CHECK_NOT_NULL`, `CHECK_RANGE`, `CHECK_REGEX`, `CHECK_UNIQUE`), the source path and the original line number. Every exception inside a step is turned into a reject of that row.

## Requirements

### Requirement 1: CSV dialects
`read_csv` takes optional `delimiter` (one of `,`, `;`, `\t`, `|`; default `,`) and `encoding` (`"utf-8"` or `"utf-8-sig"`; default `"utf-8"`). With `"utf-8-sig"` a leading BOM (U+FEFF, also in a `str` input) is skipped; with `"utf-8"` a BOM is part of the first header name. Inputs given as `bytes` are decoded with the encoding; invalid bytes make the line a `BAD_ROW` reject.

**Examples.**
- `read_csv` with `delimiter=";"` reads `id;name\n1;a\n2;b\n`; `write_csv` writes commas: `id,name\n1,a\n2,b\n`
- `read_csv` with `encoding="utf-8-sig"` skips the leading BOM of `\ufeffid,name\n1,a\n` and reads column `id`
- `read_csv` turns an invalid UTF-8 byte sequence on line 3 into a `BAD_ROW` reject


### Requirement 2: JSON Lines input
`read_jsonl` (params `path`, `schema`): one JSON object per line; lines that are empty or contain only whitespace are skipped (and not counted). A `decimal` read from a JSON number keeps the scale as written in the JSON text (`1.50` → scale 2). Nested objects are flattened to columns `a.b.c`. A schema column absent from an object is null; a JSON `null` is null; a value of the wrong JSON type for the column (`int` ← JSON integer, `decimal` ← JSON number or numeric string, `str` ← JSON string, `timestamp` ← JSON string) → `BAD_VALUE`. Invalid JSON → `BAD_ROW`.

**Examples.**
- `read_jsonl` flattens `a.b` and writes `a.b,s\n1,x\n`
- `read_jsonl` keeps the written scale of a decimal: `{"d":1.50}\n{"d":2.0}\n` is written as `d\n1.50\n2.0\n`
- `read_jsonl` skips a blank line, makes an absent column null and counts two data lines


### Requirement 3: Fixed-width input
`read_fixed` (params `path`, `fields`: list of `{"name", "start", "width", "type"}` with 0-based `start`). Each line is cut into fields, which are stripped of spaces (only the space character); an empty field is null. A line shorter than `max(start + width)` over all fields is `BAD_ROW`.

**Examples.**
- `read_fixed` cuts `  1ab \n  2cd \n` into `id` (0..3) and `code` (3..6), strips spaces and writes `id,code\n1,ab\n2,cd\n`
- `read_fixed` rejects a line shorter than the six characters the fields need with `BAD_ROW`


### Requirement 4: Multiple input files
Reader `path` may be a glob pattern with `*` (any characters except `/`). Matching input paths are read in ascending path order (comparing the path strings by code points) and concatenated; `Reject.source` names the actual file. Each file has its own header; columns are matched by name, so files may order them differently. No matching file → `PipelineError` with `MISSING_INPUT`.

**Examples.**
- `read_csv` of the glob `parts/*.csv` reads `parts/a.csv` then `parts/b.csv` in ascending path order, matching columns by name, and writes `id,name\n1,a\n2,b\n`
- `run` raises `PipelineError` with `MISSING_INPUT` when the glob matches no file


### Requirement 5: Type formats
Schema entries may be dicts: `{"type": "decimal", "decimal_sep": ","}`, `{"type": "date", "format": "YYYYMMDD"}` for a new type `date` (written as `YYYY-MM-DD`), and `{"type": "timestamp", "format": "DD.MM.YYYY HH:MM"}` (a timestamp read with a format has no offset and is interpreted in the time zone given in the global rules). Format codes: `DD`, `MM`, `YYYY`, `HH` (24 h), `MM` after `HH:` means minutes, `SS`.

**Examples.**
- `read_csv` with `{"type": "decimal", "decimal_sep": ","}` reads `1,50` as the decimal `1.50` and `write_csv` writes `d\n1.50\n`
- a `date` read with the format `YYYYMMDD` from `20240307` is written in ISO form `d\n2024-03-07\n`


### Requirement 6: Allowed values
Schema entries may be `{"type": "str", "allowed": [...]}`; any other non-null value is rejected with `NOT_ALLOWED`. Comparison is exact (case-sensitive) unless `"ignore_case": true`, in which case the value is replaced by the first matching spelling in the `allowed` list.

**Examples.**
- `allowed` values are compared exactly: `c` on line 3 is rejected with `NOT_ALLOWED` and `s\na\n` is written
- with `ignore_case` the value `GOLD` is replaced by the first matching spelling `Gold`


### Requirement 7: Primary keys
Readers accept `key` (list of columns). Duplicate keys within one reader's output are handled by `default policy `last``: `first` keeps the first row, `last` keeps the last, `reject` rejects every row after the first with `DUPLICATE_KEY`. The policy can be overridden by `on_duplicate`. Rows with a null key column are rejected with `NULL_KEY`. Dropped duplicates under `first`/`last` count as `filtered`; a kept row stays at its own position (under `last`, at the position of the last occurrence). Duplicates are detected over the reader's whole output (all files of a glob). `NULL_KEY` is checked first; rejected null-key rows take no part in duplicate detection.

**Examples.**
- `read_csv` with `key=["id"]` applies the default policy `last` to `id,name\n1,a\n1,b\n2,c\n,d\n`: it keeps 2 of 4 rows, filters 1 duplicate and rejects 1 row (null key) and writes `id,name\n1,b\n2,c\n`
- `on_duplicate="reject"` rejects every row after the first with the same key with `DUPLICATE_KEY`


### Requirement 8: Window functions
`window` step: params `partition` (columns), `order` (list of `[column, "asc"|"desc"]`), `fns` (dict new column → `{"fn": running_sum|rank|dense_rank|lag|row_number, "col": c, "offset": n}`). Rows are emitted in their input order with the new columns appended. `rank` gives equal values the same rank with gaps; ties in `order` are broken by input order; nulls sort last for `asc` and first for `desc`. `running_sum` skips null values: it is null until the first non-null value of the partition, and a later null row shows the sum so far. `lag` takes `offset` (default 1) and gives null before the start of the partition.

**Examples.**
- `window` ordered by `v` gives equal values the same `rank` with gaps, a dense rank without gaps and a row number per row: `g,v,rn,rk,dr\na,10,1,1,1\na,10,2,1,1\na,20,3,3,2\n`
- `running_sum` skips nulls and `lag` with offset 2 looks two rows back in `v` order; the rows stay in input order: `g,v,s,l\na,,4,1\na,3,4,\na,1,1,\n`


### Requirement 9: Pivot and unpivot
`pivot` (params `index`, `column`, `value`, `agg` one of sum|count|first): one row per distinct index value, in ascending index order, with the `index` column first and then a column per distinct non-null value of `column` in ascending order (named by the value as written). `first` takes the first non-null value in input order. A missing cell (or one with only null values) is null for `sum`/`first` and 0 for `count`. A null index value forms its own row, placed last. Rows with a null `column` value are filtered. `unpivot` (params `keep`, `columns`, `name_col`, `value_col`): one output row per input row and listed column, in column order, with the columns `keep` (in the given order), then `name_col` (`str`), then `value_col`; all listed columns must have the same type (`BAD_TYPE`).

**Examples.**
- `pivot` by `r` over non-null `k` values, aggregating `sum(v)`, names columns by the value as written and puts `index` first: `r,x,y\na,1,2\nb,3,\n`
- `unpivot` emits one row per input row and listed column in column order: `r,metric,value\na,x,1\na,y,2\n`


### Requirement 10: Time windows
`bucket` step: param `ts` (timestamp column), `size` (`"1d"` or any of `"15m"`, `"1h"`, `"1d"`, `"7d"`), output column `bucket_start` (timestamp) appended. Buckets are aligned to `1970-01-01T00:00:00Z` (weeks start on Thursday, as a consequence). A null timestamp gives a null bucket.

**Examples.**
- `bucket` with size `1d` aligns `2024-05-17T13:47:29Z` to the start of its bucket `2024-05-17T00:00:00Z` and appends the column `bucket_start`
- `bucket` of a null timestamp gives a null bucket and is written as an empty field


### Requirement 11: String normalization
`normalize` step: param `columns` (dict column → list of operations among `trim`, `lower`, `upper`, `nfc`, `collapse_spaces`), applied in list order to non-null `str` values. `trim` removes leading/trailing spaces, tabs, `\r` and `\n`; `collapse_spaces` replaces every run of those characters by one space; `nfc` is Unicode normalization form C; `lower`/`upper` are Python's Unicode case mappings.

**Examples.**
- `normalize` applies `trim`, `lower` and `collapse_spaces` in list order: `s\na b\nx\n`
- `nfc` composes the decomposed `a` plus combining acute accent and `upper` uppercases it: `s\nÁ\n`


### Requirement 12: Quality checks
`check` step: param `rules`: list of `{"col", "rule": not_null|range|regex|unique, "min", "max", "pattern", "level": "error"|"warn"}`. A row violating an `error` rule is rejected with code `CHECK_<RULE>` (e.g. `CHECK_RANGE`); `warn` violations keep the row and are listed in `RunResult.warnings` (step, source, line, rule). `unique` considers the step's input rows in order; the second and later occurrences violate it. `level` defaults to `"error"`. `regex` must match the whole value (`re.fullmatch`). A null value violates only `not_null` (it never violates `range`, `regex` or `unique`; `unique` ignores nulls). A row with several `error` violations is rejected once, with the code of the first violated rule in `rules` order. In `warnings`, `rule` is the rule name (`not_null`, `range`, `regex`, `unique`), not the `CHECK_*` code.

**Examples.**
- `check` rejects the row with `v = 11` with `CHECK_RANGE` and the row with a null `name` with `CHECK_NOT_NULL`, keeping `id,name,v\n1,a,1\n4,c,3\n`
- a `warn` range violation keeps the row and adds `(step, source, line, rule)` to `warnings`
- a row violating two `error` rules is rejected once with the code of the first rule in list order (`CHECK_RANGE`)


### Requirement 13: Reject threshold
A definition may set `max_reject_ratio` (default 0.05). After the run, if `total rejects / total input data lines` exceeds it, `run` raises `PipelineError` with issue `TOO_MANY_REJECTS`; the error has attributes `result` (the `RunResult` that would have been returned).

**Examples.**
- the default `max_reject_ratio` is `0.05`: `1` rejected rows out of 20 input lines are at the threshold and allowed; 19 rows are written
- one more reject (2 over 20 lines) makes `run` raise `PipelineError` with `TOO_MANY_REJECTS` and an attribute `result`


### Requirement 14: CSV output options
`write_csv` takes `delimiter` (default `,`), `quoting` (`"minimal"` or `"all"`), `decimal_sep`, `date_format` (default `YYYY-MM-DD`; also used for `date` columns), `null` (string for null, default empty). Header uses the same quoting.

**Examples.**
- `write_csv` with `quoting="all"` and `delimiter=";"` quotes the header and every field: `"id";"name"\n"1";"a;b"\n"2";"c"\n`
- `decimal_sep=","`, `null="NULL"` and `delimiter="|"` change the written decimals and nulls: `x|s\n1,50|NULL\n2,000|z\n`


### Requirement 15: Top-N summary
`top` step: params `by` (numeric column), `n` (default 5), `desc` (default true), optional `group` (column: top `n` per group). Ties at the boundary are resolved by input order; rows with a null `by` value and rows outside the top `n` count as `filtered` (`rows_used = rows_out`). Output rows are ordered by rank (within each group; groups in ascending order). `top` emits the selected input rows unchanged (no rank column).

**Examples.**
- `top` with `n=2` resolves ties at the boundary by input order, filters a null `by` value and emits the selected rows unchanged: `g,v\na,1\na,1\n`
- `top` with `group` takes the two largest rows per group, groups in ascending order: `g,v\na,3\na,2\nb,5\nb,4\n`


### Requirement 16: Incremental runs
The constructor takes `state` (a dict-like store the engine reads and updates). A reader with `incremental: {"column": ts_col}` emits only rows with `ts_col > watermark` (the stored maximum of earlier runs for that step) and after the run stores the new maximum. Rows at or below the watermark count as `filtered`. A row whose watermark column is null is not emitted and counts as `filtered`. When `run` raises (any `PipelineError`, including `TOO_MANY_REJECTS`), `state` is left unchanged.

**Examples.**
- a reader with `incremental` emits every row on the first run; the second run over the same file filters all 3 rows and writes an empty file
- a row whose watermark column is null is not emitted, counts as filtered, and the new maximum is stored in `state`
