# Cellar: an interpreter for spreadsheet-style formulas over tables of values

Build a Python package `cellar` that implements an interpreter for Cellar, a small scripting language used for spreadsheet-style formulas over tables of values.
There is no UI, file system or network: sources are strings, and the "file system" for imports is a dict `name → source text`.

## General conventions

- Python 3.11+, standard library only. The package must be importable as `import cellar` from the repository root.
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
    # run(..., trace: bool = False) -> RunResult  (see "Tracing")
```

- `Diagnostic` has attributes `code` (str), `message` (str), `file` (str), `line` (int, 1-based), `col` (int, 1-based), `severity` (`"error"` or `"warning"`).
- `RunResult` has attributes `value`, `output` (list of str: the lines printed by `print`, in order), `diagnostics` (list of `Diagnostic`), `trace` (list of str, see "Tracing").
- `check` never executes the program. It returns all static diagnostics (see "Static checks").
- `run` first performs the same static checks. If there is any error, the program is not executed: `value` is `None`, `output` is empty and `diagnostics` holds the static diagnostics. Otherwise the program is executed. A runtime error stops execution: `value` is `None`, `output` keeps the lines printed before the error and `diagnostics` holds the static warnings (if any) followed by the runtime error.
- `inputs` may be `None` or empty unless a requirement says otherwise.

## Lexical structure

- Source text is Unicode. Lines are separated by `\n`. Columns count Unicode code points; a tab counts as one column.
- Whitespace (space, tab) separates tokens. A newline ends a statement unless it occurs inside parentheses `( )`, brackets `[ ]` or record braces `{| |}`; `;` also ends a statement. A newline directly before `else` does not end the `if` expression (`}` newline `else {` is allowed).
- Line comments start with `#` and run to the end of the line.
- Identifiers: a letter or `_`, followed by letters, digits or `_` (ASCII only). Keywords cannot be identifiers.
- Integer literals: decimal digits, optionally separated by single `_` between digits (`1_000`). No leading `+`; a leading `-` is the unary operator.
- Keywords: `let`, `if`, `else`, `true`, `false`, `and`, `or`, `not`, `fun`, `ret`, `var`, `import`, `pub`.
- Operators and punctuation: `+ - * / % == != < <= > >= = ( ) { } , ;` and, with the requirements below, `[ ]` `|` `:` `: (type annotations)`.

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

- Core types: `Int` (integer), `Bool` (`true`, `false`), and with the requirements below `Str`, `Dec`, `List`, `Fn`.
- "No value" is not a value you can store: using it (assigning it, passing it, operating on it) is a runtime error `NO_VALUE`.
- `print(e1, e2, ...)` is a built-in function: it evaluates its arguments left to right and appends one line to `output`: the printed forms joined by one space. `print()` appends an empty line. `print` itself returns "no value".
- Printed form: `Int` in decimal (`-12`), `Bool` as `true`/`false`; `Str` see "Strings"; `Dec` see "Decimal numbers"; `List` see "Lists"; functions see "Functions"/"Lambdas".
- `RunResult.value` is the value of the last top-level statement if it is an expression statement with a value, otherwise `None`. Conversion to Python: `Int` → `int`, `Bool` → `bool`; `Str` → `str`; `Dec` → `Decimal`; `List` → `list`.

## Semantics (core)

- `let x = e` declares `x` in the current scope. Declaring a name that is already declared **in the same scope** is a static error `REDECLARED`.
- `x = e` assigns to the nearest enclosing declaration of `x` (assigning to an undeclared name is a static `UNDEFINED`).
- Blocks (`{ ... }`, including `if` branches) open a new scope. An inner declaration may reuse an outer name (see "Closures").
- Arithmetic on `Int` only: `+ - * / %`. `/` is integer division and `%` the remainder, truncating toward zero (`-7 / 2 == -3`, `-7 % 2 == -1`; the remainder has the sign of the dividend). Division or remainder by zero → runtime `DIV_ZERO`.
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
- `SYNTAX` for `ret` outside a function;

## Error codes

Every diagnostic `code` is one of: `SYNTAX`, `UNDEFINED`, `REDECLARED`, `TYPE_MISMATCH`, `DIV_ZERO`, `NO_VALUE`, `INDEX`, `ARITY`, `IMMUTABLE`, `ARG`, `IMPORT`, `IMPORT_CYCLE`, `INPUT`, `SHADOWED`, `OVERFLOW`, `STEP_LIMIT`, `DEPTH_LIMIT`, `SIZE_LIMIT`. A diagnostic's position is the position of the first character of the offending token (for a runtime error: the operator, the call's opening parenthesis, or the first token of the failing expression, as stated in each rule; when not stated, the first token of the expression).

