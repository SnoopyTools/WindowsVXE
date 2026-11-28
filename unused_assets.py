"""Find asset-catalog entries nothing references, and remove them reversibly.

Only sets inside .xcassets catalogs are considered (image, color, symbol and
data sets). App icons and the accent colour are always kept. Loose files are
never touched because the Xcode project file references them.

An asset counts as used if any of these mention it:
  * a Swift string literal equal to its name (Image("x"), UIImage(named: "x"),
    Color("x"), Bundle lookups ...), found with the real Swift lexer so
    comments do not count;
  * an interpolated literal whose fixed prefix matches ("icon_\\(n)") — dynamic
    names are treated as used rather than guessed;
  * Xcode's generated asset symbols (Image(.myIcon), Color(.brandBlue));
  * any storyboard, xib, plist, project, Objective-C or config file.
When in doubt the asset is kept. Removal moves the set folders outside the
working copy (they are not exported) and can be restored.
"""
import json
import re
import shutil
import time
from pathlib import Path

from swift_lexer import tokenize, LexError

SET_SUFFIXES = {'.imageset': 'Image', '.colorset': 'Color', '.symbolset': 'Symbol', '.dataset': 'Data'}
ALWAYS_KEEP = {'AccentColor', 'AppIcon', 'LaunchImage', 'LaunchScreenBackground'}
TEXT_SUFFIXES = {'.storyboard', '.xib', '.plist', '.pbxproj', '.m', '.mm', '.h', '.c', '.xcconfig', '.strings',
                 '.entitlements', '.json', '.yml', '.yaml', '.xcstrings', '.intentdefinition', '.html', '.js'}
SKIP_DIRS = {'.git', '.build', 'DerivedData', 'Pods', 'Carthage', '__MACOSX'}
ASSET_CALLS = {'Image', 'UIImage', 'Color', 'UIColor', 'NSImage', 'NSColor', 'NSDataAsset', 'ImageResource',
               'ColorResource', 'SKTexture', 'SKSpriteNode', 'CIImage'}
ASSET_LABELS = {'named', 'image', 'imageName', 'resource', 'assetName', 'imageNamed'}


def _skip(p):
    return any(part in SKIP_DIRS for part in p.parts)


def asset_sets(root):
    """Yield (name, kind, folder, bytes) for every set in every catalog."""
    root = Path(root)
    out = []
    for catalog in sorted(root.rglob('*.xcassets')):
        if _skip(catalog.relative_to(root)) or not catalog.is_dir():
            continue
        for folder in sorted(catalog.rglob('*')):
            if not folder.is_dir() or folder.suffix not in SET_SUFFIXES:
                continue
            # namespaces: parent groups with "provides-namespace": true prefix the name
            parts = []
            parent = folder.parent
            while parent != catalog:
                try:
                    meta = json.loads((parent / 'Contents.json').read_text(encoding='utf-8'))
                    if (meta.get('properties') or {}).get('provides-namespace'):
                        parts.insert(0, parent.name)
                except (OSError, ValueError):
                    pass
                parent = parent.parent
            name = '/'.join(parts + [folder.stem])
            size = sum(f.stat().st_size for f in folder.rglob('*') if f.is_file())
            out.append((name, SET_SUFFIXES[folder.suffix], folder, size))
    return out


def _camel(name):
    """Xcode's generated asset symbol name: 'my-icon_Blue' -> 'myIconBlue'."""
    words = [w for w in re.split(r'[^0-9A-Za-z]+', name.split('/')[-1]) if w]
    if not words:
        return ''
    first = words[0]
    first = first[0].lower() + first[1:] if not first.isupper() else first.lower()
    return first + ''.join(w[0].upper() + w[1:] for w in words[1:])


def references(root):
    """Collect evidence of asset usage across the project."""
    root = Path(root)
    literals, prefixes, idents, blobs = set(), set(), set(), []
    patterns = []             # regexes from interpolated names passed to asset loaders
    for p in sorted(root.rglob('*')):
        if not p.is_file() or _skip(p.relative_to(root)) or '.xcassets' in str(p):
            continue
        try:
            if p.stat().st_size > 8 * 1024 * 1024:
                continue
            text = p.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        if p.suffix == '.swift':
            try:
                toks = tokenize(text)
            except LexError:
                blobs.append(text)          # unparseable: fall back to plain search
                continue
            for k, t in enumerate(toks):
                if t.kind == 'string':
                    if any(part[0] == 'expr' for part in t.parts):
                        first = t.parts[0]
                        if first[0] == 'lit' and first[1]:
                            prefixes.add(first[1])
                        lits = [part[1] for part in t.parts if part[0] == 'lit']
                        if _asset_context(toks, k) or any('/' in x for x in lits):
                            rx = ''.join(re.escape(part[1]) if part[0] == 'lit' else '.+' for part in t.parts)
                            if rx.strip('.+'):           # ignore patterns with no fixed text at all
                                patterns.append(re.compile(rx))
                            else:
                                prefixes.add('')
                    else:
                        literals.add(t.text)
                elif t.kind == 'ident':
                    idents.add(t.text)
        elif p.suffix.lower() in TEXT_SUFFIXES:
            blobs.append(text)
    return literals, prefixes, idents, blobs, patterns


