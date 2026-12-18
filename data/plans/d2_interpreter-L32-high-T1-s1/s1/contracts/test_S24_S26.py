"""Boundary tests S24 -> S26 (warnings in modules)."""
import knob


def test_exported_is_exempt_private_is_warned():
    interp = knob.Interpreter(files={"m": "export let a = 1\nlet b = 2"})
    diags = interp.check('import "m"\na')
    assert [(d.code, d.file, d.line, d.col) for d in diags if d.severity == "warning"] == [("UNUSED_VAR", "m", 2, 5)]
    assert [d for d in diags if d.severity == "error"] == []
