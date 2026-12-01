"""What ran / State / Console panels wired into the Studio window (headless Tk stand-in)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = r'''
import sys
from pathlib import Path
import tkinter as tk
import ios_panel, run_panels
from studio import Studio

class E:
    def __init__(s, x, y): s.x, s.y, s.x_root, s.y_root = x, y, x, y

fixture = Path(sys.argv[1])
originals = {p.name: p.read_bytes() for p in fixture.glob('*.swift')}
r = tk.Tk(); s = Studio(r)
s.import_project(fixture)

def open_file(name):
    item = next(i for i, p in s.mapping.items() if p.name == name)
    s.files.selection_set(item); s.load()

def point(text):
    ox, oy, sc = s.ios_geom
    for hx, hy, hw, hh, n in reversed(s.ios.frame.hits):
        if not isinstance(n, tuple) and n.text == text:
            return ox + (hx + hw / 2) * sc, oy + (hy + hh / 2) * sc
    raise AssertionError('not drawn: ' + text + ' in ' + str(s.preview.texts()[:30]))

open_file('TodoApp.swift')
s.ios.screen = 'ContentView'
s.set_mode(True); s.ios.screen = 'ContentView'; s.draw()
assert s.ios_active, s.status.get()
assert 'Left: 1' in s.preview.texts(), s.preview.texts()[:30]
assert 'Screen appeared: ContentView' in s.ios_ran.content, s.ios_ran.content[:300]

# tap runs the view model and fills the panels
s.preview.fire('<Button-1>', E(*point('Add')))
assert 'Bread' in s.preview.texts() and 'Left: 2' in s.preview.texts(), s.preview.texts()[:30]
ran = s.ios_ran.content
assert ran.startswith('Tap: Button “Add”'), ran[:200]
assert '▸ TodoStore.add(_:)' in ran and '▸ TodoStore.log(_:)' in ran, ran
assert 'ContentView.count:  0 → 1' in ran, ran
assert '› log: added Bread' in ran, ran
rows = {s.ios_state.item(i)['text']: s.ios_state.item(i)['values'][0] for i in s.ios_state.get_children()}
assert rows['ContentView.count'] == '1' and rows['TodoStore.message'] == '"added Bread"', rows
assert '› log: added Bread' in s.ios_console.content and 'TodoApp.swift:55' in s.ios_console.content, s.ios_console.content

# "✎ edit" link opens the function in the editor
label, fn = next(l for l in s.ios_links if l[0] == '✎ edit')
assert fn() is True and s.path.name == 'TodoApp.swift'

# older taps collapse; show ▸ expands
s.preview.fire('<Button-1>', E(*point('Filter')))
assert 'To do' in s.preview.texts()
assert s.ios_ran.content.startswith('Tap: Button “Filter”')
assert 'show ▸' in [l for l, f in s.ios_links]
before = s.ios_ran.content.count('TodoStore.add(_:)')
next(f for l, f in s.ios_links if l == 'show ▸')()
assert s.ios_ran.content.count('TodoStore.add(_:)') > before

# edit a state value from the State tab
item = next(i for i in s.ios_state.get_children() if s.ios_state.item(i)['text'] == 'ContentView.draft')
s.ios_state.selection_set(item)
tk.DIALOG_ANSWERS['askstring'] = 'Jam'
run_panels.edit_state(s)
s.preview.fire('<Button-1>', E(*point('Add')))
assert 'Jam' in s.preview.texts(), s.preview.texts()

# inspect only: shows what would run, changes nothing
s.ios_inspect_only.set(True); run_panels._toggle_inspect(s)
state_before = dict(s.ios.state)
s.preview.fire('<Button-1>', E(*point('Clear')))
assert s.ios.state == state_before
assert s.ios_ran.content.startswith('Would run: Button “Clear”'), s.ios_ran.content[:100]
s.ios_inspect_only.set(False); run_panels._toggle_inspect(s)

# console link into another file keeps the phone on its screen
open_file('Detail.swift')
assert s.ios.screen == 'DetailView', s.ios.screen
assert 'loaded detail' in s.ios_console.content
s.draw()
label, fn = next(l for l in s.ios_console_links if l[0] == 'TodoApp.swift:55')
assert fn() is True
assert s.path.name == 'TodoApp.swift' and s.ios.screen == 'DetailView', (s.path, s.ios.screen)

# reset state
run_panels.reset_state(s)
s.draw()
assert 'Volume 5' in s.preview.texts(), s.preview.texts()

# design mode: selecting a button shows what it would run
s.set_mode(False); s.ios.screen = 'ContentView'; s.draw()
s.preview.fire('<Button-1>', E(*point('Add')))
assert s.ios.selected is not None and s.ios.selected.text == 'Add'
assert s.ios_ran.content.startswith('Would run: Button “Add”'), s.ios_ran.content[:100]

for p in fixture.glob('*.swift'):
    assert p.read_bytes() == originals[p.name], p
print('RUN PANELS OK')
'''


class RunPanels(unittest.TestCase):
    def test_panels(self):
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join([str(HERE / 'tests_support' / 'headless_tk'), str(HERE)])
        r = subprocess.run([sys.executable, '-c', SCRIPT, str(HERE / 'tests_fixtures' / 'RuntimeApp')],
                           cwd=HERE, env=env, capture_output=True, text=True, timeout=120)
        self.assertIn('RUN PANELS OK', r.stdout, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
