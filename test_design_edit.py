"""Design edits: modifiers written into SwiftUI source in a sensible order, offset/RGB rendering, Design tab wiring."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import design_edit as D
from preview_controller import PreviewController

HERE = Path(__file__).resolve().parent
SRC = '''import SwiftUI
struct V: View {
    var body: some View {
        VStack {
            Text("Hello")
            Text("Styled")
                .font(.title)
                .foregroundColor(.red)
                .background(.yellow)
            Button("Go") { }.padding()
            Text("Name: \\(1 + 1)")
        }
    }
}
'''


def build(text):
    d = tempfile.mkdtemp()
    p = Path(d) / 'V.swift'
    p.write_text(text)
    c = PreviewController(); c.set_source(d, p, text); c.screen = 'V'; c.build(); c.render()
    return c


def node(c, label):
    return next(n for n in c.tree.walk() if n.text == label)


class DesignEditTests(unittest.TestCase):
    def test_reads_current_values(self):
        c = build(SRC)
        cur = D.current(SRC, node(c, 'Styled'))
        self.assertEqual((cur['fg'], cur['bg'], cur['text']), ('red', 'yellow', 'Styled'))
        self.assertEqual(D.current(SRC, node(c, 'Go'))['padding'], '16')
        self.assertIsNone(D.literal_label(SRC, node(c, 'Name: 2')))     # interpolated: not editable as text

    def test_adds_modifiers_in_order_and_renders_them(self):
        c = build(SRC)
        n = node(c, 'Hello')
        cur = D.current(SRC, n)
        new = dict(cur, text='Hi "there"', font_size='22', weight='bold', fg='#3366CC', bg='mint', padding='8',
                   radius='6', offset_x='5', offset_y='-3', width='200')
        out = D.apply(SRC, n, D.modifier_changes(cur, new), label=new['text'])
        chain = out[out.index('Text("Hi'):out.index('Text("Styled")')]
        order = ['.font(.system(size: 22))', '.fontWeight(.bold)', '.foregroundStyle(Color(red: 0.2, green: 0.4, blue: 0.8))',
                 '.padding(8)', '.frame(width: 200)', '.background(.mint)', '.cornerRadius(6)', '.offset(x: 5, y: -3)']
        pos = [chain.index(m) for m in order]
        self.assertEqual(pos, sorted(pos))
        self.assertIn('Text("Hi \\"there\\"")', out)
        p = node(build(out), 'Hi "there"').props
        self.assertEqual((p['font_size'], p['weight'], p['fg'], p['background_color'], p['offset'], p['width']),
                         (22, 'bold', '#3366CC', 'mint', (5, -3), 200))

    def test_replaces_and_removes_existing_modifiers(self):
        c = build(SRC)
        n = node(c, 'Styled')
        cur = D.current(SRC, n)
        out = D.apply(SRC, n, D.modifier_changes(cur, dict(cur, fg='blue', bg='', padding='12', opacity='0.5')))
        self.assertIn('.font(.title)\n                .foregroundStyle(.blue)\n                .padding(12)\n                .opacity(0.5)', out)
        self.assertNotIn('.background(.yellow)', out)
        self.assertNotIn('foregroundColor', out)

    def test_drag_accumulates_offset_and_resizes_frame(self):
        c = build(SRC)
        out = D.apply(SRC, node(c, 'Go'), D.drag_changes(SRC, node(c, 'Go'), 10, 20))
        self.assertIn('Button("Go") { }.padding().offset(x: 10, y: 20)', out)
        c2 = build(out)
        out2 = D.apply(out, node(c2, 'Go'), D.drag_changes(out, node(c2, 'Go'), 5, -25))
        self.assertIn('.offset(x: 15, y: -5)', out2)
        out3 = D.apply(out2, node(build(out2), 'Go'), D.drag_changes(out2, node(build(out2), 'Go'), 20, 10, resize=True, size=(60, 40)))
        self.assertIn('.frame(width: 80, height: 50)', out3)
        self.assertLess(out3.index('.frame('), out3.index('.offset('))

    def test_refuses_edits_that_break_the_source(self):
        c = build(SRC)
        with self.assertRaises(ValueError):
            D.apply(SRC, node(c, 'Hello'), {'padding': '('})

    def test_offset_moves_drawing_not_layout(self):
        base = build(SRC)
        moved_src = SRC.replace('Text("Hello")', 'Text("Hello").offset(x: 30, y: 12)')
        moved = build(moved_src)
        def box(c, label):
            return next((hx, hy) for hx, hy, hw, hh, n in c.frame.hits if n.text == label)
        bx, by = box(base, 'Hello'); mx, my = box(moved, 'Hello')
        self.assertEqual((round(mx - bx), round(my - by)), (30, 12))
        self.assertEqual(box(base, 'Styled'), box(moved, 'Styled'))


SCRIPT = r'''
import sys
from pathlib import Path
import tkinter as tk
import ios_panel, design_panel
from studio import Studio

class E:
    def __init__(s, x, y, state=0): s.x, s.y, s.x_root, s.y_root, s.state = x, y, x, y, state

fixture = Path(sys.argv[1])
original = (fixture / 'App.swift').read_bytes()
r = tk.Tk(); s = Studio(r)
s.import_project(fixture)
s.ios.screen = 'RootTabs'; s.draw()

def point(text):
    ox, oy, sc = s.ios_geom
    for hx, hy, hw, hh, n in reversed(s.ios.frame.hits):
        if not isinstance(n, tuple) and n.text == text:
            return ox + (hx + hw / 2) * sc, oy + (hy + hh / 2) * sc
    raise AssertionError('not drawn: ' + text)

s.preview.fire('<Button-1>', E(*point('Show sheet')))
assert s.design_node is not None and s.design_node.text == 'Show sheet'
assert s.design_vars['text'].get() == 'Show sheet'
s.design_vars['text'].set('Open sheet')
s.design_vars['font_size'].set('20')
s.design_vars['bg'].set('orange')
assert design_panel.apply(s)
src = s.source()
assert 'Button("Open sheet")' in src and '.font(.system(size: 20))' in src and '.background(.orange)' in src, src
assert 'Open sheet' in s.preview.texts()
assert s.ios.selected is not None and s.ios.selected.text == 'Open sheet'          # still selected
assert s.design_vars['font_size'].get() == '20'

# drag on the phone writes .offset, Shift-drag writes .frame
x, y = point('Open sheet')
s.preview.fire('<Button-1>', E(x, y))
s.preview.fire('<B1-Motion>', E(x, y))
s.preview.fire('<B1-Motion>', E(x + 20, y + 10))
s.preview.fire('<ButtonRelease-1>', E(x + 20, y + 10))
assert '.offset(x: ' in s.source(), s.source()
x, y = point('Open sheet')
s.preview.fire('<Button-1>', E(x, y))
s.preview.fire('<B1-Motion>', E(x, y, 1))
s.preview.fire('<B1-Motion>', E(x + 30, y + 30, 1))
s.preview.fire('<ButtonRelease-1>', E(x + 30, y + 30, 1))
assert '.frame(width: ' in s.source(), s.source()

# parent / child navigation
design_panel.move_selection(s, 'parent')
assert s.ios.selected is not None and s.ios.selected.text != 'Open sheet'

# undo everything; original project untouched
for _ in range(3):
    s.undo()
assert 'Button("Show sheet")' in s.source() and '.background(.orange)' not in s.source(), s.source()
assert (fixture / 'App.swift').read_bytes() == original
print('DESIGN PANEL OK')
'''


class DesignPanelGUI(unittest.TestCase):
    def test_design_tab(self):
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join([str(HERE / 'tests_support' / 'headless_tk'), str(HERE)])
        r = subprocess.run([sys.executable, '-c', SCRIPT, str(HERE / 'tests_fixtures' / 'InteractiveApp')],
                           cwd=HERE, env=env, capture_output=True, text=True, timeout=120)
        self.assertIn('DESIGN PANEL OK', r.stdout, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
