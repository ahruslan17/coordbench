"""Evaluation package for track Б archives (E15).

The package reads completed run archives only. It never calls a model and never
writes into an archive: grading, auditing and token collection all happened
before the archive was completed.
"""

from __future__ import annotations

__all__ = ["tokens", "metrics", "clones", "collect"]
