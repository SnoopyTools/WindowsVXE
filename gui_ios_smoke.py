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
        print('iOS preview GUI smoke passed')
    finally:
        r.destroy()


if __name__ == '__main__':
    main()