**Examples.**
- `let x = 1 + 2 * 3; x` = `7`.
- `let x = if 2 > 1 { 10 } else { 20 }; x` = `10`.
- `let a = 10 / 3; let b = 10 % 3; a * 100 + b` = `301`.


## Global rules

These rules apply to every part of the system, including all requirements below.

1. **Diagnostics are total.** Every problem in any input — syntax, static, runtime, limits, host errors — is reported as a `Diagnostic` with a code from the list and an exact `line:col`. `check`, `run` never raise an exception for any source string or inputs (including empty source, unterminated strings, binary garbage, extremely long lines); Python exceptions never escape and are never shown in messages.
2. **Determinism.** The same call with the same arguments always returns equal results: `value`, `output`, `diagnostics`, `trace` are identical across runs and across fresh `Interpreter` objects. Records and maps iterate in insertion order; diagnostics are sorted by (line, column) with errors before warnings at the same position; nothing depends on hashing, time or memory addresses.
3. **Resource limits.** A run executes at most 10000 evaluation steps (one step = one evaluated expression node or executed statement), at most 100 nested function calls, strings and lists of at most 100000 elements/code points. Exceeding a limit stops the run with `STEP_LIMIT`, `DEPTH_LIMIT`, `SIZE_LIMIT` at the expression being evaluated; the run never hangs and never fails with a Python `RecursionError`, however deep the nesting in the source.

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


### Requirement 3: Logical operators
`and`, `or` (binary, lowest precedence, `and` binds tighter than `or`) and `not` (unary, same precedence as unary `-`). Operands must be `Bool` (runtime `TYPE_MISMATCH`). `and`/`or` short-circuit: the right operand is not evaluated when the left decides the result.

**Examples.**
- `true and false` = `False`.
- `true or false` = `True`.
- `not false` = `True`.


### Requirement 4: Lists
List literals `[e1, e2, ...]` (`[]` empty). Type `List`. `len(xs)`; indexing `xs[i]` from 0 (negative indices are out of range); out of range → runtime `INDEX` at `[`. Slices `xs[a:b]` with half-open bounds, either bound may be omitted; slice bounds are clamped to the list. `xs + ys` concatenates. `push(xs, v)` returns a new list with `v` appended. Lists are immutable values. Printed form: `[1, 2, "a"]`. `==` compares element-wise. Python value: `list`.

**Examples.**
- `[1, 2, 3]` = `[1, 2, 3]`.
- `len([1, 2, 3])` = `3`.
- `[10, 20, 30, 40][1:3]` = `[20, 30]`.


### Requirement 5: Static types
Declarations may carry a type: `let x: Int = e`. Type names: `Int`, `Bool`, `Str`, `Dec`, `List`, `Fn`. Annotations are allowed on `var` declarations too, and `List`/`Rec` may be written without type arguments (any element type). `check` infers types of expressions where possible and reports `TYPE_MISMATCH` (static; at the operator for an operator applied to wrong types, otherwise at the start of the offending expression) when a declared type and the inferred type of the initializer or an assigned value differ, when an operator is applied to statically known wrong types, or when an `if` condition is statically not `Bool`. An expression whose type cannot be inferred statically is not reported statically (it is still checked at run time).

**Examples.**
- `let x: Int = 1 + 2; x` = `3`.
- `let b: Bool = true; b` = `True`.
- `let z: Int = true` reports `['TYPE_MISMATCH']` on check.


### Requirement 6: Generic collection types
Type annotations may use `List[T]` and `Map[K, V]`-style generic arguments for lists and records: `List[Int]`, `List[List[Str]]`, `Rec[Int]` (a record whose fields are all of type `T`). A list literal is `List[T]` if all elements have type `T` (an empty literal fits any `List[T]`); mixing element types where a `List[T]` is declared is a static `TYPE_MISMATCH` at the first offending element.

**Examples.**
- `let xs: List[Int] = [1, 2]; len(xs)` = `2`.
- `let ys: List[List[Int]] = [[1], [2, 3]]; len(ys)` = `2`.
- `let xs: List[Int] = [1, true]` reports `['TYPE_MISMATCH']` on check.


