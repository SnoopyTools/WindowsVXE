"""Drive the real Studio window logic with a headless Tk stand-in.

Runs in a subprocess so the stand-in never shadows a real tkinter. This
checks the wiring (open project, draw, select, remove, undo, run-mode taps,
context menu, legacy fallback); real Tk drawing is covered by gui_smoke.py
on the Windows CI runner.
"""
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = r'''
import sys, shutil
from pathlib import Path
import tkinter as tk
import ios_panel
from studio import Studio

class E:
    def __init__(s, x, y): s.x, s.y, s.x_root, s.y_root = x, y, x, y

fixture = Path(sys.argv[1])
original = (fixture / 'App.swift').read_bytes()
r = tk.Tk(); s = Studio(r)
s.import_project(fixture)
assert s.path and s.path.name == 'App.swift', s.path
s.ios.screen = 'RootTabs'; s.draw()
assert s.ios_active, s.status.get()
assert 'Home' in s.preview.texts() and 'Tapped 0 times' in s.preview.texts(), s.preview.texts()[:20]

def canvas_point(text):
    ox, oy, sc = s.ios_geom
    for hx, hy, hw, hh, n in reversed(s.ios.frame.hits):
        if not isinstance(n, tuple) and n.text == text:
            return ox + (hx + hw / 2) * sc, oy + (hy + hh / 2) * sc
    raise AssertionError('not drawn: ' + text)

# design-mode selection maps to exact source
s.preview.fire('<Button-1>', E(*canvas_point('Show sheet')))
assert s.ios.selected is not None and s.ios.selected.text == 'Show sheet'
src = s.source(); n = s.ios.selected
assert src[n.start:n.end].startswith('Button("Show sheet")'), src[n.start:n.end]

# exact removal through approve/undo
ios_panel.confirm_diff = lambda *a, **k: True
s.remove()
assert 'Button("Show sheet")' not in s.source()
assert 'struct SheetContent' in s.source()
s.undo()
assert 'Button("Show sheet")' in s.source()

# context menu offers removal and presentations
tk.LAST_POPUP.clear()
s.preview.fire('<Button-3>', E(*canvas_point('Delete everything')))
labels = [l for l, _ in tk.LAST_POPUP[-1].entries]
assert 'Remove from screen…' in labels, labels

# presentations list
assert any('alert' in x for x in s.ios_pres.items), s.ios_pres.items
s.ios_pres.sel = (next(i for i, x in enumerate(s.ios_pres.items) if 'alert' in x),)
ios_panel.show_presentation(s)
assert 'Delete everything?' in s.preview.texts()
s.ios.dismiss(); s.draw()

# run mode taps
s.set_mode(True)
s.ios.screen = 'RootTabs'; s.draw()
s.preview.fire('<Button-1>', E(*canvas_point('Tapped 0 times')))
assert 'Tapped 1 times' in s.preview.texts(), s.status.get()

# legacy renderer still available
s.set_mode(False); s.ios_enabled.set(False); s.draw()
assert not s.ios_active

# original project untouched
assert (fixture / 'App.swift').read_bytes() == original
print('HEADLESS GUI OK')
'''


class HeadlessGUI(unittest.TestCase):
    def test_studio_wiring(self):
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join([str(HERE / 'tests_support' / 'headless_tk'), str(HERE)])
        r = subprocess.run([sys.executable, '-c', SCRIPT, str(HERE / 'tests_fixtures' / 'InteractiveApp')],
                           cwd=HERE, env=env, capture_output=True, text=True, timeout=120)
        self.assertIn('HEADLESS GUI OK', r.stdout, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
