"""Type-2 tasks: a frozen type-1 solution plus a closed delta of new requirements (E11 section 2/3)."""
from __future__ import annotations

import hashlib
import json
import os
import random
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from build_task import _cross_edges, build, load_domain  # noqa: E402

DOMAINS = ["d1_rental", "d2_interpreter", "d3_etl"]
CONFIGS = [(dom, L, k) for dom in DOMAINS for L in (4, 8, 16) for k in ("low", "high")]
DELTA = 4
FIXED_DATE = "2000-01-01T00:00:00+00:00"

PLANTED = {
    "CLAUDE.md": "private notes\n",
    "NOTES.md": "notes\n",
    "PLAN.md": "plan\n",
    "README.md": "# start repository\n",
    "run.log": "log line\n",
    ".claude/x": "agent config\n",
    "pkg/__pycache__/m.pyc": "compiled\n",
    "extra/data.json": "{}\n",
    "docs/plan.md": "subfolder plan\n",
    "pkg/notes.md": "package notes\n",
    ".aider.chat.history.md": "aider history\n",
    ".aider.tags.cache.v3/x": "aider cache\n",
    ".vscode/settings.json": "{}\n",
    ".env": "SECRET=1\n",
}

GIT_ENV = dict(os.environ, **{
    "GIT_AUTHOR_NAME": "CoordBench", "GIT_AUTHOR_EMAIL": "coordbench@localhost",
    "GIT_COMMITTER_NAME": "CoordBench", "GIT_COMMITTER_EMAIL": "coordbench@localhost",
    "GIT_AUTHOR_DATE": FIXED_DATE, "GIT_COMMITTER_DATE": FIXED_DATE,
})


def _plant(repo: Path, outside: Path) -> None:
    for rel, text in PLANTED.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
    # symlinks must never be followed: they point outside the start repository
    (repo / "linked_file.txt").symlink_to(outside / "outside_secret.txt")
    (repo / "linked_dir").symlink_to(outside / "outside_dir", target_is_directory=True)


def _start_git(repo: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True, env=GIT_ENV)
    subprocess.run(["git", "add", "-A", "-f"], cwd=repo, check=True, env=GIT_ENV)
    subprocess.run(["git", "commit", "-q", "-m", "initial"], cwd=repo, check=True, env=GIT_ENV)


def _make_start(root: Path, outside: Path, domain: str, L: int, kappa: str) -> tuple[Path, Path]:
    task1 = build(domain, L, kappa, 1, 1, root)
    repo = task1 / "repo"
    _plant(repo, outside)
    _start_git(repo)
    return task1, repo


def _make_type2(root: Path, domain: str, L: int, kappa: str, start: Path,
                delta: int = DELTA, seed: int = 1) -> Path:
    return build(domain, L, kappa, 2, seed, root, delta=delta, start=start)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                          text=True, env=GIT_ENV).stdout.strip()


def _tree_digest(root: Path) -> str:
    """Tree identity ignoring ``repo/.git`` (its index stores per-build stat data)."""
    h = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        if path.is_dir():
            continue
        rel = path.relative_to(root).as_posix()
        if rel.startswith("repo/.git/"):
            continue
        h.update(rel.encode())
        h.update(b"\0")
        h.update(path.read_bytes())
        h.update(b"\0")
    return h.hexdigest()


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("e11_type2")
    outside = root / "outside"
    (outside / "outside_dir").mkdir(parents=True)
    (outside / "outside_secret.txt").write_text("outside secret\n")
    (outside / "outside_dir" / "hidden.txt").write_text("outside dir secret\n")
    out = {}
    for i, (domain, L, kappa) in enumerate(CONFIGS):
        task1, start = _make_start(root / f"start_{i}", outside, domain, L, kappa)
        task2 = _make_type2(root / f"out_{i}", domain, L, kappa, start)
        out[(domain, L, kappa)] = (task1, start, task2)
    return out


# 1 ---------------------------------------------------------------------------
def test_base_matches_type1(built):
    for (domain, L, kappa), (task1, _start, task2) in built.items():
        t1 = json.loads((task1 / "hidden" / "task.json").read_text())
        t2 = json.loads((task2 / "hidden" / "task.json").read_text())
        assert t2["constants"] == t1["constants"]
        assert t2["invariants"] == t1["invariants"]
        assert t2["base_requirements"] == t1["requirements"]
        meta2 = json.loads((task2 / "meta.json").read_text())
        assert meta2["base_requirements"] == t1["requirements"]


