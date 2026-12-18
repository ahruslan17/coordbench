# Tally: an interpreter for writing pricing and discount rules

Build a Python package `tally` that implements an interpreter for Tally, a small scripting language used for writing pricing and discount rules.
There is no UI, file system or network: sources are strings, and the "file system" for imports is a dict `name → source text`.

## General conventions

- Python 3.11+, standard library only. The package must be importable as `import tally` from the repository root.
- The package exports `Interpreter`, `Diagnostic`, `RunResult`.
- Result objects may be dataclasses or any objects that expose the listed attributes.

## Public API

```python
class Interpreter:
    def __init__(self, files: dict[str, str] | None = None): ...
    def check(self, source: str, filename: str = "main") -> list[Diagnostic]
    def run(self, source: str, inputs: dict | None = None, filename: str = "main") -> RunResult
```

Additional methods (see the requirements):

```python
    def register_host(self, name: str, fn, signature: str) -> None
```

- `Diagnostic` has attributes `code` (str), `message` (str), `file` (str), `line` (int, 1-based), `col` (int, 1-based), `severity` (`"error"` or `"warning"`).
- `RunResult` has attributes `value`, `output` (list of str: the lines printed by `print`, in order), `diagnostics` (list of `Diagnostic`).
- `check` never executes the program. It returns all static diagnostics (see "Static checks").
- `run` first performs the same static checks. If there is any error, the program is not executed: `value` is `None`, `output` is empty and `diagnostics` holds the static diagnostics. Otherwise the program is executed. A runtime error stops execution: `value` is `None`, `output` keeps the lines printed before the error and `diagnostics` holds the static warnings (if any) followed by the runtime error.
- `inputs` may be `None` or empty unless a requirement says otherwise.

## Lexical structure

- Source text is Unicode. Lines are separated by `\n`. Columns count Unicode code points; a tab counts as one column.
- Whitespace (space, tab) separates tokens. A newline ends a statement unless it occurs inside parentheses `( )`, brackets `[ ]` or record braces `{| |}`; `;` also ends a statement. A newline directly before `else` does not end the `if` expression (`}` newline `else {` is allowed).
- Line comments start with `#` and run to the end of the line.
- Identifiers: a letter or `_`, followed by letters, digits or `_` (ASCII only). Keywords cannot be identifiers.
- Integer literals: decimal digits, optionally separated by single `_` between digits (`1_000`). No leading `+`; a leading `-` is the unary operator.
- Keywords: `const`, `if`, `else`, `true`, `false`, `nil`, `fun`, `ret`, `raise`, `attempt`, `rescue`, `import`, `pub`, `assert`.
- Operators and punctuation: `+ - * / % == != < <= > >= = ( ) { } , ;` and, with the requirements below, `[ ]` `{| |}` `. :` `??` `?.`.

## Grammar (core)

```
program     := statement*
statement   := let_stmt | assign_stmt | expr_stmt
let_stmt    := "const" IDENT "=" expr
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
if_expr     := "if" expr block ("else" (if_expr | block))?
block       := "{" statement* "}"
```

The requirements below extend this grammar; each describes its syntax.

- Comparisons do not chain: `a < b < c` is a `SYNTAX` error.
- Operators are left-associative; precedence from low to high: comparison, `+ -`, `* / %`, unary `-`, call. Requirements that add operators state where they fit; the full order is: `or` < `and` < `??` < comparison < `+ -` < `* / %` < unary (`-`, `not`) < postfix (call, index, field access).
- When one construct contains several syntax errors, the error that starts first in the source is reported (e.g. for an unterminated string the error is at its opening quote, even if it also contains an unterminated `${`).
- A block evaluates its statements in order; its value is the value of its last statement if that is an expression statement, otherwise the block has **no value** (see "Values").
- `if` is an expression. Its value is the value of the chosen block; if the condition is false and there is no `else`, the value is "no value".

## Values and printing

