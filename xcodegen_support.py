"""XcodeGen (project.yml) support.

Many projects commit only an XcodeGen spec and generate the .xcodeproj at build
time. Studio treats such a spec as a buildable project: the GitHub workflows run
`xcodegen generate` on the Mac before building, and the scheme defaults to each
application target (XcodeGen writes one when the target has `scheme:`; otherwise
xcodebuild auto-creates schemes for targets).

The spec is read with a small indentation-based reader so the Windows app needs
no YAML library. Only the keys needed here are read: top-level `name`, and
`targets.<name>.type` / `.platform` / `.scheme`, plus top-level `schemes`.
"""
from pathlib import Path

SPEC_NAMES = ('project.yml', 'project.yaml')


def is_spec(path):
    return Path(path).name in SPEC_NAMES


def _top_level(lines):
    """Yield (key, value, block_lines) for unindented `key: value` entries."""
    current = None
    for raw in lines:
        line = raw.split('#', 1)[0].rstrip() if '#' in raw and not raw.strip().startswith(('"', "'")) else raw.rstrip()
        if not line.strip():
            if current:
                current[2].append(line)
            continue
        if not line.startswith((' ', '\t', '-')) and ':' in line:
            if current:
                yield current
            key, value = line.split(':', 1)
            current = [key.strip(), value.strip(), []]
        elif current:
            current[2].append(line)
    if current:
        yield current


def _children(block):
    """Direct children of a block: (key, value, sub_lines) at the block's first indentation."""
    indent = None
    current = None
    for line in block:
        if not line.strip():
            continue
        width = len(line) - len(line.lstrip())
        if indent is None:
            indent = width
        if width == indent and ':' in line and not line.lstrip().startswith('-'):
            if current:
                yield current
            key, value = line.strip().split(':', 1)
            current = [key.strip().strip('"\''), value.strip(), []]
        elif width > indent and current:
            current[2].append(line)
    if current:
        yield current


def spec_info(path):
    """Return {'name': str, 'apps': [target names], 'schemes': [scheme names]}."""
    text = Path(path).read_text(encoding='utf-8', errors='replace')
    info = {'name': '', 'apps': [], 'schemes': []}
    for key, value, block in _top_level(text.splitlines()):
        if key == 'name':
            info['name'] = value.strip('"\'')
        elif key == 'targets':
            for tname, _, sub in _children(block):
                fields = {k: v for k, v, _ in _children(sub)}
                if fields.get('type', '').strip('"\'') in ('application', 'app'):
                    info['apps'].append(tname)
                    if 'scheme' in fields:
                        info['schemes'].append(tname)
        elif key == 'schemes':
            info['schemes'] += [k for k, _, _ in _children(block)]
    # schemes for app targets first, then any other declared schemes
    ordered = [s for s in info['apps'] if s in info['schemes']] + [s for s in info['schemes'] if s not in info['apps']]
    info['schemes'] = ordered or list(info['apps'])
    return info


def specs(root):
    root = Path(root)
    out = []
    for p in sorted(root.rglob('*')):
        if p.is_file() and is_spec(p) and not any(part in ('.build', 'DerivedData', 'Pods', '.git') for part in p.relative_to(root).parts):
            out.append(p.relative_to(root).as_posix())
    return out