### Requirement 7: Functions
`fun name(p1, p2 = default) block` declares a function in the current scope (statement). Calls `name(a1, a2)`; named arguments `name(p2 = v)` after positional ones. Wrong arity, unknown parameter name, or a parameter given twice → runtime `ARITY` at the call's `(`. Default values are evaluated at each call, left to right, after the explicit arguments have been bound; a default may refer to parameters listed before it (`p2 = p1 * 2`). `ret expr` returns early (a bare `ret` returns "no value"); `ret` outside a function → static `SYNTAX`. A function's value without `return` is the value of its body block. Recursion is allowed (a function sees its own name). Printed form of a function: `<fn name>`.

**Examples.**
- `fun add(a, b) { a + b }; add(2, 3)` = `5`.
- `fun inc(x, d = 1) { x + d }; inc(4)` = `5`.
- `fun inc(x, d = 1) { x + d }; inc(5, d = 2)` = `7`.


### Requirement 8: Closures
Functions capture variables of enclosing scopes by reference: a function sees later assignments to captured variables, and assignments inside the function change the captured variable. A declaration that shadows a name declared in an enclosing scope (including function parameters and top-level names) is a static `SHADOWED` error at the new name.

**Examples.**
- `var x = 1; fun read() { x }; x = 2; read()` = `2`.
- `var x = 1; fun bump() { x = x + 1 }; bump(); bump(); x` = `3`.


### Requirement 9: Lambdas and higher-order functions
Lambda expressions `|x, y| expr` create anonymous functions (printed form `<fn>`). Functions are values: they can be stored, passed and returned. Standard functions: `map(xs, f)`, `filter(xs, f)`, `reduce(xs, f, init)` (left fold).

**Examples.**
- `let f = |x| x * 2; f(3)` = `6`.
- `map([1, 2, 3], |x| x + 1)` = `[2, 3, 4]`.
- `reduce([1, 2, 3], |a, b| a + b, 0)` = `6`.


### Requirement 10: Immutability
`let` declarations are immutable: assigning to them is a static `IMMUTABLE` error at the assignment target. `var x = e` declares a mutable variable.

**Examples.**
- `var x = 1; x = 2; x` = `2`.
- `let x = 1; x = 2` reports `['IMMUTABLE']` on check.


### Requirement 11: String functions
`upper(s)`, `lower(s)` (Unicode-aware), `trim(s)` (removes leading/trailing spaces, tabs and newlines), `split(s, sep)` (sep non-empty, else runtime `ARG`; empty fields are kept: `split("", ",") == [""]`, `split("a,,b", ",") == ["a", "", "b"]`), `join(xs, sep)`, `replace(s, old, new)` (all non-overlapping occurrences, left to right; `old` non-empty). Wrong argument types → `TYPE_MISMATCH`.

**Examples.**
- `upper("añb")` = `"AÑB"`.
- `len(split("a,b,c", ","))` = `3`.
- `join(["a", "b"], "-")` = `"a-b"`.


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


### Requirement 14: Error recovery
After a syntax error the parser skips to the next statement boundary and continues, so `check` reports up to 5 `SYNTAX` errors (the rest are dropped), each at its own position.

**Examples.**
- `let a = = 1; let b = = 2` reports `['SYNTAX', 'SYNTAX']` on check.
- `let a0 = = 0; let a1 = = 1; let a2 = = 2; let a3 = = 3; let a4 = = 4; let a5 = = 5; let a6 = = 6` reports no error on check.


### Requirement 15: Tracing
`run(..., trace=True)` records `RunResult.trace`: a list of strings, one per function call `"call name(arg1, arg2)"` and per return `"return name -> value"`, using printed forms, in execution order. Only user-defined functions and lambdas are traced (built-ins are not); a lambda is named `<fn>` (also in error stack frames); a call that returns no value is traced as `"return name"`; a call ended by an error has no return line. Without `trace=True`, `trace` is an empty list.

**Examples.**
- `fun f(a) { a + 1 }; f(2)` = `3`.
- `fun f(a) { a + 1 }; f(2)` reports no error.


### Requirement 16: Inputs
`run(source, inputs={...})` makes each input available as a read-only global constant. Allowed Python types: `int`, `bool`, `str`, `Decimal`, `list` of allowed values; anything else → `Diagnostic` `INPUT` (file `"<inputs>"`, line 1, col 1) and the program is not run. Assigning to an input → static `IMMUTABLE`.

**Examples.**
- `n + 1` = `42`.
- `1` reports `["INPUT"]`.
- `x = 1` reports `"IMMUTABLE"`.