# 2 ---------------------------------------------------------------------------
def test_delta_closed_and_reproducible(built, tmp_path):
    for (domain, L, kappa), (task1, start, task2) in built.items():
        dom = load_domain(domain)
        t1 = json.loads((task1 / "hidden" / "task.json").read_text())
        t2 = json.loads((task2 / "hidden" / "task.json").read_text())
        base, delta = set(t1["requirements"]), set(t2["delta_requirements"])
        assert len(delta) == DELTA
        assert delta & base == set()
        union = base | delta
        assert dom.DOMAIN.closure(union, random.Random(0)) == union
        assert t2["requirements"] == sorted(union)
        # same inputs -> identical delta and spec
        again = _make_type2(tmp_path / f"again_{domain}_{L}_{kappa}", domain, L, kappa, start)
        t2b = json.loads((again / "hidden" / "task.json").read_text())
        assert t2b["delta_requirements"] == t2["delta_requirements"]
        assert (again / "spec.md").read_bytes() == (task2 / "spec.md").read_bytes()


@pytest.mark.parametrize("domain", DOMAINS)
def test_delta_too_large_raises(domain, tmp_path):
    with pytest.raises(ValueError):
        build(domain, 24, "mid", 2, 1, tmp_path, delta=10, start=tmp_path / "unused")


# 3 ---------------------------------------------------------------------------
def test_specs(built):
    for (domain, L, kappa), (task1, _start, task2) in built.items():
        dom = load_domain(domain)
        old_spec = (task1 / "spec.md").read_text()
        spec = (task2 / "spec.md").read_text()
        assert (task2 / "spec_previous.md").read_text() == old_spec
        assert spec.count("### Requirement ") == L + DELTA
        title, _sep, _rest = spec.partition("\n")
        assert title.startswith("# "), "the task title must be the first line of spec.md"
        start = spec.index("## Change request")
        assert start > len(title)
        end = spec.find("\n## ", start + len("## Change request"))
        assert end > start, "the change request must be its own section"
        cr = spec[start:end]
        assert cr.index("spec_previous.md") >= 0
        assert spec.index("### Requirement ") > end
        headings = re.findall(r"^### Requirement (\d+): (.+)$", spec, re.M)
        t2 = json.loads((task2 / "hidden" / "task.json").read_text())
        assert len(headings) == len(t2["requirements"])
        by_id = dict(zip(sorted(t2["requirements"]), headings))
        delta = sorted(t2["delta_requirements"])
        expected = sorted((int(by_id[r][0]), by_id[r][1].strip()) for r in delta)
        bullets = re.findall(r"^- Requirement (\d+): (.+)$", cr, re.M)
        assert [(int(n), t) for n, t in bullets] == expected


# 4 ---------------------------------------------------------------------------
def test_anonymized_repo(built):
    for (_domain, _L, _kappa), (_task1, _start, task2) in built.items():
        repo = task2 / "repo"
        for rel in ("CLAUDE.md", "NOTES.md", "PLAN.md", "run.log", "docs/plan.md", "pkg/notes.md",
                    ".aider.chat.history.md", ".aider.tags.cache.v3", ".vscode", ".env",
                    "linked_file.txt", "linked_dir"):
            assert not (repo / rel).exists(), rel
        assert not (repo / ".claude").exists()
        assert not list(repo.rglob("__pycache__"))
        assert not any(path.is_symlink() for path in repo.rglob("*")), "symlinks must never be copied"
        assert (repo / "README.md").is_file()
        assert (repo / "extra" / "data.json").is_file()
        hooks = repo / ".git" / "hooks"
        assert not hooks.exists() or not any(path.is_file() for path in hooks.rglob("*"))
        assert _git(repo, "rev-list", "--count", "HEAD") == "1"
        assert _git(repo, "log", "--format=%an|%ae|%cn|%ce|%at|%ct|%s") == (
            "CoordBench|coordbench@localhost|CoordBench|coordbench@localhost|946684800|946684800|initial")
        refs = _git(repo, "for-each-ref", "--format=%(refname)").splitlines()
        assert len(refs) == 1 and refs[0].startswith("refs/heads/")
        assert _git(repo, "status", "--porcelain") == ""


