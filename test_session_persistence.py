"""Undo history across restarts and recovery of unsaved edits after a crash."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workspace_store import WorkspaceStore
from session_persistence import History

HERE = Path(__file__).resolve().parent


class StoreLevel(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        src = base / 'src'
        src.mkdir()
        (src / 'A.swift').write_text('let a = 1\n')
        self.store = WorkspaceStore(base / 'data')
        self.root = self.store.create(src)
        self.file = self.root / 'A.swift'

    def tearDown(self):
        self.tmp.cleanup()

    def test_history_round_trip(self):
        h = History([], lambda items: self.store.save_history(self.root, items))
        h.append({self.file: (b'let a = 1\n', b'let a = 2\n')})
        h.append({self.file: (b'let a = 2\n', b'let a = 3\n')})
        loaded = self.store.load_history(self.root)
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[-1][self.file], (b'let a = 2\n', b'let a = 3\n'))
        h.pop()
        self.assertEqual(len(self.store.load_history(self.root)), 1)

    def test_damaged_history_is_ignored(self):
        (self.root.parent / 'history.json').write_text('{not json')
        self.assertEqual(self.store.load_history(self.root), [])

    def test_unsafe_paths_rejected(self):
        (self.root.parent / 'history.json').write_text('{"version":1,"entries":[{"../evil.swift":["YQ==","Yg=="]}]}')
        self.assertEqual(self.store.load_history(self.root), [])

    def test_drafts(self):
        raw = self.file.read_bytes()
        self.store.save_draft(self.root, self.file, raw, 'let a = 99\n')
        text, same = self.store.draft_for(self.root, self.file, raw)
        self.assertEqual(text, 'let a = 99\n')
        self.assertTrue(same)
        self.assertIsNone(self.store.draft_for(self.root, self.file, b'let a = 99\n'))   # already saved
        self.store.clear_draft(self.root, self.file)
        self.assertIsNone(self.store.draft_for(self.root, self.file, raw))


GUI = r'''
import sys, tempfile
from pathlib import Path
import tkinter as tk
from studio import Studio
from workspace_store import WorkspaceStore
import session_persistence

base = Path(tempfile.mkdtemp()); src = base / 'src'; src.mkdir()
(src / 'A.swift').write_text('import SwiftUI\nstruct A: View { var body: some View { Text("One") } }\n')
store = WorkspaceStore(base / 'data'); store.acquire()

# session 1: a reviewed edit, then unsaved typing, then a "crash" (no close)
r = tk.Tk(); s = Studio(r, store); s.ios_enabled.set(False)
s.import_project(src); root = s.root; p = s.path
assert s.change(s.source().replace('One', 'Two'))
s.editor.insert('end', '// typed but never saved\n')
session_persistence.write_draft(s)
del s, r

# session 2: reopen the same working copy
r = tk.Tk(); s = Studio(r, store); s.ios_enabled.set(False)
s.activate_root(root)
assert len(s.history) == 1, len(s.history)
assert '// typed but never saved' in s.source(), s.source()
s.reload_source()                       # discard the restored draft (askyesno -> True)
s.undo()
assert 'Text("One")' in p.read_text(), p.read_text()
assert len(store.load_history(root)) == 0
assert (src / 'A.swift').read_text().count('One') == 1        # original untouched
print('PERSISTENCE OK')
'''


class AcrossRestart(unittest.TestCase):
    def test_undo_and_draft_survive_restart(self):
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join([str(HERE / 'tests_support' / 'headless_tk'), str(HERE)])
        r = subprocess.run([sys.executable, '-c', GUI], cwd=HERE, env=env, capture_output=True, text=True, timeout=120)
        self.assertIn('PERSISTENCE OK', r.stdout, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