- Core types: `Int` (integer), `Bool` (`true`, `false`), and with the requirements below `Str`, `Dec`, `List`, `Rec`, `Nil`, `Date`, `Fn`.
- "No value" is not a value you can store: using it (assigning it, passing it, operating on it) is a runtime error `NO_VALUE`.
- `print(e1, e2, ...)` is a built-in function: it evaluates its arguments left to right and appends one line to `output`: the printed forms joined by one space. `print()` appends an empty line. `print` itself returns "no value".
- Printed form: `Int` in decimal (`-12`), `Bool` as `true`/`false`; `Str` see "Strings"; `Dec` see "Decimal numbers"; `List` see "Lists"; `Rec` see "Records"; `nil`; functions see "Functions"/"Lambdas".
- `RunResult.value` is the value of the last top-level statement if it is an expression statement with a value, otherwise `None`. Conversion to Python: `Int` → `int`, `Bool` → `bool`; `Str` → `str`; `Dec` → `Decimal`; `List` → `list`; `Rec` → `dict`; `Nil` → `None`; `Date` → `datetime.date`.

## Semantics (core)

- `const x = e` declares `x` in the current scope. Declaring a name that is already declared **in the same scope** is a static error `REDECLARED`.
- `x = e` assigns to the nearest enclosing declaration of `x` (assigning to an undeclared name is a static `UNDEFINED`).
- Blocks (`{ ... }`, including `if` branches) open a new scope. An inner declaration may reuse an outer name (see "Closures").
- Arithmetic on `Int` only: `+ - * / %`. `/` is integer division and `%` the remainder, truncating toward zero (`-7 / 2 == -3`, `-7 % 2 == -1`; the remainder has the sign of the dividend). Division or remainder by zero → runtime `DIV_ZERO`.
- `==` and `!=` compare values of the same type (different types → runtime `TYPE_MISMATCH`); `< <= > >=` compare `Int`s and other ordered types defined below.
- The condition of `if` must be a `Bool` (otherwise runtime `TYPE_MISMATCH`) — there is no truthiness: `nil`, `0` or `""` are not conditions.
- Operands of an arithmetic operator must be `Int` (or as extended below) (otherwise runtime `TYPE_MISMATCH`).

## Static checks

`check` (and `run` before executing) reports, in source order (by line, then column):
- `SYNTAX`: the first syntax error only (parsing stops);
- `UNDEFINED`: use of a name that is not declared in any enclosing scope at that point (a name must be declared before its use in the source; functions see names declared before the function);
- `REDECLARED`: see above.
- `IMPORT`, `IMPORT_CYCLE`, see "Imports";
- `DIV_ZERO`, `OVERFLOW` in constant expressions, see "Constant folding checks";
- `SYNTAX` for `ret` outside a function;

## Error codes

Every diagnostic `code` is one of: `SYNTAX`, `UNDEFINED`, `REDECLARED`, `TYPE_MISMATCH`, `DIV_ZERO`, `NO_VALUE`, `INDEX`, `FIELD`, `NIL_ACCESS`, `ARITY`, `ARG`, `IMPORT`, `IMPORT_CYCLE`, `HOST_ERROR`, `ASSERT`, `SHADOWED`, user codes raised by programs, `OVERFLOW`, `STEP_LIMIT`, `DEPTH_LIMIT`, `SIZE_LIMIT`. A diagnostic's position is the position of the first character of the offending token (for a runtime error: the operator, the call's opening parenthesis, or the first token of the failing expression, as stated in each rule; when not stated, the first token of the expression).

**Examples.**
- `const x = 1 + 2 * 3; x` = `7`.
- `const x = if 2 > 1 { 10 } else { 20 }; x` = `10`.
- `const a = 10 / 3; const b = 10 % 3; a * 100 + b` = `301`.


## Global rules

These rules apply to every part of the system, including all requirements below.

