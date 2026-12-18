"""Domain-independent parts of the CoordBench task generator.

- template parsing and conditional rendering of spec sections;
- requirement subset selection under a dependency closure and a target coupling level.
"""
from __future__ import annotations

import itertools
import random
import re
from dataclasses import dataclass, field

SECTION_RE = re.compile(r"^@@ (\S+)\s*$", re.M)
COND_RE = re.compile(r"^\[\[([^\]]+)\]\]")
PLACEHOLDER_RE = re.compile(r"\{\{(\w+)\}\}")


def parse_sections(text: str) -> dict[str, str]:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    parts = SECTION_RE.split(text)
    # parts = [prefix, id1, body1, id2, body2, ...]
    return {parts[i]: parts[i + 1].strip("\n") for i in range(1, len(parts), 2)}


def _cond_holds(expr: str, selected: set[str]) -> bool:
    # "A|B" any, "A&B" all, "!A" negation; '&' binds tighter than '|'
    def atom(a: str) -> bool:
        a = a.strip()
        return (a[1:] not in selected) if a.startswith("!") else (a in selected)

    return any(all(atom(a) for a in conj.split("&")) for conj in expr.split("|"))


def render_section(body: str, selected: set[str], values: dict[str, str] | None, annotate: bool = False) -> str:
    """annotate=True: keep every conditional line with a readable '(only if ...)' prefix and keep placeholders
    verbatim -- used for the configurable validation implementation."""
    out = []
    for line in body.split("\n"):
        m = COND_RE.match(line)
        if m:
            if annotate:
                expr = m.group(1).replace("|", " or ").replace("&", " and ").replace("!", "not ")
                lead = re.match(r"^(\d+\. |- )?", line[m.end():]).group(0)
                line = lead + f"*(only if {expr})* " + line[m.end() + len(lead):]
            elif not _cond_holds(m.group(1), selected):
                continue
            else:
                line = line[m.end():]
        out.append(line)
    text = "\n".join(out)
    if annotate:
        return text

    def sub(m: re.Match) -> str:
        key = m.group(1)
        if key not in values:
            raise KeyError(f"no value for placeholder {{{{{key}}}}}")
        return str(values[key])

    text = PLACEHOLDER_RE.sub(sub, text)
    # renumber ordered lists that lost items through conditionals: "N. " at line start inside a block
    return _renumber_lists(text)


def _renumber_lists(text: str) -> str:
    lines = text.split("\n")
    counter = 0
    for i, line in enumerate(lines):
        m = re.match(r"^(\d+)\. ", line)
        if m:
            counter += 1
            lines[i] = f"{counter}. " + line[m.end():]
        elif not line.startswith((" ", "\t")):
            counter = 0
    return "\n".join(lines)


@dataclass
class Domain:
    reqs: dict[str, str]                      # id -> title
    requires: dict[str, list[list[str]]]      # id -> list of any-of groups (each group must be satisfied)
    edges: set[frozenset[str]] = field(default_factory=set)

    def closure(self, chosen: set[str], rng: random.Random) -> set[str]:
        s = set(chosen)
        changed = True
        while changed:
            changed = False
            for r in sorted(s):
                for group in self.requires.get(r, []):
                    if not any(g in s for g in group):
                        s.add(group[0] if len(group) == 1 else rng.choice(group))
                        changed = True
        return s

    def kappa(self, s: set[str]) -> float:
        n = len(s)
        if n < 2:
            return 0.0
        e = sum(1 for a, b in itertools.combinations(sorted(s), 2) if frozenset((a, b)) in self.edges)
        return e / (n * (n - 1) / 2)

    def sample_subsets(self, L: int, rng: random.Random, n: int = 4000) -> list[tuple[float, tuple[str, ...]]]:
        ids = sorted(self.reqs)
        seen = {}
        for _ in range(n):
            base = set(rng.sample(ids, L))
            s = self.closure(base, rng)
            # trim back to L while keeping closure valid: drop random roots that nothing requires
            tries = 0
            while len(s) > L and tries < 200:
                tries += 1
                victim = rng.choice(sorted(s))
                t = s - {victim}
                if self.closure(t, random.Random(0)) == t:
                    s = t
            if len(s) == L:
                key = tuple(sorted(s))
                seen[key] = self.kappa(s)
        return sorted((k, s) for s, k in seen.items())

    def pick(self, L: int, level: str, rng: random.Random) -> tuple[set[str], float]:
        """level in {low, mid, high}: tercile of the kappa distribution of valid subsets of size L."""
        pool = self.sample_subsets(L, rng)
        if not pool:
            raise ValueError(f"no valid subset of size {L}")
        k = len(pool)
        # contrast matters more than coverage: take the outer 15% for low/high and the middle 15% for mid
        q = max(1, round(0.15 * k))
        lo, hi = {"low": (0, q), "mid": ((k - q) // 2, (k + q) // 2), "high": (k - q, k)}[level]
        hi = max(hi, lo + 1)
        kap, s = pool[rng.randrange(lo, min(hi, k))]
        return set(s), kap
