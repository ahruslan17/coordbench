<!--
Spec templates for domain D2 (mini-language interpreter). Rendering rules: see domains/d1_rental/spec_templates.md.
Program snippets in this file use canonical keywords; render_spec maps them with the sampled keyword table
({{kw_*}} placeholders are used in prose).
-->

@@ CORE
# {{lang_name}}: an interpreter for {{wrapper_purpose}}

Build a Python package `{{pkg}}` that implements an interpreter for {{lang_name}}, a small scripting language used for {{wrapper_purpose}}.
There is no UI, file system or network: sources are strings, and the "file system" for imports is a dict `name → source text`.

## General conventions

- Python 3.11+, standard library only. The package must be importable as `import {{pkg}}` from the repository root.
- The package exports `Interpreter`, `Diagnostic`, `RunResult`.
- Result objects may be dataclasses or any objects that expose the listed attributes.

## Public API

```python
class Interpreter:
    def __init__(self, files: dict[str, str] | None = None): ...
    def check(self, source: str, filename: str = "main") -> list[Diagnostic]
    def run(self, source: str, inputs: dict | None = None, filename: str = "main") -> RunResult
```

{{api_extra}}

- `Diagnostic` has attributes `code` (str), `message` (str), `file` (str), `line` (int, 1-based), `col` (int, 1-based), `severity` (`"error"` or `"warning"`).
- `RunResult` has attributes `value`, `output` (list of str: the lines printed by `print`, in order), `diagnostics` (list of `Diagnostic`){{runresult_extra}}.
- `check` never executes the program. It returns all static diagnostics (see "Static checks").
- `run` first performs the same static checks. If there is any error, the program is not executed: `value` is `None`, `output` is empty and `diagnostics` holds the static diagnostics. Otherwise the program is executed. A runtime error stops execution: `value` is `None`, `output` keeps the lines printed before the error and `diagnostics` holds the static warnings (if any) followed by the runtime error.
- `inputs` may be `None` or empty unless a requirement says otherwise.

## Lexical structure

- Source text is Unicode. Lines are separated by `\n`. Columns count Unicode code points; a tab counts as one column.
- Whitespace (space, tab) separates tokens. A newline ends a statement unless it occurs inside parentheses `( )`, brackets `[ ]` or record braces `{| |}`; `;` also ends a statement. A newline directly before `{{kw_else}}` does not end the `{{kw_if}}` expression (`}` newline `{{kw_else}} {` is allowed).
- Line comments start with `#` and run to the end of the line.
- Identifiers: a letter or `_`, followed by letters, digits or `_` (ASCII only). Keywords cannot be identifiers.
- Integer literals: decimal digits, optionally separated by single `_` between digits (`1_000`). No leading `+`; a leading `-` is the unary operator.
- Keywords: {{keyword_list}}.
- Operators and punctuation: `+ - * / % == != < <= > >= = ( ) { } , ;`{{operators_extra}}.

## Grammar (core)

```
program     := statement*
statement   := let_stmt | assign_stmt | expr_stmt
let_stmt    := "{{kw_let}}" IDENT "=" expr
assign_stmt := IDENT "=" expr
expr_stmt   := expr
expr        := comparison
comparison  := additive (("==" | "!=" | "<" | "<=" | ">" | ">=") additive)?
additive    := term (("+" | "-") term)*
term        := unary (("*" | "/" | "%") unary)*
unary       := "-" unary | postfix
postfix     := primary call_args*
call_args   := "(" (expr ("," expr)*)? ")"
primary     := INT | "true" | "false" | IDENT | "(" expr ")" | if_expr | block
if_expr     := "{{kw_if}}" expr block ("{{kw_else}}" (if_expr | block))?
block       := "{" statement* "}"
```
{{grammar_extra}}

- Comparisons do not chain: `a < b < c` is a `SYNTAX` error.
- Operators are left-associative; precedence from low to high: comparison, `+ -`, `* / %`, unary `-`, call. Requirements that add operators state where they fit; the full order is: `or` < `and` < `??` < comparison < `+ -` < `* / %` < unary (`-`, `not`) < postfix (call, index, field access).
- When one construct contains several syntax errors, the error that starts first in the source is reported (e.g. for an unterminated string the error is at its opening quote, even if it also contains an unterminated `${`).
- A block evaluates its statements in order; its value is the value of its last statement if that is an expression statement, otherwise the block has **no value** (see "Values").
- `if` is an expression. Its value is the value of the chosen block; if the condition is false and there is no `else`, the value is "no value".

## Values and printing

