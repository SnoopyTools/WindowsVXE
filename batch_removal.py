"""Explicit multi-file line-range deletion; never infer runtime reachability."""
from pathlib import Path
from semantic_removal import verify


def plan(root, selections, index):
    root = Path(root).resolve()
    groups = {}
    for name, first, last in selections:
        p = root / name
        if p.suffix.lower() != '.swift' or not p.resolve().is_relative_to(root) or p.is_symlink() or p.resolve() != p:
            raise ValueError('Only regular Swift files inside the working copy are supported')
        groups.setdefault(p, []).append((first,last))
    if not groups:
        raise ValueError('Select at least one range')
    changes = {}
    for p, ranges in groups.items():
        old = p.read_text(encoding='utf-8'); lines = old.splitlines(keepends=True)
        previous = len(lines)+1
        for first,last in sorted(ranges, reverse=True):
            if not 1 <= first <= last < previous:
                raise ValueError('Invalid or overlapping line ranges: '+p.name)
            del lines[first-1:last]; previous = first
        changes[p] = (old,''.join(lines))
    return changes, verify(root,index,changes)
