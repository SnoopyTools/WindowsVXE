"""Per-user projects, durable settings and conservative interrupted-edit recovery."""
import base64
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid

from project_tools import working_copy
import removal_engine


def data_home():
    if os.name == 'nt':
        return Path(os.environ.get('LOCALAPPDATA', str(Path.home() / 'AppData/Local'))) / 'VisualXcodeStudio'
    return Path(os.environ.get('XDG_DATA_HOME', str(Path.home() / '.local/share'))) / 'VisualXcodeStudio'


def atomic_write(path, data):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('Refusing symbolic link')
    fd, name = tempfile.mkstemp(prefix='.vxs-save-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        if path.exists(): os.chmod(name, stat.S_IMODE(path.stat().st_mode))
        os.replace(name, path)
        # Directory fsync is available on POSIX; Windows has no equivalent here.
        if os.name != 'nt':
            try:
                fd = os.open(path.parent, os.O_RDONLY)
                try: os.fsync(fd)
                finally: os.close(fd)
            except OSError: pass
    finally:
        Path(name).unlink(missing_ok=True)


def write_json(path, obj):
    atomic_write(path, json.dumps(obj, ensure_ascii=False, indent=2).encode('utf-8'))


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


class WorkspaceStore:
    def __init__(self, home=None):
        self.home = Path(home or data_home()).resolve()
        self.projects = self.home / 'projects'
        self.projects.mkdir(parents=True, exist_ok=True)
        self._lock = None

    def acquire(self):
        if self._lock: return
        f = (self.home / 'studio.lock').open('a+b')
        try:
            if not f.seek(0, 2): f.write(b'0'); f.flush()
            f.seek(0)
            if os.name == 'nt':
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close(); raise RuntimeError('Visual Xcode Studio is already using this workspace directory')
        self._lock = f

    def close(self):
        if self._lock: self._lock.close(); self._lock = None

    def create(self, source, label=None, origin=None):
        source = Path(source).absolute()
        if self.projects.is_relative_to(source.resolve()):raise ValueError('Cannot import a folder containing the workspace storage directory')
        root = working_copy(source, parent_dir=self.projects)
        try:
            original=Path(origin or source).resolve()
            write_json(root.parent / 'workspace.json', {'version': 1, 'label': str(label or source.name)[:200], 'origin': str(original), 'origin_dir': original.is_dir()})
        except Exception:
            import shutil
            shutil.rmtree(root.parent, ignore_errors=True); raise
        return root

    def _root(self, root):
        root = Path(root).absolute()
        if root.resolve() != root or root.name != 'project' or root.parent.parent != self.projects or not root.is_dir():
            raise ValueError('Not a managed workspace')
        return root

    def list_projects(self):
        rows = []
        for folder in self.projects.iterdir():
            try:
                root = self._root(folder / 'project')
                meta = read_json(folder / 'workspace.json')
                if meta.get('version') != 1 or not isinstance(meta.get('label'), str): continue
                rows.append((meta['label'], root, (folder / 'pending.json').exists()))
            except (OSError, ValueError, AttributeError): continue
        return sorted(rows, key=lambda row: (row[0].casefold(), str(row[1])))

    def check_export(self, root, destination):
        root=self._root(root); dest=Path(destination).resolve()
        if dest.is_relative_to(self.home):raise ValueError('Export outside Studio working-copy storage')
        meta=read_json(root.parent/'workspace.json'); origin=meta.get('origin')
        if origin:
            original=Path(origin)
            if dest==original or (meta.get('origin_dir') and dest.is_relative_to(original)):
                raise ValueError('Export would modify the original imported project')
        return dest

    def settings(self):
        try:
            value = read_json(self.home / 'settings.json')
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError): return {}

    def save_settings(self, geometry, validate):
        # Explicit allowlist: credentials and project source never enter settings.
        if not re.fullmatch(r'\d+x\d+[+-]\d+[+-]\d+', geometry): geometry = '1440x900+0+0'
        write_json(self.home / 'settings.json', {'geometry': geometry, 'validate': bool(validate)})

    def _target(self, root, relative):
        if not isinstance(relative, str): raise ValueError('Invalid recovery path')
        p = root / relative
        if p.resolve() != p or not p.is_relative_to(root) or not p.is_file():
            raise ValueError('Unsafe or missing recovery path: ' + relative)
        return p

    def apply(self, root, changes, exact=None):
        root = self._root(root); journal = root.parent / 'pending.json'
        if journal.exists(): raise RuntimeError('Unresolved interrupted transaction; reopen workspace to recover')
        for p in changes:
            self._target(root, Path(p).absolute().relative_to(root).as_posix())
        def prepared(staged):
            rows = []
            for p, old, _, new, backup, pending in staged:
                self._target(root, p.relative_to(root).as_posix())
                rows.append({'path': p.relative_to(root).as_posix(), 'old': base64.b64encode(old).decode(),
                             'new': base64.b64encode(new).decode(), 'temps': [x.relative_to(root).as_posix() for x in (backup, pending)]})
            write_json(journal, {'version': 1, 'files': rows})
        try:
            result=removal_engine.apply(changes, prepared=prepared, exact=exact)
        except BaseException:
            # Do not discard evidence if any source has unknown contents.
            if journal.exists():
                try:
                    rows = self._rows(root, journal)
                    if all(p.read_bytes() == old for p, old, _, _ in rows): self._finish(journal, rows)
                except Exception: pass
            raise
        journal.unlink(missing_ok=True)
        return result

    def _rows(self, root, journal):
        obj = read_json(journal)
        if obj.get('version') != 1 or not isinstance(obj.get('files'), list): raise ValueError('Invalid recovery journal')
        rows = []; seen = set()
        for entry in obj['files']:
            p = self._target(root, entry['path']); old = base64.b64decode(entry['old'], validate=True); new = base64.b64decode(entry['new'], validate=True)
            if p in seen: raise ValueError('Duplicate recovery path')
            seen.add(p); temps = []
            for rel, content in zip(entry['temps'], (old, new), strict=True):
                t = root / rel
                if t.parent != p.parent or not t.name.startswith('.vxs-edit-') or t.resolve() != t:
                    raise ValueError('Unsafe staged file')
                if t.exists() and (not t.is_file() or t.read_bytes() != content): raise ValueError('Changed staged file')
                temps.append(t)
            rows.append((p, old, new, temps))
        return rows

    def _finish(self, journal, rows):
        for _, _, _, temps in rows:
            for t in temps: t.unlink(missing_ok=True)
        journal.unlink()

    def recover(self, root):
        root = self._root(root); journal = root.parent / 'pending.json'
        if not journal.exists(): return 0
        rows = self._rows(root, journal)
        # Check ALL files before any restoration. Never overwrite unrelated edits.
        if any(p.read_bytes() not in (old, new) for p, old, new, _ in rows):
            raise RuntimeError('Recovery conflict: source changed outside Studio; journal retained at '+str(journal))
        for p, old, new, _ in rows:
            current = p.read_bytes()
            if current not in (old, new): raise RuntimeError('Recovery conflict; journal retained')
            if current != old: atomic_write(p, old)
        self._finish(journal, rows)
        return len(rows)