- Core types: `Int` (integer), `Bool` (`true`, `false`){{types_extra}}.
- "No value" is not a value you can store: using it (assigning it, passing it, operating on it) is a runtime error `NO_VALUE`.
- `print(e1, e2, ...)` is a built-in function: it evaluates its arguments left to right and appends one line to `output`: the printed forms joined by one space. `print()` appends an empty line. `print` itself returns "no value".
- Printed form: `Int` in decimal (`-12`), `Bool` as `true`/`false`{{print_extra}}.
- `RunResult.value` is the value of the last top-level statement if it is an expression statement with a value, otherwise `None`. Conversion to Python: `Int` → `int`, `Bool` → `bool`{{pyvalue_extra}}.

## Semantics (core)

- `{{kw_let}} x = e` declares `x` in the current scope. Declaring a name that is already declared **in the same scope** is a static error `REDECLARED`.
- `x = e` assigns to the nearest enclosing declaration of `x`{{assign_extra}}.
- Blocks (`{ ... }`, including `if` branches) open a new scope. An inner declaration may reuse an outer name{{shadow_note}}.
- Arithmetic on `Int` only: `+ - * / %`. `/` is integer division and `%` the remainder, {{div_rule_text}}. Division or remainder by zero → runtime `DIV_ZERO`.
- `==` and `!=` compare values of the same type (different types → runtime `TYPE_MISMATCH`); `< <= > >=` compare `Int`s{{compare_extra}}.
- The condition of `if` must be a `Bool` (otherwise runtime `TYPE_MISMATCH`){{truthiness_note}}.
- Operands of an arithmetic operator must be `Int`{{arith_extra}} (otherwise runtime `TYPE_MISMATCH`).

## Static checks

`check` (and `run` before executing) reports, in source order (by line, then column):
- `SYNTAX`: the first syntax error only (parsing stops){{syntax_recovery_note}};
- `UNDEFINED`: use of a name that is not declared in any enclosing scope at that point (a name must be declared before its use in the source; functions see names declared before the function);
- `REDECLARED`: see above.
{{static_extra}}

## Error codes

Every diagnostic `code` is one of: {{error_codes}}. A diagnostic's position is the position of the first character of the offending token (for a runtime error: the operator, the call's opening parenthesis, or the first token of the failing expression, as stated in each rule; when not stated, the first token of the expression).

@@ G1
**Diagnostics are total.** Every problem in any input — syntax, static, runtime, limits, host errors — is reported as a `Diagnostic` with a code from the list and an exact `line:col`. `check`, `run`{{g1_extra}} never raise an exception for any source string or inputs (including empty source, unterminated strings, binary garbage, extremely long lines); Python exceptions never escape and are never shown in messages.

@@ G2
**Determinism.** The same call with the same arguments always returns equal results: `value`, `output`, `diagnostics`{{g2_extra}} are identical across runs and across fresh `Interpreter` objects. Records and maps iterate in insertion order; diagnostics are sorted by (line, column) with errors before warnings at the same position; nothing depends on hashing, time or memory addresses.

@@ G3
**Integer semantics.** `Int` is a signed 64-bit integer. Any operation whose exact result is outside [−2^63, 2^63 − 1] (`+ - * / %`, unary `-`{{g3_extra}}) is a runtime error `OVERFLOW` at the operator (so `MIN / -1` overflows, while `MIN % -1` is `0`); there is no wrap-around and no silent conversion to big integers. Integer literals outside the range are a static `OVERFLOW` at the literal.

@@ G4
**Evaluation order.** Everything is evaluated strictly left to right: operands of binary operators, call arguments, elements of literals, and statements. Side effects (printed lines{{g4_extra}}) appear exactly in that order, and a runtime error in an operand prevents the evaluation of everything to its right.

@@ G5
**Resource limits.** A run executes at most {{step_limit}} evaluation steps (one step = one evaluated expression node or executed statement), at most {{depth_limit}} nested function calls{{g5_extra}}. Exceeding a limit stops the run with `STEP_LIMIT`{{g5_codes}} at the expression being evaluated; the run never hangs and never fails with a Python `RecursionError`, however deep the nesting in the source.

@@ R01
### Strings
String literals are written in double quotes. Escapes: `\n`, `\t`, `\"`, `\\`, and `\u{H…}` with 1–6 hex digits (a Unicode code point). Any other escape, an invalid code point, or a missing closing quote is a static `SYNTAX` error at the opening quote. Strings are values of type `Str`. `+` concatenates two `Str`s (an `Int` and a `Str` → `TYPE_MISMATCH`). `==`/`!=` compare strings; `< <= > >=` compare strings by code points. `len(s)` returns the number of code points. `s[i]` (index from 0) returns a one-character string; an index outside `0 ≤ i < len(s)` is a runtime `INDEX` error at `[` (negative indices are never allowed for strings).
Printed form at top level: the raw text; inside a list or record: in double quotes with the escapes `\n \t \" \\`. Python value: `str`.