1. **Diagnostics are total.** Every problem in any input — syntax, static, runtime, limits, host errors — is reported as a `Diagnostic` with a code from the list and an exact `line:col`. `check`, `run` never raise an exception for any source string or inputs (including empty source, unterminated strings, binary garbage, extremely long lines); Python exceptions never escape and are never shown in messages.
2. **Determinism.** The same call with the same arguments always returns equal results: `value`, `output`, `diagnostics` are identical across runs and across fresh `Interpreter` objects. Records and maps iterate in insertion order; diagnostics are sorted by (line, column) with errors before warnings at the same position; nothing depends on hashing, time or memory addresses.
3. **Integer semantics.** `Int` is a signed 64-bit integer. Any operation whose exact result is outside [−2^63, 2^63 − 1] (`+ - * / %`, unary `-`, `pow`, `abs`) is a runtime error `OVERFLOW` at the operator (so `MIN / -1` overflows, while `MIN % -1` is `0`); there is no wrap-around and no silent conversion to big integers. Integer literals outside the range are a static `OVERFLOW` at the literal.

## Requirements

### Requirement 1: Strings
String literals are written in double quotes. Escapes: `\n`, `\t`, `\"`, `\\`, and `\u{H…}` with 1–6 hex digits (a Unicode code point). Any other escape, an invalid code point, or a missing closing quote is a static `SYNTAX` error at the opening quote. Strings are values of type `Str`. `+` concatenates two `Str`s (an `Int` and a `Str` → `TYPE_MISMATCH`). `==`/`!=` compare strings; `< <= > >=` compare strings by code points. `len(s)` returns the number of code points. `s[i]` (index from 0) returns a one-character string; an index outside `0 ≤ i < len(s)` is a runtime `INDEX` error at `[` (negative indices are never allowed for strings).
Printed form at top level: the raw text; inside a list or record: in double quotes with the escapes `\n \t \" \\`. Python value: `str`.

**Examples.**
- `const s = "héllo"; len(s)` = `5`.
- `"abc"[1]` = `"b"`.
- `"a" + "b" + "c"` = `"abc"`.


### Requirement 2: Decimal numbers
Literals with a dot and digits on both sides (`12.50`) are `Dec` values with exactly the written scale. `+ - *` on two `Dec`s give a `Dec` (scale: max of scales for `+ -`, sum of scales for `*`); `/` on `Dec`s is not allowed (`TYPE_MISMATCH`). In an operation with an `Int` and a `Dec`, the `Int` is converted to a `Dec` with scale 0 first. Comparisons compare numeric values. Printed form: the digits with the value's scale (`3.10`). Python value: `decimal.Decimal`.

**Examples.**
- `const a = 12.50 + 1.5; a` = `Decimal("14.00")`.
- `const b = 2.0 * 3.00; b` = `Decimal("6.000")`.
- `2.25 > 1.5` = `True`.


### Requirement 3: String interpolation
Inside a string literal, `${expr}` inserts the printed form (top-level form) of the expression's value. `$` not followed by `{` is a literal `$`; `\$` is also a literal `$`. The expression may contain any syntax, including nested strings with their own interpolation. An unterminated `${` is a static `SYNTAX` error at the `$`. Diagnostics inside the expression use positions in the original source.

**Examples.**
- `const n = 2; "n=${n + 1}"` = `"n=3"`.
- `"${"x" + "y"}!"` = `"xy!"`.
- `const s = "v"; "${s}-${1 + 1}"` = `"v-2"`.


### Requirement 4: Lists
List literals `[e1, e2, ...]` (`[]` empty). Type `List`. `len(xs)`; indexing `xs[i]` from 0 (negative indices are out of range); out of range → runtime `INDEX` at `[`. Slices `xs[a:b]` with half-open bounds, either bound may be omitted; slice bounds are clamped to the list. `xs + ys` concatenates. `push(xs, v)` returns a new list with `v` appended. Lists are immutable values. Printed form: `[1, 2, "a"]`. `==` compares element-wise. Python value: `list`.

**Examples.**
- `[1, 2, 3]` = `[1, 2, 3]`.
- `len([1, 2, 3])` = `3`.
- `[10, 20, 30, 40][1:3]` = `[20, 30]`.