# ---------------------------------------------------------------- persistent undo and drafts (v1.0 RC2)
MAX_HISTORY = 100
MAX_HISTORY_BYTES = 40 * 1024 * 1024


def _rel(root, p):
    p = Path(p).absolute()
    rel = p.relative_to(root).as_posix()
    if '..' in Path(rel).parts:
        raise ValueError('Unsafe history path')
    return rel


def _store_root(self, root):
    return self._root(root)


def save_history(self, root, history):
    """Persist reviewed undo entries ({path: (old_bytes, new_bytes)}) for this workspace."""
    root = self._root(root)
    rows, total = [], 0
    for entry in list(history)[-MAX_HISTORY:]:
        if not isinstance(entry, dict):
            continue
        row = {}
        for p, (old, new) in entry.items():
            old = old.encode('utf-8') if isinstance(old, str) else bytes(old)
            new = new.encode('utf-8') if isinstance(new, str) else bytes(new)
            row[_rel(root, p)] = [base64.b64encode(old).decode(), base64.b64encode(new).decode()]
            total += len(old) + len(new)
        rows.append(row)
    while rows and total > MAX_HISTORY_BYTES:
        dropped = rows.pop(0)
        total -= sum(len(base64.b64decode(o)) + len(base64.b64decode(n)) for o, n in dropped.values())
    write_json(root.parent / 'history.json', {'version': 1, 'entries': rows})


def load_history(self, root):
    root = self._root(root)
    try:
        obj = read_json(root.parent / 'history.json')
    except (OSError, ValueError):
        return []
    if obj.get('version') != 1 or not isinstance(obj.get('entries'), list):
        return []
    out = []
    for row in obj['entries']:
        try:
            entry = {}
            for rel, (old, new) in row.items():
                p = root / rel
                if p.resolve() != p or not p.is_relative_to(root):
                    raise ValueError('unsafe')
                entry[p] = (base64.b64decode(old, validate=True), base64.b64decode(new, validate=True))
            out.append(entry)
        except Exception:
            continue          # skip damaged entries rather than refusing the workspace
    return out


def save_draft(self, root, path, base_bytes, text):
    """Keep the unsaved editor buffer so a crash cannot lose it."""
    import hashlib
    root = self._root(root)
    drafts_file = root.parent / 'drafts.json'
    try:
        drafts = read_json(drafts_file)
        if not isinstance(drafts, dict):
            drafts = {}
    except (OSError, ValueError):
        drafts = {}
    drafts[_rel(root, path)] = {'base': hashlib.sha256(base_bytes or b'').hexdigest(), 'text': text}
    write_json(drafts_file, drafts)


def clear_draft(self, root, path):
    root = self._root(root)
    drafts_file = root.parent / 'drafts.json'
    try:
        drafts = read_json(drafts_file)
    except (OSError, ValueError):
        return
    if isinstance(drafts, dict) and drafts.pop(_rel(root, path), None) is not None:
        if drafts:
            write_json(drafts_file, drafts)
        else:
            drafts_file.unlink(missing_ok=True)


def draft_for(self, root, path, current_bytes):
    """Return (text, same_base) for a stored draft that differs from the file, else None."""
    import hashlib
    root = self._root(root)
    try:
        drafts = read_json(root.parent / 'drafts.json')
        d = drafts.get(_rel(root, path)) if isinstance(drafts, dict) else None
    except (OSError, ValueError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get('text'), str):
        return None
    current_text = current_bytes.decode('utf-8', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
    if d['text'] == current_text:
        return None
    return d['text'], d.get('base') == hashlib.sha256(current_bytes).hexdigest()


WorkspaceStore.save_history = save_history
WorkspaceStore.load_history = load_history
WorkspaceStore.save_draft = save_draft
WorkspaceStore.clear_draft = clear_draft
WorkspaceStore.draft_for = draft_for
