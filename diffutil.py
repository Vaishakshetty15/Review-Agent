from __future__ import annotations

import difflib


def changed_line_numbers(base_text: str, head_text: str) -> set[int]:
    """1-based new-side line numbers that were added or modified vs base."""
    base_lines = base_text.splitlines()
    head_lines = head_text.splitlines()
    sm = difflib.SequenceMatcher(a=base_lines, b=head_lines, autojunk=False)
    changed: set[int] = set()
    for tag, _i1, _i2, j1, j2 in sm.get_opcodes():
        if tag in ("replace", "insert"):
            changed.update(range(j1 + 1, j2 + 1))  # j is 0-based -> 1-based
    return changed
