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
- Keywords: `let`, `if`, `else`, `true`, `false`, `and`, `or`, `not`, `nil`, `while`, `for`, `in`, `break`, `continue`, `match`, `fun`, `return`, `raise`, `attempt`, `rescue`, `var`, `use`, `export`.
- Operators and punctuation: `+ - * / % == != < <= > >= = ( ) { } , ;` and, with the requirements below, `[ ]` `{| |}` `. :` `??` `?.` `=>` `|` `: (type annotations)`.

## Grammar (core)

```
program     := statement*
statement   := let_stmt | assign_stmt | expr_stmt
let_stmt    := "let" IDENT "=" expr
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

- Core types: `Int` (integer), `Bool` (`true`, `false`), and with the requirements below `Str`, `Dec`, `List`, `Rec`, `Nil`, `Fn`.
- "No value" is not a value you can store: using it (assigning it, passing it, operating on it) is a runtime error `NO_VALUE`.
- `print(e1, e2, ...)` is a built-in function: it evaluates its arguments left to right and appends one line to `output`: the printed forms joined by one space. `print()` appends an empty line. `print` itself returns "no value".
- Printed form: `Int` in decimal (`-12`), `Bool` as `true`/`false`; `Str` see "Strings"; `Dec` see "Decimal numbers"; `List` see "Lists"; `Rec` see "Records"; `nil`; functions see "Functions"/"Lambdas".
- `RunResult.value` is the value of the last top-level statement if it is an expression statement with a value, otherwise `None`. Conversion to Python: `Int` → `int`, `Bool` → `bool`; `Str` → `str`; `Dec` → `Decimal`; `List` → `list`; `Rec` → `dict`; `Nil` → `None`.

## Semantics (core)

- `let x = e` declares `x` in the current scope. Declaring a name that is already declared **in the same scope** is a static error `REDECLARED`.
- `x = e` assigns to the nearest enclosing declaration of `x` (assigning to an undeclared name is a static `UNDEFINED`).
- Blocks (`{ ... }`, including `if` branches) open a new scope. An inner declaration may reuse an outer name (see "Closures").
- Arithmetic on `Int` only: `+ - * / %`. `/` is integer division and `%` the remainder, rounding toward negative infinity (`-7 / 2 == -4`, `-7 % 2 == 1`; the remainder has the sign of the divisor). Division or remainder by zero → runtime `DIV_ZERO`.
- `==` and `!=` compare values of the same type (different types → runtime `TYPE_MISMATCH`); `< <= > >=` compare `Int`s and other ordered types defined below.
- The condition of `if` must be a `Bool` (otherwise runtime `TYPE_MISMATCH`) — there is no truthiness: `nil`, `0` or `""` are not conditions.
- Operands of an arithmetic operator must be `Int` (or as extended below) (otherwise runtime `TYPE_MISMATCH`).

## Static checks

`check` (and `run` before executing) reports, in source order (by line, then column):
- `SYNTAX`: the first syntax error only (parsing stops) — see "Error recovery";
- `UNDEFINED`: use of a name that is not declared in any enclosing scope at that point (a name must be declared before its use in the source; functions see names declared before the function);
- `REDECLARED`: see above.
- `TYPE_MISMATCH` (static), see "Static types";
- `IMMUTABLE`, see "Immutability";
- `IMPORT`, `IMPORT_CYCLE`, see "Imports";
- `NON_EXHAUSTIVE`, see "Pattern matching";
- warnings, see "Warnings";
- `SYNTAX` for `break`/`continue` outside a loop;
- `SYNTAX` for `return` outside a function;

## Error codes

Every diagnostic `code` is one of: `SYNTAX`, `UNDEFINED`, `REDECLARED`, `TYPE_MISMATCH`, `DIV_ZERO`, `NO_VALUE`, `INDEX`, `FIELD`, `NIL_ACCESS`, `NO_MATCH`, `NON_EXHAUSTIVE`, `ARITY`, `IMMUTABLE`, `ARG`, `IMPORT`, `IMPORT_CYCLE`, `UNUSED_VAR`, `UNREACHABLE`, `HOST_ERROR`, `INPUT`, user codes raised by programs, `OVERFLOW`, `STEP_LIMIT`, `DEPTH_LIMIT`, `SIZE_LIMIT`. A diagnostic's position is the position of the first character of the offending token (for a runtime error: the operator, the call's opening parenthesis, or the first token of the failing expression, as stated in each rule; when not stated, the first token of the expression).

**Examples.**
- `let x = 1 + 2 * 3; x` = `7`.
- `let x = if 2 > 1 { 10 } else { 20 }; x` = `10`.
- `let a = 10 / 3; let b = 10 % 3; a * 100 + b` = `301`.


## Global rules

These rules apply to every part of the system, including all requirements below.

1. **Diagnostics are total.** Every problem in any input — syntax, static, runtime, limits, host errors — is reported as a `Diagnostic` with a code from the list and an exact `line:col`. `check`, `run` never raise an exception for any source string or inputs (including empty source, unterminated strings, binary garbage, extremely long lines); Python exceptions never escape and are never shown in messages.
2. **Integer semantics.** `Int` is a signed 64-bit integer. Any operation whose exact result is outside [−2^63, 2^63 − 1] (`+ - * / %`, unary `-`) is a runtime error `OVERFLOW` at the operator (so `MIN / -1` overflows, while `MIN % -1` is `0`); there is no wrap-around and no silent conversion to big integers. Integer literals outside the range are a static `OVERFLOW` at the literal.
3. **Evaluation order.** Everything is evaluated strictly left to right: operands of binary operators, call arguments, elements of literals, and statements. Side effects (printed lines, host calls) appear exactly in that order, and a runtime error in an operand prevents the evaluation of everything to its right.

## Requirements

### Requirement 1: Strings
String literals are written in double quotes. Escapes: `\n`, `\t`, `\"`, `\\`, and `\u{H…}` with 1–6 hex digits (a Unicode code point). Any other escape, an invalid code point, or a missing closing quote is a static `SYNTAX` error at the opening quote. Strings are values of type `Str`. `+` concatenates two `Str`s (an `Int` and a `Str` → `TYPE_MISMATCH`). `==`/`!=` compare strings; `< <= > >=` compare strings by code points. `len(s)` returns the number of code points. `s[i]` (index from 0) returns a one-character string; an index outside `0 ≤ i < len(s)` is a runtime `INDEX` error at `[` (negative indices are never allowed for strings).
Printed form at top level: the raw text; inside a list or record: in double quotes with the escapes `\n \t \" \\`. Python value: `str`.