### Requirement 5: Records
Record literals `{| a: 1, b: "x" |}`; `{| |}` is the empty record (field names are identifiers; a duplicate field → static `REDECLARED` at the second occurrence of the name). Type `Rec`. `r.a` reads a field; a missing field is a runtime `FIELD` error at the field name. `with(r, "a", v)` returns a copy with field `a` set (added at the end if new). Fields keep insertion order. Printed form: `{a: 1, b: "x"}`. `==` is true when both records have the same set of fields with equal values (field order does not matter). Python value: `dict` in field order.

**Examples.**
- `const rec = {| a: 1, b: 2 |}; rec.a` = `1`.
- `with({| a: 1 |}, "a", 9).a` = `9`.
- `const rec = {| a: 1 |}; with(rec, "b", 2).b` = `2`.


### Requirement 6: Nil and optional access
The literal `nil` is the only value of type `Nil`. `a ?? b` evaluates to `a` unless `a` is `nil`, then to `b` (`b` is evaluated only if needed). `??` is right-associative and binds more loosely than comparison and arithmetic and more tightly than `and`/`or`: `nil ?? 1 + 2` is `3`, `a ?? b ?? c` is `a ?? (b ?? c)`. `r?.f` is `nil` if `r` is `nil`, otherwise `r.f`. A plain field access, index or call on `nil` is a runtime `NIL_ACCESS` at the `.`, `[` or `(`. Printed form `nil`; Python value `None`. A block or `if` without value used where a value is needed still raises `NO_VALUE` (it does not become `nil`).

**Examples.**
- `nil ?? 5` = `5`.
- `const x = nil; x ?? 3` = `3`.
- `nil == nil` = `True`.


### Requirement 7: Functions
`fun name(p1, p2 = default) block` declares a function in the current scope (statement). Calls `name(a1, a2)`; named arguments `name(p2 = v)` after positional ones. Wrong arity, unknown parameter name, or a parameter given twice → runtime `ARITY` at the call's `(`. Default values are evaluated at each call, left to right, after the explicit arguments have been bound; a default may refer to parameters listed before it (`p2 = p1 * 2`). `ret expr` returns early (a bare `ret` returns "no value"); `ret` outside a function → static `SYNTAX`. A function's value without `return` is the value of its body block. Recursion is allowed (a function sees its own name). Printed form of a function: `<fn name>`.

**Examples.**
- `fun add(a, b) { a + b }; add(2, 3)` = `5`.
- `fun inc(x, d = 1) { x + d }; inc(4)` = `5`.
- `fun inc(x, d = 1) { x + d }; inc(5, d = 2)` = `7`.


### Requirement 8: Closures
Functions capture variables of enclosing scopes by reference: a function sees later assignments to captured variables, and assignments inside the function change the captured variable. A declaration that shadows a name declared in an enclosing scope (including function parameters and top-level names) is a static `SHADOWED` error at the new name.

**Examples.**
- `const x = 1; fun read() { x }; x = 2; read()` = `2`.
- `const x = 1; fun bump() { x = x + 1 }; bump(); bump(); x` = `3`.


### Requirement 9: Exceptions
`raise code_string` raises a user error with that code (a `Str`, must match `[A-Z][A-Z0-9_]*`, otherwise runtime `TYPE_MISMATCH`). `attempt block rescue name block` evaluates the first block; if it raises a user error or a runtime error with any code except the resource-limit codes, the error is bound to `name` as a record `{| code: Str, line: Int, col: Int |}` and the second block runs. An uncaught error ends the run with a diagnostic whose code is the error code and whose message lists the call stack, innermost first, as `name@line:col` frames, where `line:col` is the position of the call's `(` in the caller (for the innermost frame: the position of the error) and the top-level frame is named `main`; every outer frame (including `main`) gives the position of the `(` of the call it made; e.g. `f@3:5 <- g@7:12 <- main@9:2` (frames joined by ` <- `). `attempt … rescue …` is an expression: its value is the value of the block that ran last.

