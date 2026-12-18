"""Mutation testing of the acceptance tests against an implementation (test strength, criterion V-mutation).

usage: python mutate.py --impl DIR --allowed R01,... [--workers 4] [--configs 2]
Mutations (one per mutant): comparison flips (< <= > >= == !=), arithmetic swaps (+ -, * /), small integer
constants +-1, rounding mode HALF_EVEN -> HALF_UP, boolean constants flipped. A mutant is killed if any test fails
on any of the configurations (the full allowed set, plus random subsets).
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures as cf
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build_task import ROOT, load_domain
from validate import configs

CMP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}


def mutation_points(src: str):
    tree = ast.parse(src)
    pts = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            for i, op in enumerate(node.ops):
                if type(op) in CMP:
                    pts.append(("cmp", node.lineno, node.col_offset, i))
        elif isinstance(node, ast.BinOp) and type(node.op) in BIN:
            pts.append(("bin", node.lineno, node.col_offset, 0))
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                pts.append(("bool", node.lineno, node.col_offset, 0))
            elif isinstance(node.value, int) and 0 <= node.value <= 100:
                pts.append(("int", node.lineno, node.col_offset, 0))
            elif node.value == "ROUND_HALF_EVEN":
                pts.append(("round", node.lineno, node.col_offset, 0))
        elif isinstance(node, ast.Name) and node.id == "ROUND_HALF_EVEN":
            pts.append(("roundname", node.lineno, node.col_offset, 0))
    return pts


class Mut(ast.NodeTransformer):
    def __init__(self, pt):
        self.kind, self.line, self.col, self.idx = pt
        self.done = False

    def _hit(self, node):
        return not self.done and node.lineno == self.line and node.col_offset == self.col

    def visit_Compare(self, node):
        self.generic_visit(node)
        if self.kind == "cmp" and self._hit(node):
            node.ops[self.idx] = CMP[type(node.ops[self.idx])](); self.done = True
        return node

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if self.kind == "bin" and self._hit(node):
            node.op = BIN[type(node.op)](); self.done = True
        return node

    def visit_Constant(self, node):
        if self._hit(node):
            if self.kind == "bool":
                self.done = True; return ast.copy_location(ast.Constant(not node.value), node)
            if self.kind == "int":
                self.done = True; return ast.copy_location(ast.Constant(node.value + 1), node)
            if self.kind == "round":
                self.done = True; return ast.copy_location(ast.Constant("ROUND_HALF_UP"), node)
        return node

    def visit_Name(self, node):
        if self.kind == "roundname" and self._hit(node):
            self.done = True; return ast.copy_location(ast.Name("ROUND_HALF_UP", node.ctx), node)
        return node


def run_tests(impl: Path, tests: Path, task_files: list[Path]) -> bool:
    """True if all tests pass on all configurations."""
    for tj in task_files:
        env = dict(os.environ, COORDBENCH_TASK=str(tj), PYTHONPATH=str(impl), PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", str(tests)],
                               env=env, cwd=impl, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired:
            return False
        if r.returncode != 0:
            return False
    return True


def one(args):
    impl, rel, pt, tests, task_files = args
    with tempfile.TemporaryDirectory() as td:
        dst = Path(td) / "impl"
        shutil.copytree(impl, dst, ignore=shutil.ignore_patterns("__pycache__", ".git"))
        f = dst / rel
        tree = ast.parse(f.read_text())
        m = Mut(pt)
        new = m.visit(tree)
        if not m.done:
            return rel, pt, "skip"
        if "roundname" == pt[0]:
            src = "from decimal import ROUND_HALF_UP\n" + ast.unparse(new)
        else:
            src = ast.unparse(new)
        f.write_text(src)
        ok = run_tests(dst, tests, task_files)
        return rel, pt, "survived" if ok else "killed"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--impl", required=True)
    ap.add_argument("--domain", default="d1_rental")
    ap.add_argument("--allowed", required=True)
    ap.add_argument("--configs", type=int, default=2)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--files", default="", help="comma-separated package files to mutate (default: all)")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    impl = Path(a.impl)
    dom = load_domain(a.domain)
    allowed = a.allowed.split(",")
    tests = ROOT / "domains" / a.domain / "tests"
    tmp = Path(tempfile.mkdtemp())
    task_files = []
    for i, S in enumerate(configs(dom, allowed, a.configs, seed=7)):
        C = dom.sample_constants(random.Random(700 + i))
        tj = tmp / f"m{i}.json"
        tj.write_text(json.dumps({"task_id": f"m{i}", "domain": a.domain, "requirements": sorted(S),
                                  "invariants": dom.INVARIANTS, "constants": C}))
        task_files.append(tj)
    assert run_tests(impl, tests, task_files), "baseline must pass"
    pkg = next(p for p in impl.iterdir() if p.is_dir() and (p / "__init__.py").exists() and p.name != "tests_own")
    files = [pkg / f for f in a.files.split(",")] if a.files else sorted(pkg.glob("*.py"))
    jobs = []
    for f in files:
        rel = f.relative_to(impl)
        for pt in mutation_points(f.read_text()):
            jobs.append((impl, rel, pt, tests, task_files))
    print(f"{len(jobs)} mutants", flush=True)
    res = []
    with cf.ProcessPoolExecutor(a.workers) as ex:
        for r in ex.map(one, jobs):
            res.append(r)
    killed = sum(1 for r in res if r[2] == "killed"); surv = [r for r in res if r[2] == "survived"]
    print(f"killed {killed}, survived {len(surv)}, score {killed / max(1, killed + len(surv)):.3f}")
    src_cache = {}
    for rel, pt, _ in surv:
        lines = src_cache.setdefault(rel, (impl / rel).read_text().splitlines())
        print(f"  SURVIVED {rel}:{pt[1]} {pt[0]}  | {lines[pt[1]-1].strip()[:110]}")
    if a.out:
        Path(a.out).write_text(json.dumps([[str(r[0]), r[1], r[2]] for r in res]))


if __name__ == "__main__":
    main()
