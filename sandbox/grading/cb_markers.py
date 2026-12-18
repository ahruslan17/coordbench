"""Tiny pytest plugin used by the grading container (E12.5).

Copied next to the grading tree and loaded with ``-p cb_markers``. It records,
per executed test node id, the ids from the ``reqs(...)``/``inv(...)``/
``absent(...)`` markers and the outcome of the test. The JSON file is written to
``$CB_MARKERS_OUT`` (``/out/markers-<suite>.json`` in the container).

The plugin is deliberately self-contained: no imports from the solution or from
CoordBench, and it never changes test selection.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

MARKERS = ("reqs", "inv", "absent")
# error > fail > skip > pass
_RANK = {"pass": 0, "skip": 1, "fail": 2, "error": 3}
_STORE: dict | None = None


def _store(config=None) -> dict:
    global _STORE
    if _STORE is None:
        _STORE = {"nodeids": {}}
        if config is not None:
            config._cb_markers = _STORE
    return _STORE


def _entry(store: dict, nodeid: str) -> dict:
    return store["nodeids"].setdefault(
        nodeid, {"reqs": [], "inv": [], "absent": [], "status": None, "duration_s": 0.0}
    )


def _bump(entry: dict, status: str) -> None:
    current = entry.get("status")
    if current is None or _RANK[status] > _RANK[current]:
        entry["status"] = status


def pytest_configure(config) -> None:
    global _STORE
    _STORE = {"nodeids": {}}
    config._cb_markers = _STORE


def pytest_runtest_protocol(item, nextitem):
    """Record marker ids for every test that actually runs (never selects)."""
    store = _store(item.config)
    entry = _entry(store, item.nodeid)
    for name in MARKERS:
        for marker in item.iter_markers(name):
            for arg in marker.args:
                value = str(arg)
                if value not in entry[name]:
                    entry[name].append(value)
    for name in MARKERS:
        entry[name].sort()


def pytest_runtest_logreport(report) -> None:
    store = _store()
    entry = _entry(store, report.nodeid)
    entry["duration_s"] = round(float(entry["duration_s"]) + float(report.duration), 6)
    if report.when == "setup":
        if report.failed:
            _bump(entry, "error")
        elif report.skipped:
            _bump(entry, "skip")
    elif report.when == "call":
        if report.failed:
            _bump(entry, "fail")
        elif report.skipped:
            _bump(entry, "skip")
        elif report.passed:
            _bump(entry, "pass")
    elif report.when == "teardown" and report.failed:
        _bump(entry, "error")


def pytest_sessionfinish(session, exitstatus) -> None:
    target = os.environ.get("CB_MARKERS_OUT")
    if not target:
        return
    store = _store(session.config)
    payload = {
        "plugin": "cb_markers",
        "rootdir": str(session.config.rootpath),
        "collected": int(session.testscollected or 0),
        "nodeids": store["nodeids"],
    }
    path = Path(target)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(path.name + ".tmp")
        temp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        # A grading run must not fail because the plugin could not write its
        # side file; grade.py records the missing file instead.
        return