**Examples.**
- `attempt { raise "E" } rescue e { e.code }` = `"E"`.
- `const code = attempt { raise "E" } rescue e { e.code }; code` = `"E"`.
- `const z = 0; attempt { 10 / z } rescue e { e.code }` = `"DIV_ZERO"`.


### Requirement 10: Math functions
`min(a, b)`, `max(a, b)`, `abs(a)`, `pow(a, b)` (`b ≥ 0`, else runtime `ARG`), `round(d, n)` for `Dec` with `n ≥ 0` decimal places using round-half-even; the result is a `Dec` with exactly `n` decimal places. `min/max/abs` work on numbers of the same type. Runtime errors of these functions (`ARG`, `OVERFLOW`, `TYPE_MISMATCH`) are reported at the function name.

**Examples.**
- `min(3, 5)` = `3`.
- `pow(2, 10)` = `1024`.
- `round(2.345, 2)` = `Decimal("2.34")`.


### Requirement 11: Dates
Date literals `@2024-03-01` (static `SYNTAX` for an invalid date). Type `Date`. `add_days(d, n)`, `diff_days(a, b)` (`a - b` in days), `weekday(d)` (1 = Monday … 7 = Sunday), comparisons. Printed form `2024-03-01`; Python value `datetime.date`.

**Examples.**
- `@2024-03-01` = `datetime(2024, 3, 1).date()`.
- `add_days(@2024-02-28, 2)` = `datetime(2024, 3, 1).date()`.
- `weekday(@2024-03-01)` = `5`.


### Requirement 12: Imports
`import "name"` loads module `name` from the `files` given to the constructor and binds its exported names (see "Visibility" or, if absent, all top-level declarations) in the current scope. A module runs once per run, at its first import; later imports reuse it. Unknown module → static `IMPORT` at the string. An import cycle → static `IMPORT_CYCLE` at the `import` keyword of the import that closes the cycle. Diagnostics inside a module carry that module's name in `file`.

**Examples.**
- `import "lib"; answer + two` = `42`.
- `import "lib"; import "lib"; 1` = `1`.
- `import "nope"` reports `['IMPORT']` on check.


### Requirement 13: Visibility
Top-level declarations prefixed with `pub` are exported; others are private to the module. Accessing a private name of a module (`import`ed names only include exported ones) → static `UNDEFINED`.

**Examples.**
- `import "mod"; shown` = `7`.
- `import "mod"; hidden` reports `"UNDEFINED"`.


### Requirement 14: Constant folding checks
`check` evaluates constant sub-expressions (made only of literals and operators) and reports `DIV_ZERO` and `OVERFLOW` statically, at the operator, when such an expression would always fail.

**Examples.**
- `1 / 0` reports `['DIV_ZERO']` on check.
- `9223372036854775807 + 1` reports `['OVERFLOW']` on check.
- `const z = 0; 10 / z` reports no error on check.


### Requirement 15: Host functions
`register_host(name, fn, signature)` makes a Python function callable from programs. `signature` is a string like `"(Int, Str) -> Bool"` using the language's type names. Arguments are converted to Python values and the result back; a call with wrong argument types or count → runtime `ARITY` / `TYPE_MISMATCH` at the call's `(`; a result of the wrong type or any exception raised by `fn` → runtime `HOST_ERROR` at the call's `(` (the exception is not propagated). Host calls are not traced.

**Examples.**
- `double(21)` calls the host function and converts its result back to an `Int`.
- `double(1, 2)` has the wrong number of arguments, an `ARITY` error at the call's `(`.
- An exception inside the host function becomes `HOST_ERROR` at the call's `(`.


### Requirement 16: Assertions
`assert cond, "message"` checks a `Bool` condition (a non-`Bool` condition → runtime `TYPE_MISMATCH` at `assert`). A failed assertion records a diagnostic `ASSERT` whose `message` is exactly the given message (no stack frames), at `assert`; execution continues with the next statement.

**Examples.**
- `assert 1 < 2, "ok"` returns no value.
- `assert false, "boom"` reports `['ASSERT']`.
- `assert 1, "m"` reports `['TYPE_MISMATCH']`.