**Examples.**
- `let s = "héllo"; len(s)` = `5`.
- `"abc"[1]` = `"b"`.
- `"a" + "b" + "c"` = `"abc"`.


### Requirement 2: Decimal numbers
Literals with a dot and digits on both sides (`12.50`) are `Dec` values with exactly the written scale. `+ - *` on two `Dec`s give a `Dec` (scale: max of scales for `+ -`, sum of scales for `*`); `/` on `Dec`s is not allowed (`TYPE_MISMATCH`). Mixing `Int` and `Dec` in an operation is a runtime `TYPE_MISMATCH`. Comparisons compare numeric values. Printed form: the digits with the value's scale (`3.10`). Python value: `decimal.Decimal`.

**Examples.**
- `let a = 12.50 + 1.5; a` = `Decimal("14.00")`.
- `let b = 2.0 * 3.00; b` = `Decimal("6.000")`.
- `2.25 > 1.5` = `True`.


### Requirement 3: Block comments
`/* ... */` comments may span lines. Block comments nest: `/* a /* b */ c */` is one comment. An unterminated block comment is a static `SYNTAX` error at its `/*`.

**Examples.**
- `let x = 1 /* inline */ + 2; x` = `3`.
- `/* first;    second */; let y = 5; y` = `5`.


### Requirement 4: Logical operators
`and`, `or` (binary, lowest precedence, `and` binds tighter than `or`) and `not` (unary, same precedence as unary `-`). Operands must be `Bool` (runtime `TYPE_MISMATCH`). `and`/`or` short-circuit: the right operand is not evaluated when the left decides the result.

**Examples.**
- `true and false` = `False`.
- `true or false` = `True`.
- `not false` = `True`.


### Requirement 5: Lists
List literals `[e1, e2, ...]` (`[]` empty). Type `List`. `len(xs)`; indexing `xs[i]` from 0 (negative indices count from the end: `xs[-1]` is the last element); out of range → runtime `INDEX` at `[`. Slices `xs[a:b]` with half-open bounds, either bound may be omitted; slice bounds are clamped to the list. `xs + ys` concatenates. `push(xs, v)` returns a new list with `v` appended. Lists are immutable values. Printed form: `[1, 2, "a"]`. `==` compares element-wise. Python value: `list`.

