from tkinter import Widget, Frame, Label, Button, Entry, Scrollbar, Checkbutton


class Style:
    def __init__(self, *a, **k):
        pass

    def __getattr__(self, n):
        return lambda *a, **k: None


class Notebook(Widget):
    pass


class Panedwindow(Widget):
    pass


class LabelFrame(Widget):
    pass


class Combobox(Widget):
    pass


Radiobutton = Spinbox = Progressbar = Separator = Scale = Menubutton = Sizegrip = Widget


class Treeview(Widget):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.children = {'': []}
        self.data = {}
        self.sel = []
        self.n = 0

    def insert(self, parent, index, iid=None, text='', values=(), **kw):
        if iid is None:
            self.n += 1
            iid = 'I%03d' % self.n
        self.children.setdefault(parent, []).append(iid)
        self.children.setdefault(iid, [])
        self.data[iid] = {'text': text, 'values': values}
        return iid

    def get_children(self, item=''):
        return list(self.children.get(item, []))

    def delete(self, *items):
        for it in items:
            for k, v in self.children.items():
                if it in v:
                    v.remove(it)
            self.data.pop(it, None)

    def selection(self):
        return list(self.sel)

    def selection_set(self, item):
        self.sel = [item] if not isinstance(item, (list, tuple)) else list(item)

    def item(self, iid, option=None, **kw):
        return self.data.get(iid, {})