def _asset_context(toks, k):
    """Is the string at toks[k] an argument of an asset-loading call?"""
    j = k - 1
    if j >= 0 and toks[j].text == ':' and j - 1 >= 0 and toks[j - 1].text in ASSET_LABELS:
        return True
    if j >= 0 and toks[j].text == '(' and j - 1 >= 0 and toks[j - 1].text in ASSET_CALLS:
        return True
    return False


def find_unused(root):
    """Return (unused, kept_count, notes). unused: list of dicts with name, kind, folder, size, reason."""
    sets = asset_sets(root)
    literals, prefixes, idents, blobs, patterns = references(root)
    big = '\n'.join(blobs)
    unused = []
    dynamic_any = '' in prefixes
    for name, kind, folder, size in sets:
        short = name.split('/')[-1]
        if short in ALWAYS_KEEP or name in ALWAYS_KEEP:
            continue
        if name in literals or short in literals:
            continue
        if any(pre and (name.startswith(pre) or short.startswith(pre)) for pre in prefixes):
            continue
        if any(p.fullmatch(name) or p.fullmatch(short) for p in patterns):
            continue
        camel = _camel(name)
        if (camel and camel in idents) or short in idents:
            continue
        if re.search(r'(?<![\w-])' + re.escape(short) + r'(?![\w-])', big):
            continue
        unused.append({'name': name, 'kind': kind, 'folder': folder, 'size': size,
                       'reason': 'no Swift literal, generated symbol, storyboard/xib, plist or project reference'})
    notes = []
    if dynamic_any:
        notes.append('Some Swift strings build names entirely at runtime (for example "\\(name)"); '
                     'those cannot be matched, so check the list before removing.')
    return unused, len(sets) - len(unused), notes


# ---------------------------------------------------------------- reversible removal
def trash_dir(root):
    return Path(root).parent / 'asset_trash'


def remove(root, items):
    """Move set folders out of the working copy. Returns the manifest path."""
    root = Path(root).resolve()
    stamp = time.strftime('%Y%m%d-%H%M%S') + f'-{int(time.time() * 1000) % 1000:03d}'
    dest_base = trash_dir(root) / stamp
    moved = []
    try:
        for it in items:
            folder = Path(it['folder']).resolve()
            if not folder.is_relative_to(root) or folder.suffix not in SET_SUFFIXES or '.xcassets' not in str(folder):
                raise ValueError('Refusing to move ' + str(folder))
            rel = folder.relative_to(root)
            target = dest_base / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(folder), str(target))
            moved.append(rel.as_posix())
    except Exception:
        for rel in moved:                      # put back anything already moved
            shutil.move(str(dest_base / rel), str(root / rel))
        raise
    manifest = dest_base / 'manifest.json'
    manifest.write_text(json.dumps({'version': 1, 'moved': moved}, indent=1), encoding='utf-8')
    return manifest


def removals(root):
    base = trash_dir(root)
    if not base.is_dir():
        return []
    out = []
    for m in sorted(base.glob('*/manifest.json'), reverse=True):
        try:
            data = json.loads(m.read_text(encoding='utf-8'))
            out.append((m, data.get('moved', [])))
        except (OSError, ValueError):
            continue
    return out


def restore(root, manifest):
    root = Path(root).resolve()
    manifest = Path(manifest)
    data = json.loads(manifest.read_text(encoding='utf-8'))
    base = manifest.parent
    for rel in data.get('moved', []):
        src, dst = base / rel, root / rel
        if dst.exists():
            raise ValueError(f'{rel} already exists in the project; not overwriting')
    for rel in data.get('moved', []):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(base / rel), str(root / rel))
    shutil.rmtree(base, ignore_errors=True)
    return len(data.get('moved', []))
