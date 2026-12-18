"""Boundary tests S20 (visibility) -> S22 (warnings)."""
import tally


def test_exported_names_are_not_unused():
    interp = tally.Interpreter(files={"lib": "export let a = 1\nexport var b = 2"})
    res = interp.run('use "lib"\n3')
    assert [d for d in res.diagnostics if d.code == "UNUSED_VAR"] == []
    assert res.value == 3


def test_private_unused_in_module_reported_with_module_file():
    interp = tally.Interpreter(files={"lib": "let secret = 1\nexport let a = 2"})
    res = interp.run('use "lib"\na')
    ws = [d for d in res.diagnostics if d.code == "UNUSED_VAR"]
    assert len(ws) == 1
    assert ws[0].file == "lib"
    assert (ws[0].line, ws[0].col) == (1, 5)
    assert ws[0].severity == "warning"
    assert res.value == 2