**Examples.**
- `[1, 2, 3]` = `[1, 2, 3]`.
- `len([1, 2, 3])` = `3`.
- `[10, 20, 30, 40][1:3]` = `[20, 30]`.


### Requirement 6: Records
Record literals `{| a: 1, b: "x" |}`; `{| |}` is the empty record (field names are identifiers; a duplicate field → static `REDECLARED` at the second occurrence of the name). Type `Rec`. `r.a` reads a field; a missing field is a runtime `FIELD` error at the field name. `with(r, "a", v)` returns a copy with field `a` set (added at the end if new). Fields keep insertion order. Printed form: `{a: 1, b: "x"}`. `==` is true when both records have the same set of fields with equal values (field order does not matter). Python value: `dict` in field order.

**Examples.**
- `let rec = {| a: 1, b: 2 |}; rec.a` = `1`.
- `with({| a: 1 |}, "a", 9).a` = `9`.
- `let rec = {| a: 1 |}; with(rec, "b", 2).b` = `2`.


### Requirement 7: Nil and optional access
The literal `nil` is the only value of type `Nil`. `a ?? b` evaluates to `a` unless `a` is `nil`, then to `b` (`b` is evaluated only if needed). `??` is right-associative and binds more loosely than comparison and arithmetic and more tightly than `and`/`or`: `nil ?? 1 + 2` is `3`, `a ?? b ?? c` is `a ?? (b ?? c)`. `r?.f` is `nil` if `r` is `nil`, otherwise `r.f`. A plain field access, index or call on `nil` is a runtime `NIL_ACCESS` at the `.`, `[` or `(`. Printed form `nil`; Python value `None`. A block or `if` without value used where a value is needed still raises `NO_VALUE` (it does not become `nil`).

**Examples.**
- `nil ?? 5` = `5`.
- `let x = nil; x ?? 3` = `3`.
- `nil == nil` = `True`.


### Requirement 8: Static types
Declarations may carry a type: `let x: Int = e`. Type names: `Int`, `Bool`, `Str`, `Dec`, `List`, `Rec`, `Nil`, `Fn`. Annotations are allowed on `var` declarations too, and `List`/`Rec` may be written without type arguments (any element type). `check` infers types of expressions where possible and reports `TYPE_MISMATCH` (static; at the operator for an operator applied to wrong types, otherwise at the start of the offending expression) when a declared type and the inferred type of the initializer or an assigned value differ, when an operator is applied to statically known wrong types, or when an `if` condition is statically not `Bool`. An expression whose type cannot be inferred statically is not reported statically (it is still checked at run time).

**Examples.**
- `let x: Int = 1 + 2; x` = `3`.
- `let b: Bool = true; b` = `True`.
- `let z: Int = true` reports `['TYPE_MISMATCH']` on check.


### Requirement 9: Generic collection types
Type annotations may use `List[T]` and `Map[K, V]`-style generic arguments for lists and records: `List[Int]`, `List[List[Str]]`, `Rec[Int]` (a record whose fields are all of type `T`). A list literal is `List[T]` if all elements have type `T` (an empty literal fits any `List[T]`); mixing element types where a `List[T]` is declared is a static `TYPE_MISMATCH` at the first offending element.

**Examples.**
- `let xs: List[Int] = [1, 2]; len(xs)` = `2`.
- `let ys: List[List[Int]] = [[1], [2, 3]]; len(ys)` = `2`.
- `let xs: List[Int] = [1, true]` reports `['TYPE_MISMATCH']` on check.


### Requirement 10: Loops
`while cond block` and `for x in expr block` (iterates a list's elements or a string's characters). `break` and `continue` affect the innermost loop; outside a loop they are a static `SYNTAX` error. A loop is a statement with no value. The loop variable of `for` is a fresh variable in each iteration.

**Examples.**
- `var i = 0; var total = 0; while i < 3 { total = total + i; i = i + 1 }; total` = `3`.
- `var i = 0; var n = 0; while i < 5 {; i = i + 1; if i == 3 { continue }; n = n + 1; }; n` = `4`.