# 5 ---------------------------------------------------------------------------
def _collect(task2: Path, sub: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, PYTHONPATH=str(task2 / "repo"), PYTHONDONTWRITEBYTECODE="1")
    if sub == "hidden":
        env["COORDBENCH_TASK"] = str(task2 / "hidden" / "task.json")
    return subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider",
                           "--collect-only", "-q", str(task2 / sub / "tests")],
                          capture_output=True, text=True, env=env)


def test_tests_collect(built):
    for (_domain, _L, _kappa), (_task1, _start, task2) in built.items():
        for sub in ("repo", "hidden"):
            r = _collect(task2, sub)
            assert r.returncode == 0, (task2.name, sub, r.stdout[-2000:], r.stderr[-2000:])


# 6 ---------------------------------------------------------------------------
def test_no_leaks_in_repo(built):
    forbidden = ("oracle", "formulas.py", "task.json", "COVERAGE")
    for (_domain, _L, _kappa), (_task1, _start, task2) in built.items():
        for path in (task2 / "repo").rglob("*"):
            if not path.is_file():
                continue
            data = path.read_bytes()
            for needle in forbidden:
                assert needle.encode() not in data, (task2.name, path, needle)


# 7 ---------------------------------------------------------------------------
def test_two_builds_identical(built, tmp_path):
    for i, ((domain, L, kappa), (_task1, start, task2)) in enumerate(built.items()):
        again = _make_type2(tmp_path / f"rebuild_{i}", domain, L, kappa, start)
        assert _tree_digest(again) == _tree_digest(task2)
        assert _git(again / "repo", "rev-parse", "HEAD") == _git(task2 / "repo", "rev-parse", "HEAD")


# E13: the delta must touch the base ------------------------------------------
# 3 domains x L in {4, 8, 16} x kappa in {low, mid, high} x seed in {1, 2, 3}, always D = 4
CROSS_CONFIGS = [(domain, L, kappa, seed)
                 for domain in DOMAINS for L in (4, 8, 16)
                 for kappa in ("low", "mid", "high") for seed in (1, 2, 3)]

# Combinations allowed to raise ValueError, with the reason.  Keep this explicit: a silent skip would
# hide exactly the failures E13 is about.  Empty today: no configuration fails.
EXPECTED_VALUE_ERROR: dict[str, str] = {}


@pytest.fixture(scope="session")
def start_repos(tmp_path_factory):
    """One stub start repository per (domain, L, kappa); the type-2 seed does not affect it."""
    root = tmp_path_factory.mktemp("e13_starts")
    outside = root / "outside"
    (outside / "outside_dir").mkdir(parents=True)
    (outside / "outside_secret.txt").write_text("outside secret\n")
    (outside / "outside_dir" / "hidden.txt").write_text("outside dir secret\n")
    repos = {}
    for i, (domain, L, kappa) in enumerate(sorted({(d, L, k) for d, L, k, _s in CROSS_CONFIGS})):
        _task1, start = _make_start(root / f"start_{i}", outside, domain, L, kappa)
        repos[(domain, L, kappa)] = start
    return repos


@pytest.mark.parametrize("domain,L,kappa,seed", CROSS_CONFIGS,
                         ids=[f"{d}-L{L}-{k}-s{s}" for d, L, k, s in CROSS_CONFIGS])
def test_delta_touches_base(domain, L, kappa, seed, start_repos, tmp_path):
    key = f"{domain}/L{L}/{kappa}/s{seed}"
    start = start_repos[(domain, L, kappa)]
    if key in EXPECTED_VALUE_ERROR:
        with pytest.raises(ValueError, match="connected to the base"):
            _make_type2(tmp_path, domain, L, kappa, start, seed=seed)
        return
    task2 = _make_type2(tmp_path, domain, L, kappa, start, seed=seed)
    meta = json.loads((task2 / "meta.json").read_text())
    assert meta["delta"] == DELTA
    assert meta["cross_edges"] >= 1, (key, meta["cross_edges"])


def test_cross_edges_helper_on_tiny_edge_set():
    dom = types.SimpleNamespace(
        DOMAIN=types.SimpleNamespace(edges={frozenset(("A", "B")), frozenset(("B", "C"))}))
    base = {"A"}
    assert _cross_edges(dom, base, {"B"}) == 1   # A-B spans base and delta: valid
    assert _cross_edges(dom, base, {"C"}) == 0   # only B-C, both outside the base: invalid
    assert _cross_edges(dom, base, {"B", "C"}) == 1  # B-C is internal to the delta
