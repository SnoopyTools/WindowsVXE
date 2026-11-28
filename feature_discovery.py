"""Read-only indexed impact discovery. Suggestions are never automatic deletions."""
from pathlib import Path
from remote_index_window import load_index
from semantic_removal import SUFFIXES


def discover(root, index, selections):
    root = Path(root).resolve()
    hashes, valid, rows = load_index(index, root)
    sources = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p.suffix.lower() in SUFFIXES and '.git' not in p.relative_to(root).parts}
    if sources - hashes.keys() or not all(valid.values()):
        raise ValueError('Incomplete or stale compiler index; rebuild before discovery.')
    ranges = {}
    for name, first, last in selections:
        if name not in hashes or not 1 <= first <= last <= len((root/name).read_text(encoding='utf-8').splitlines()):
            raise ValueError('Invalid selected range')
        ranges.setdefault(name, []).append((first, last))
    if not ranges:
        raise ValueError('Select at least one range')
    def inside(r):
        return any(a <= r['line'] <= b for a,b in ranges.get(r['file'], []))
    groups = {}
    for r in rows:
        groups.setdefault(r['usr'], []).append(r)
    result = []
    for usr, occurrences in groups.items():
        declarations = [r for r in occurrences if r['roles'] & 3]
        references = [r for r in occurrences if not r['roles'] & 3]
        selected = [r for r in occurrences if inside(r)]
        if not selected:
            continue
        remaining = [r for r in occurrences if not inside(r)]
        if any(inside(r) for r in declarations):
            kind = 'Surviving occurrence' if remaining else 'Selected symbol'
            locations = remaining or selected
        elif declarations and references and all(inside(r) for r in references):
            kind = 'Potential orphan (review only)'; locations = declarations
        elif declarations:
            kind = 'Shared dependency'; locations = remaining
        else:
            kind = 'External or unindexed declaration'; locations = selected
        for r in locations:
            result.append((kind,r['name'],r['file'],r['line'],r['column'],usr))
    return sorted(set(result))
