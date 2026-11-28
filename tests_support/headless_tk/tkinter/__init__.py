"""Headless stand-in for tkinter used by test_gui_headless.py.

Widgets keep enough real state (Text content, Canvas items and bindings,
Treeview items, variables) to drive Studio's logic without a display.
It is not a Tk emulator: geometry, focus and rendering are not modelled.
"""
import re

TclError = RuntimeError
END = 'end'
DIALOG_ANSWERS = {}           # tests may preset answers for askstring/askyesno


class Var:
    def __init__(self, master=None, value=None, name=None):
        self._v = value
        self._traces = []

    def get(self):
        return self._v

    def set(self, v):
        self._v = v
        for cb in self._traces:
            cb()

    def trace_add(self, mode, cb):
        self._traces.append(lambda: cb('', '', mode))


class StringVar(Var):
    def __init__(self, master=None, value='', name=None):
        super().__init__(master, value, name)


class BooleanVar(Var):
    def __init__(self, master=None, value=False, name=None):
        super().__init__(master, value, name)


class IntVar(Var):
    def __init__(self, master=None, value=0, name=None):
        super().__init__(master, value, name)


DoubleVar = IntVar


class Widget:
    def __init__(self, master=None, *a, **kw):
        self.master = master
        self.kw = kw
        self.bindings = {}
        cmd = kw.get('command')
        self.command = cmd

    def __getattr__(self, name):
        # pack/grid/configure/etc: accept and ignore
        return lambda *a, **k: None

    def __setitem__(self, key, value):
        self.kw[key] = value

    def __getitem__(self, key):
        return self.kw.get(key)

    def winfo_children(self):
        return []

    def winfo_fpixels(self, spec):
        return 96.0

    def panes(self):
        return []

    def index(self, *a):
        return '1.0'

    def bind(self, seq, fn=None, add=None):
        self.bindings.setdefault(seq, [])
        if add:
            self.bindings[seq].append(fn)
        else:
            self.bindings[seq] = [fn]

    def fire(self, seq, event):
        for fn in self.bindings.get(seq, []):
            fn(event)

    def winfo_width(self):
        return 900

    def winfo_height(self):
        return 760

    def winfo_pointerx(self):
        return 0

    winfo_pointery = winfo_pointerx

    def after(self, ms, fn=None, *args):
        return 'after#'

    def after_cancel(self, ident):
        pass

    def wait_window(self, w=None):
        pass

    def cget(self, key):
        return self.kw.get(key)


class Tk(Widget):
    def title(self, *a):
        pass


class Toplevel(Widget):
    pass


class Frame(Widget):
    pass


Label = Button = Entry = Scrollbar = PanedWindow = Checkbutton = Radiobutton = Scale = Menubutton = Frame


class Menu(Widget):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.entries = []

    def add_command(self, label='', command=None, **kw):
        self.entries.append((label, command))

    def add_cascade(self, label='', menu=None, **kw):
        self.entries.append((label, menu))

    def add_separator(self):
        self.entries.append(('-', None))

    def tk_popup(self, x, y):
        LAST_POPUP.append(self)


LAST_POPUP = []


class Text(Widget):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.content = ''

    def _index(self, idx):
        idx = str(idx)
        m = re.fullmatch(r'(\d+)\.(\d+|end)(?:\+(\d+)c)?', idx)
        if idx.startswith('end'):
            base = len(self.content)
            m2 = re.fullmatch(r'end(?:-(\d+)c)?', idx)
            return base if not m2 or not m2.group(1) else base       # Tk's trailing newline is implicit
        if m:
            line, col = int(m.group(1)), m.group(2)
            lines = self.content.split('\n')
            off = sum(len(l) + 1 for l in lines[:line - 1])
            off += len(lines[line - 1]) if col == 'end' and line - 1 < len(lines) else (int(col) if col != 'end' else 0)
            return min(len(self.content), off + int(m.group(3) or 0))
        if idx == 'insert':
            return len(self.content)
        return 0

    def get(self, a, b=None):
        return self.content[self._index(a):self._index(b) if b else self._index(a) + 1]

    def insert(self, idx, text, *tags):
        i = self._index(idx)
        self.content = self.content[:i] + text + self.content[i:]

    def delete(self, a, b=None):
        i = self._index(a)
        j = self._index(b) if b else i + 1
        self.content = self.content[:i] + self.content[j:]

    def tag_ranges(self, tag):
        return ()


class Listbox(Widget):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.items = []
        self.sel = ()

    def insert(self, idx, *values):
        self.items.extend(values)

    def delete(self, a, b=None):
        self.items = []

    def curselection(self):
        return self.sel

    def selection_set(self, i):
        self.sel = (i,)


class Canvas(Widget):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.items = {}
        self.next = 1
        self.tag_bindings = {}

    def _create(self, kind, *coords, **kw):
        i = self.next
        self.next += 1
        self.items[i] = (kind, coords, kw)
        return i

    def __getattr__(self, name):
        if name.startswith('create_'):
            return lambda *a, **k: self._create(name[7:], *a, **k)
        return super().__getattr__(name)

    def delete(self, *tags):
        if 'all' in tags:
            self.items.clear()

    def find_all(self):
        return list(self.items)

    def type(self, i):
        return self.items[i][0]

    def itemcget(self, i, key):
        return self.items[i][2].get(key)

    def canvasx(self, x):
        return x

    def canvasy(self, y):
        return y

    def tag_bind(self, tag, seq, fn):
        self.tag_bindings[(tag, seq)] = fn

    def texts(self):
        return [kw.get('text') for kind, c, kw in self.items.values() if kind == 'text']


class PhotoImage:
    """Accepts PNG data like Tk 8.6 and records its size."""
    def __init__(self, *a, data=None, file=None, master=None, format=None, **kw):
        import base64, struct
        self.w = self.h = 0
        if data:
            raw = base64.b64decode(data)
            if raw[:8] != b'\x89PNG\r\n\x1a\n':
                raise RuntimeError('not a PNG')
            self.w, self.h = struct.unpack('>II', raw[16:24])

    def width(self):
        return self.w

    def height(self):
        return self.h
