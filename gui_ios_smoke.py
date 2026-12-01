"""Real-Tk smoke test for the iOS preview engine and the v1.0 interface (runs on the Windows CI runner)."""
import tkinter as tk
from pathlib import Path
import ios_panel
from studio import Studio


class E:
    def __init__(self, x, y):
        self.x, self.y, self.x_root, self.y_root = x, y, x, y


def main():
    r = tk.Tk()
    try:
        here = Path(__file__).resolve().parent
        s = Studio(r)
        s.import_project(here / 'tests_fixtures' / 'InteractiveApp')
        s.ios.screen = 'RootTabs'
        r.update(); s.draw(); r.update()
        assert s.ios_active, s.status.get()

        def texts():
            return [s.preview.itemcget(i, 'text') for i in s.preview.find_all() if s.preview.type(i) == 'text']

        def point(label):
            ox, oy, sc = s.ios_geom
            for hx, hy, hw, hh, n in reversed(s.ios.frame.hits):
                if not isinstance(n, tuple) and n.text == label:
                    return ox + (hx + hw / 2) * sc, oy + (hy + hh / 2) * sc
            raise AssertionError('not drawn: ' + label)

        assert 'Home' in texts() and 'Tapped 0 times' in texts(), texts()
        ios_panel.click(s, E(*point('Show sheet')))
        assert s.ios.selected is not None and s.ios.selected.text == 'Show sheet'
        s.set_mode(True); s.ios.screen = 'RootTabs'; s.draw(); r.update()
        ios_panel.click(s, E(*point('Tapped 0 times'))); r.update()
        assert 'Tapped 1 times' in texts(), texts()
        s.set_mode(False)

        # Swift runtime + What ran / State / Console panels with real Tk text tags and links
        import run_panels
        s.import_project(here / 'tests_fixtures' / 'RuntimeApp')
        item = next(i for i, p in s.mapping.items() if p.name == 'TodoApp.swift')
        s.files.selection_set(item); s.load()
        s.set_mode(True); s.ios.screen = 'ContentView'; s.draw(); r.update()
        assert 'Left: 1' in texts(), texts()
        ios_panel.click(s, E(*point('Add'))); r.update()
        assert 'Left: 2' in texts() and 'Bread' in texts(), texts()
        ran = s.ios_ran.get('1.0', 'end')
        assert 'TodoStore.add(_:)' in ran and 'ContentView.count:  0 → 1' in ran, ran[:400]
        assert s.ios_ran.tag_ranges('link'), 'no links in What ran'
        assert 'log: added Bread' in s.ios_console.get('1.0', 'end')
        assert any(s.ios_state.item(i, 'text') == 'TodoStore.items' for i in s.ios_state.get_children())
        label, fn = next(l for l in s.ios_links if l[0] == '✎ edit')
        assert fn() and s.editor.tag_ranges('sel'), 'edit link did not select code'
        run_panels.reset_state(s); r.update()
        assert 'Left: 1' in texts(), texts()
        s.set_mode(False)

        # Design tab writes modifiers and keeps the view selected
        import design_panel
        s.ios.screen = 'ContentView'; s.draw(); r.update()
        ios_panel.click(s, E(*point('Clear'))); r.update()
        assert s.design_node is not None and s.design_vars['text'].get() == 'Clear'
        s.design_vars['bg'].set('mint'); s.design_vars['padding'].set('10')
        assert design_panel.apply(s); r.update()
        assert '.padding(10)' in s.source() and '.background(.mint)' in s.source()
        assert s.ios.selected is not None and s.ios.selected.text == 'Clear'
        s.undo(); r.update()
        assert '.background(.mint)' not in s.source()
        print('iOS preview GUI smoke passed')
    finally:
        r.destroy()


if __name__ == '__main__':
    main()