@@ R02
### Decimal numbers
Literals with a dot and digits on both sides (`12.50`) are `Dec` values with exactly the written scale. `+ - *` on two `Dec`s give a `Dec` (scale: max of scales for `+ -`, sum of scales for `*`); `/` on `Dec`s is not allowed (`TYPE_MISMATCH`). {{mix_rule_text}} Comparisons compare numeric values. Printed form: the digits with the value's scale (`3.10`). Python value: `decimal.Decimal`.

@@ R03
### Block comments
`/* ... */` comments may span lines. {{nested_comments_text}} An unterminated block comment is a static `SYNTAX` error at its `/*`.

@@ R04
### String interpolation
Inside a string literal, `${expr}` inserts the printed form (top-level form) of the expression's value. `$` not followed by `{` is a literal `$`; `\$` is also a literal `$`. The expression may contain any syntax, including nested strings with their own interpolation. An unterminated `${` is a static `SYNTAX` error at the `$`. Diagnostics inside the expression use positions in the original source.

@@ R05
### Logical operators
`and`, `or` (binary, lowest precedence, `and` binds tighter than `or`) and `not` (unary, same precedence as unary `-`). Operands must be `Bool` (runtime `TYPE_MISMATCH`). `and`/`or` short-circuit: the right operand is not evaluated when the left decides the result.

@@ R06
### Lists
List literals `[e1, e2, ...]` (`[]` empty). Type `List`. `len(xs)`; indexing `xs[i]` from 0{{neg_index_text}}; out of range → runtime `INDEX` at `[`. Slices `xs[a:b]` with half-open bounds, either bound may be omitted; slice bounds are clamped to the list. `xs + ys` concatenates. `push(xs, v)` returns a new list with `v` appended. Lists are immutable values. Printed form: `[1, 2, "a"]`. `==` compares element-wise. Python value: `list`.

@@ R07
### Records
Record literals `{| a: 1, b: "x" |}`; `{| |}` is the empty record (field names are identifiers; a duplicate field → static `REDECLARED` at the second occurrence of the name). Type `Rec`. `r.a` reads a field; a missing field is a runtime `FIELD` error at the field name. `with(r, "a", v)` returns a copy with field `a` set (added at the end if new). Fields keep insertion order. Printed form: `{a: 1, b: "x"}`. `==` is true when both records have the same set of fields with equal values (field order does not matter). Python value: `dict` in field order.

@@ R08
### Nil and optional access
The literal `nil` is the only value of type `Nil`. `a ?? b` evaluates to `a` unless `a` is `nil`, then to `b` (`b` is evaluated only if needed). `??` is right-associative and binds more loosely than comparison and arithmetic and more tightly than `and`/`or`: `nil ?? 1 + 2` is `3`, `a ?? b ?? c` is `a ?? (b ?? c)`. `r?.f` is `nil` if `r` is `nil`, otherwise `r.f`. A plain field access, index or call on `nil` is a runtime `NIL_ACCESS` at the `.`, `[` or `(`. Printed form `nil`; Python value `None`. A block or `if` without value used where a value is needed still raises `NO_VALUE` (it does not become `nil`).

@@ R09
### Static types
Declarations may carry a type: `{{kw_let}} x: Int = e`. Type names: `Int`, `Bool`{{type_names_extra}}. Annotations are allowed on `{{kw_var}}` declarations too, and `List`/`Rec` may be written without type arguments (any element type). `check` infers types of expressions where possible and reports `TYPE_MISMATCH` (static; at the operator for an operator applied to wrong types, otherwise at the start of the offending expression) when a declared type and the inferred type of the initializer or an assigned value differ, when an operator is applied to statically known wrong types, or when an `if` condition is statically not `Bool`. An expression whose type cannot be inferred statically is not reported statically (it is still checked at run time).

@@ R10
### Generic collection types
Type annotations may use `List[T]` and `Map[K, V]`-style generic arguments for lists and records: `List[Int]`, `List[List[Str]]`, `Rec[Int]` (a record whose fields are all of type `T`). A list literal is `List[T]` if all elements have type `T` (an empty literal fits any `List[T]`); mixing element types where a `List[T]` is declared is a static `TYPE_MISMATCH` at the first offending element.