### Requirement 11: Pattern matching
`match expr { pattern => expr_or_block, ... }` (arms separated by commas or newlines). Patterns: literals, `_`, identifiers (bind the value), list patterns `[p1, p2]` and `[p1, ...rest]`, record patterns `{| a: p, b |}` (a bare field name binds the field), `nil`. Arms are tried top to bottom; the first match wins; the value is the arm's value; bindings are visible only in their arm. No matching arm → runtime `NO_MATCH` at `match`. Record patterns `{| a: p, ... |}` match records that have at least the listed fields (extra fields are allowed). A `match` whose **last** arm is not a catch-all (`_` or a bare identifier), unless it has both `true` and `false` literal arms, is reported statically as `NON_EXHAUSTIVE` with severity `"warning"` at `match`.

**Examples.**
- `match 2 { 1 => 10, _ => 20 }` = `20`.
- `match 1 { 1 => 10, _ => 20 }` = `10`.
- `match 5 { n => n + 1 }` = `6`.


### Requirement 12: Functions
`fun name(p1, p2 = default) block` declares a function in the current scope (statement). Calls `name(a1, a2)`; named arguments `name(p2 = v)` after positional ones. Wrong arity, unknown parameter name, or a parameter given twice → runtime `ARITY` at the call's `(`. Default values are evaluated at each call, left to right, after the explicit arguments have been bound; a default may refer to parameters listed before it (`p2 = p1 * 2`). `return expr` returns early (a bare `return` returns "no value"); `return` outside a function → static `SYNTAX`. A function's value without `return` is the value of its body block. Recursion is allowed (a function sees its own name). Printed form of a function: `<fn name>`.

**Examples.**
- `fun add(a, b) { a + b }; add(2, 3)` = `5`.
- `fun inc(x, d = 1) { x + d }; inc(4)` = `5`.
- `fun inc(x, d = 1) { x + d }; inc(5, d = 2)` = `7`.


### Requirement 13: Closures
Functions capture variables of enclosing scopes by reference: a function sees later assignments to captured variables, and assignments inside the function change the captured variable. A declaration that shadows a name of an enclosing scope (including function parameters) is allowed.

**Examples.**
- `var x = 1; fun read() { x }; x = 2; read()` = `2`.
- `var x = 1; fun bump() { x = x + 1 }; bump(); bump(); x` = `3`.


### Requirement 14: Lambdas and higher-order functions
Lambda expressions `|x, y| expr` create anonymous functions (printed form `<fn>`). Functions are values: they can be stored, passed and returned. Standard functions: `map(xs, f)`, `filter(xs, f)`, `reduce(xs, f, init)` (left fold).

**Examples.**
- `let f = |x| x * 2; f(3)` = `6`.
- `map([1, 2, 3], |x| x + 1)` = `[2, 3, 4]`.
- `reduce([1, 2, 3], |a, b| a + b, 0)` = `6`.


### Requirement 15: Exceptions
`raise code_string` raises a user error with that code (a `Str`, must match `[A-Z][A-Z0-9_]*`, otherwise runtime `TYPE_MISMATCH`). `attempt block rescue name block` evaluates the first block; if it raises a user error or a runtime error with any code except the resource-limit codes, the error is bound to `name` as a record `{| code: Str, line: Int, col: Int |}` and the second block runs. An uncaught error ends the run with a diagnostic whose code is the error code and whose message lists the call stack, innermost first, as `name@line:col` frames, where `line:col` is the position of the call's `(` in the caller (for the innermost frame: the position of the error) and the top-level frame is named `main`; every outer frame (including `main`) gives the position of the `(` of the call it made; e.g. `f@3:5 <- g@7:12 <- main@9:2` (frames joined by ` <- `). `attempt … rescue …` is an expression: its value is the value of the block that ran last.

**Examples.**
- `attempt { raise "E" } rescue e { e.code }` = `"E"`.
- `let code = attempt { raise "E" } rescue e { e.code }; code` = `"E"`.
- `let z = 0; attempt { 10 / z } rescue e { e.code }` = `"DIV_ZERO"`.


### Requirement 16: Immutability
`let` declarations are immutable: assigning to them is a static `IMMUTABLE` error at the assignment target. `var x = e` declares a mutable variable.

**Examples.**
- `var x = 1; x = 2; x` = `2`.
- `let x = 1; x = 2` reports `['IMMUTABLE']` on check.


