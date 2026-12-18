"""Host-side grading (E12.5): hidden tests in an offline container.

The modules here are used by ``sandbox/grade.py`` only:

- ``tree``     unpack the archive, build the grading tree, integrity checks;
- ``commands`` the commands run inside the grading container and their docker argv;
- ``report``   turn pytest plugin output into ``grade.json``;
- ``cb_markers`` a self-contained pytest plugin copied into the grading tree.

Python 3.11+ standard library only (pytest is used inside the container).
"""

from __future__ import annotations


class GradeError(RuntimeError):
    """Grading cannot start or cannot finish; the archive is left untouched."""


__all__ = ["GradeError"]