@@ R11
### Loops
`{{kw_while}} cond block` and `{{kw_for}} x {{kw_in}} expr block` (iterates a list's elements{{for_extra}}). `{{kw_break}}` and `{{kw_continue}}` affect the innermost loop; outside a loop they are a static `SYNTAX` error. A loop is a statement with no value. The loop variable of `{{kw_for}}` is a fresh variable in each iteration.

@@ R12
### Pattern matching
`{{kw_match}} expr { pattern => expr_or_block, ... }` (arms separated by commas or newlines). Patterns: literals, `_`, identifiers (bind the value){{match_patterns_extra}}. Arms are tried top to bottom; the first match wins; the value is the arm's value; bindings are visible only in their arm. No matching arm → runtime `NO_MATCH` at `{{kw_match}}`. Record patterns `{| a: p, ... |}` match records that have at least the listed fields (extra fields are allowed). A `{{kw_match}}` whose **last** arm is not a catch-all (`_` or a bare identifier), unless it has both `true` and `false` literal arms, is reported statically as `NON_EXHAUSTIVE` with severity `"{{match_severity}}"` at `{{kw_match}}`.

@@ R13
### Functions
`{{kw_fn}} name(p1, p2 = default) block` declares a function in the current scope (statement). Calls `name(a1, a2)`; named arguments `name(p2 = v)` after positional ones. Wrong arity, unknown parameter name, or a parameter given twice → runtime `ARITY` at the call's `(`. Default values are evaluated at each call, left to right, after the explicit arguments have been bound; a default may refer to parameters listed before it (`p2 = p1 * 2`). `{{kw_return}} expr` returns early (a bare `{{kw_return}}` returns "no value"); `{{kw_return}}` outside a function → static `SYNTAX`. A function's value without `return` is the value of its body block. Recursion is allowed (a function sees its own name). Printed form of a function: `<fn name>`.

@@ R14
### Closures
Functions capture variables of enclosing scopes by reference: a function sees later assignments to captured variables, and assignments inside the function change the captured variable. {{shadowing_text}}

@@ R15
### Lambdas and higher-order functions
Lambda expressions `|x, y| expr` create anonymous functions (printed form `<fn>`). Functions are values: they can be stored, passed and returned. Standard functions: `map(xs, f)`, `filter(xs, f)`, `reduce(xs, f, init)` (left fold).

@@ R16
### Exceptions
`{{kw_raise}} code_string` raises a user error with that code (a `Str`, must match `[A-Z][A-Z0-9_]*`, otherwise runtime `TYPE_MISMATCH`). `{{kw_try}} block {{kw_catch}} name block` evaluates the first block; if it raises a user error or a runtime error with any code except the resource-limit codes, the error is bound to `name` as a record `{| code: Str, line: Int, col: Int |}` and the second block runs. An uncaught error ends the run with a diagnostic whose code is the error code and whose message lists the call stack, innermost first, as `name@line:col` frames, where `line:col` is the position of the call's `(` in the caller (for the innermost frame: the position of the error) and the top-level frame is named `main`; every outer frame (including `main`) gives the position of the `(` of the call it made; e.g. `f@3:5 <- g@7:12 <- main@9:2` (frames joined by ` <- `). `{{kw_try}} … {{kw_catch}} …` is an expression: its value is the value of the block that ran last.

@@ R17
### Immutability
`{{kw_let}}` declarations are immutable: assigning to them is a static `IMMUTABLE` error at the assignment target. `{{kw_var}} x = e` declares a mutable variable.

@@ R18
### String functions
`upper(s)`, `lower(s)` (Unicode-aware), `trim(s)` (removes leading/trailing spaces, tabs and newlines), `split(s, sep)` (sep non-empty, else runtime `ARG`; empty fields are kept: `split("", ",") == [""]`, `split("a,,b", ",") == ["a", "", "b"]`), `join(xs, sep)`, `replace(s, old, new)` (all non-overlapping occurrences, left to right; `old` non-empty). Wrong argument types → `TYPE_MISMATCH`.

@@ R19
### Math functions
`min(a, b)`, `max(a, b)`, `abs(a)`, `pow(a, b)` (`b ≥ 0`, else runtime `ARG`), `round(d, n)` for `Dec` with `n ≥ 0` decimal places using {{round_rule_text}}; the result is a `Dec` with exactly `n` decimal places. `min/max/abs` work on numbers of the same type. Runtime errors of these functions (`ARG`, `OVERFLOW`, `TYPE_MISMATCH`) are reported at the function name.

@@ R20
### Dates
Date literals `@2024-03-01` (static `SYNTAX` for an invalid date). Type `Date`. `add_days(d, n)`, `diff_days(a, b)` (`a - b` in days), `weekday(d)` (1 = Monday … 7 = Sunday), comparisons. Printed form `2024-03-01`; Python value `datetime.date`.

@@ R21
### Number formatting
`fmt(x, places)` formats an `Int` or `Dec` with exactly `places` decimals (rounding {{round_rule_text}}) and groups thousands with `{{thousands_sep}}` (`fmt(1234567, 2)` → `"1{{thousands_sep}}234{{thousands_sep}}567.00"`). Negative numbers get a leading `-`.

@@ R22
### Sorting
`sort(xs)` sorts numbers, strings (by code points) or dates ascending; `sort(xs, key)` sorts by `key(x)`. Sorting is stable. `Int` and `Dec` elements compare numerically with each other; any other mix → runtime `TYPE_MISMATCH` at the name `sort`.

@@ R23
### Imports
`{{kw_import}} "name"` loads module `name` from the `files` given to the constructor and binds its exported names (see "Visibility" or, if absent, all top-level declarations) in the current scope. A module runs once per run, at its first import; later imports reuse it. Unknown module → static `IMPORT` at the string. An import cycle → static `IMPORT_CYCLE` at the `{{kw_import}}` keyword of the import that closes the cycle. Diagnostics inside a module carry that module's name in `file`.

@@ R24
### Visibility
Top-level declarations prefixed with `{{kw_pub}}` are exported; others are private to the module. Accessing a private name of a module (`{{kw_import}}`ed names only include exported ones) → static `UNDEFINED`.

@@ R25
### Formatter
`format_source(source)` returns the program in canonical form: one statement per line, 4-space indentation inside blocks, an opening `{` at the end of the line that starts the construct and the closing `}` on its own line (`} {{kw_else}} {` stays on one line), `;` separators replaced by newlines, single spaces around binary operators and after commas, no other blank lines than those (at most one) present in the source, no trailing spaces, comments kept at their statements, one trailing newline. Formatting is idempotent: `format_source(format_source(s)) == format_source(s)`, and the formatted program behaves exactly like the original. A source with a syntax error is returned unchanged.

@@ R26
### Error recovery
After a syntax error the parser skips to the next statement boundary and continues, so `check` reports up to {{max_errors}} `SYNTAX` errors (the rest are dropped), each at its own position.

@@ R27
### Warnings
`check` and `run` report warnings (severity `"warning"`): `UNUSED_VAR` for a declared variable that is never read (at the name in its declaration; names starting with `_` are exempt), `UNREACHABLE` for the first statement after `{{kw_return}}`, `{{kw_break}}` or `{{kw_continue}}` in the same block. Warnings do not prevent the run.

@@ R28
### Tracing
`run(..., trace=True)` records `RunResult.trace`: a list of strings, one per function call `"call name(arg1, arg2)"` and per return `"return name -> value"`, using printed forms, in execution order. Only user-defined functions and lambdas are traced (built-ins are not); a lambda is named `<fn>` (also in error stack frames); a call that returns no value is traced as `"return name"`; a call ended by an error has no return line. Without `trace=True`, `trace` is an empty list.

@@ R29
### Constant folding checks
`check` evaluates constant sub-expressions (made only of literals and operators) and reports `DIV_ZERO` and `OVERFLOW` statically, at the operator, when such an expression would always fail.

@@ R30
### Host functions
`register_host(name, fn, signature)` makes a Python function callable from programs. `signature` is a string like `"(Int, Str) -> Bool"` using the language's type names. Arguments are converted to Python values and the result back; a call with wrong argument types or count → runtime `ARITY` / `TYPE_MISMATCH` at the call's `(`; a result of the wrong type or any exception raised by `fn` → runtime `HOST_ERROR` at the call's `(` (the exception is not propagated). Host calls are not traced.

@@ R31
### Inputs
`run(source, inputs={...})` makes each input available as a read-only global constant. Allowed Python types: `int`, `bool`{{inputs_types_extra}}; anything else → `Diagnostic` `INPUT` (file `"<inputs>"`, line 1, col 1) and the program is not run. Assigning to an input → static `IMMUTABLE`.

@@ R32
### Assertions
`{{kw_assert}} cond, "message"` checks a `Bool` condition (a non-`Bool` condition → runtime `TYPE_MISMATCH` at `{{kw_assert}}`). A failed assertion records a diagnostic `ASSERT` whose `message` is exactly the given message (no stack frames), at `{{kw_assert}}`; {{assert_mode_text}}