### Requirement 17: String functions
`upper(s)`, `lower(s)` (Unicode-aware), `trim(s)` (removes leading/trailing spaces, tabs and newlines), `split(s, sep)` (sep non-empty, else runtime `ARG`; empty fields are kept: `split("", ",") == [""]`, `split("a,,b", ",") == ["a", "", "b"]`), `join(xs, sep)`, `replace(s, old, new)` (all non-overlapping occurrences, left to right; `old` non-empty). Wrong argument types → `TYPE_MISMATCH`.

**Examples.**
- `upper("añb")` = `"AÑB"`.
- `len(split("a,b,c", ","))` = `3`.
- `join(["a", "b"], "-")` = `"a-b"`.


### Requirement 18: Number formatting
`fmt(x, places)` formats an `Int` or `Dec` with exactly `places` decimals (rounding round-half-even) and groups thousands with `,` (`fmt(1234567, 2)` → `"1,234,567.00"`). Negative numbers get a leading `-`.

**Examples.**
- `fmt(1234567, 2)` = `'1,234,567.00'`.
- `fmt(-1234, 0)` = `'-1,234'`.
- `fmt(5, 2)` = `"5.00"`.


### Requirement 19: Imports
`use "name"` loads module `name` from the `files` given to the constructor and binds its exported names (see "Visibility" or, if absent, all top-level declarations) in the current scope. A module runs once per run, at its first import; later imports reuse it. Unknown module → static `IMPORT` at the string. An import cycle → static `IMPORT_CYCLE` at the `use` keyword of the import that closes the cycle. Diagnostics inside a module carry that module's name in `file`.

**Examples.**
- `use "lib"; answer + two` = `42`.
- `use "lib"; use "lib"; 1` = `1`.
- `use "nope"` reports `['IMPORT']` on check.


### Requirement 20: Visibility
Top-level declarations prefixed with `export` are exported; others are private to the module. Accessing a private name of a module (`use`ed names only include exported ones) → static `UNDEFINED`.

**Examples.**
- `use "mod"; shown` = `7`.
- `use "mod"; hidden` reports `"UNDEFINED"`.


### Requirement 21: Error recovery
After a syntax error the parser skips to the next statement boundary and continues, so `check` reports up to 3 `SYNTAX` errors (the rest are dropped), each at its own position.

**Examples.**
- `let a = = 1; let b = = 2` reports `['SYNTAX', 'SYNTAX']` on check.
- `let a0 = = 0; let a1 = = 1; let a2 = = 2; let a3 = = 3; let a4 = = 4` reports no error on check.


### Requirement 22: Warnings
`check` and `run` report warnings (severity `"warning"`): `UNUSED_VAR` for a declared variable that is never read (at the name in its declaration; names starting with `_` are exempt), `UNREACHABLE` for the first statement after `return`, `break` or `continue` in the same block. Warnings do not prevent the run.

**Examples.**
- `let unused = 1; print(2)` prints `['2']`.
- `let _unused = 1; 2` = `2`.
- `let unused = 1; 2` = `2`.


### Requirement 23: Host functions
`register_host(name, fn, signature)` makes a Python function callable from programs. `signature` is a string like `"(Int, Str) -> Bool"` using the language's type names. Arguments are converted to Python values and the result back; a call with wrong argument types or count → runtime `ARITY` / `TYPE_MISMATCH` at the call's `(`; a result of the wrong type or any exception raised by `fn` → runtime `HOST_ERROR` at the call's `(` (the exception is not propagated). Host calls are not traced.

**Examples.**
- `double(21)` calls the host function and converts its result back to an `Int`.
- `double(1, 2)` has the wrong number of arguments, an `ARITY` error at the call's `(`.
- An exception inside the host function becomes `HOST_ERROR` at the call's `(`.


### Requirement 24: Inputs
`run(source, inputs={...})` makes each input available as a read-only global constant. Allowed Python types: `int`, `bool`, `str`, `Decimal`, `list` of allowed values, `dict` with `str` keys and allowed values; anything else → `Diagnostic` `INPUT` (file `"<inputs>"`, line 1, col 1) and the program is not run. Assigning to an input → static `IMMUTABLE`.

**Examples.**
- `n + 1` = `42`.
- `1` reports `["INPUT"]`.
- `x = 1` reports `"IMMUTABLE"`.
