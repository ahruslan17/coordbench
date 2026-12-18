"""Run the acceptance tests of a domain against an implementation for many task configurations.

usage: python validate.py --impl /path/to/repo --allowed R01,R02,... --n 30 [--domain d1_rental]
For each configuration: random subset of the allowed requirements (respecting `requires`), random constants,
all invariants. Prints failing tests aggregated over configurations: the same test failing everywhere points to
a wrong test or a systematic implementation bug; a test failing only for some subsets points to an interaction.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import random
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from build_task import ROOT, load_domain


def configs(dom, allowed: list[str], n: int, seed: int):
    rng = random.Random(seed)
    out = []
    full = set(allowed)
    if dom.DOMAIN.closure(full, rng) == full:
        out.append(full)
    while len(out) < n:
        k = rng.randint(1, len(allowed))
        s = dom.DOMAIN.closure(set(rng.sample(allowed, k)), rng)
        if s <= full:
            out.append(s)
    return out


def run_one(impl: Path, tests: Path, task: dict, tmp: Path) -> dict[str, str]:
    tj = tmp / f"{task['task_id']}.json"
    tj.write_text(json.dumps(task))
    xml = tmp / f"{task['task_id']}.xml"
    env = dict(os.environ, COORDBENCH_TASK=str(tj), PYTHONPATH=str(impl))
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-x" if False else "-q", "-p", "no:cacheprovider",
                    f"--junitxml={xml}", str(tests)], env=env, cwd=tmp, capture_output=True, timeout=600)
    res = {}
    for tc in ET.parse(xml).getroot().iter("testcase"):
        name = f"{tc.get('classname').split('.')[-1]}::{tc.get('name')}"
        bad = tc.find("failure") if tc.find("failure") is not None else tc.find("error")
        if bad is not None:
            res[name] = (bad.get("message") or "").splitlines()[0][:200] if bad.get("message") else "error"
        elif tc.find("skipped") is not None:
            res[name] = "SKIP"
        else:
            res[name] = "PASS"
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--impl", required=True)
    ap.add_argument("--domain", default="d1_rental")
    ap.add_argument("--allowed", required=True)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--json", help="write raw results here")
    a = ap.parse_args()
    dom = load_domain(a.domain)
    allowed = [r.strip() for r in a.allowed.split(",") if r.strip()]
    tests = ROOT / "domains" / a.domain / "tests"
    agg = collections.defaultdict(lambda: collections.Counter())
    msgs = {}
    raw = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for i, S in enumerate(configs(dom, allowed, a.n, a.seed)):
            C = dom.sample_constants(random.Random(a.seed * 1000 + i))
            task = {"task_id": f"cfg{i}", "domain": a.domain, "requirements": sorted(S),
                    "invariants": dom.INVARIANTS, "constants": C}
            res = run_one(Path(a.impl), tests, task, tmp)
            raw.append({"requirements": sorted(S), "results": res})
            for t, r in res.items():
                agg[t]["PASS" if r == "PASS" else ("SKIP" if r == "SKIP" else "FAIL")] += 1
                if r not in ("PASS", "SKIP"):
                    msgs.setdefault(t, r)
            n_fail = sum(1 for r in res.values() if r not in ("PASS", "SKIP"))
            print(f"cfg{i}: {len(S)} reqs, {len(res)} tests, {n_fail} failing", flush=True)
    print("\nFAILING TESTS (fail/total runs):")
    for t, c in sorted(agg.items(), key=lambda kv: -kv[1]["FAIL"]):
        if c["FAIL"]:
            print(f"  {c['FAIL']}/{c['FAIL'] + c['PASS']}  {t}  -- {msgs.get(t, '')}")
    tot = sum(c["PASS"] + c["FAIL"] for c in agg.values()); f = sum(c["FAIL"] for c in agg.values())
    print(f"\ntotal test runs {tot}, failing {f}")
    if a.json:
        Path(a.json).write_text(json.dumps(raw, indent=1))


if __name__ == "__main__":
    main()
