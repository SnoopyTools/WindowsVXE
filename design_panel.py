"""Design tab: edit the selected view's text, font, colours, padding, size,
corner radius, opacity and offset; drag on the phone to move (.offset) or
Shift-drag to resize (.frame). Every change is written into the working
copy as ordinary SwiftUI modifiers through the Studio's reviewed, undoable
edit path (design_edit does the source work).
"""
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

import design_edit as D

FIELDS = [('text', 'Text'), ('font_size', 'Font size'), ('weight', 'Weight'), ('fg', 'Text colour'),
          ('bg', 'Background'), ('padding', 'Padding'), ('width', 'Width'), ('height', 'Height'),
          ('radius', 'Corner radius'), ('opacity', 'Opacity'), ('offset_x', 'Offset X'), ('offset_y', 'Offset Y')]


def install(studio):
    nb = getattr(studio, 'right_nb', None)
    if nb is None:
        return
    tab = ttk.Frame(nb, padding=(10, 4, 10, 8))
    nb.insert(1, tab, text='  Design  ') if hasattr(nb, 'insert') else nb.add(tab, text='  Design  ')
    studio.right_tabs = dict(getattr(studio, 'right_tabs', {}), design=tab)
    studio.design_vars = {k: tk.StringVar(value='') for k, _ in FIELDS}
    studio.design_node = None
    studio.design_initial = {}
    studio.design_title = tk.StringVar(value='Select a view on the phone (Design mode).')
    studio.design_note = tk.StringVar(value='')
    ttk.Label(tab, textvariable=studio.design_title, style='Section.TLabel', wraplength=260).pack(anchor='w')
    nav = ttk.Frame(tab)
    nav.pack(fill='x', pady=(2, 4))
    ttk.Button(nav, text='▲ Parent', command=lambda: move_selection(studio, 'parent')).pack(side='left', expand=True, fill='x')
    ttk.Button(nav, text='▼ Child', command=lambda: move_selection(studio, 'child')).pack(side='left', expand=True, fill='x', padx=(4, 0))
    form = ttk.Frame(tab)
    form.pack(fill='x')
    studio.design_widgets = {}
    for i, (key, label) in enumerate(FIELDS):
        ttk.Label(form, text=label).grid(row=i, column=0, sticky='w', pady=1)
        if key == 'weight':
            w = ttk.Combobox(form, textvariable=studio.design_vars[key], values=[''] + D.WEIGHTS, width=14)
        elif key in ('fg', 'bg'):
            w = ttk.Combobox(form, textvariable=studio.design_vars[key], values=[''] + D.COLORS, width=14)
            ttk.Button(form, text='…', width=2, command=lambda k=key: pick_color(studio, k)).grid(row=i, column=2, padx=(2, 0))
        else:
            w = ttk.Entry(form, textvariable=studio.design_vars[key], width=16)
        w.grid(row=i, column=1, sticky='ew', pady=1)
        w.bind('<Return>', lambda e: apply(studio))
        studio.design_widgets[key] = w
    form.columnconfigure(1, weight=1)
    bar = ttk.Frame(tab)
    bar.pack(fill='x', pady=(6, 0))
    ttk.Button(bar, text='Apply to source', style='Accent.TButton', command=lambda: apply(studio)).pack(side='left', expand=True, fill='x')
    ttk.Button(bar, text='Revert', command=lambda: load(studio, studio.design_node)).pack(side='left', padx=(4, 0))
    ttk.Label(tab, textvariable=studio.design_note, wraplength=260, foreground='#e3b341').pack(anchor='w', pady=(6, 0))
    ttk.Label(tab, text='Drag a selected view on the phone to move it (.offset); Shift-drag to resize it (.frame). '
                        'Edit ▸ Undo reverts any change.', wraplength=260).pack(anchor='w', pady=(6, 0))
    c = studio.preview
    studio._drag = None
    c.bind('<B1-Motion>', lambda e: drag_motion(studio, e), add='+')
    c.bind('<ButtonRelease-1>', lambda e: drag_release(studio, e), add='+')


def _text_of(studio, path):
    path = Path(path)
    if studio.path and Path(studio.path) == path:
        return studio.source()
    return path.read_text(encoding='utf-8')


def load(studio, node):
    """Fill the form from the node's current source."""
    if not hasattr(studio, 'design_vars'):
        return
    studio.design_node = node
    if node is None or isinstance(node, tuple) or not node.path:
        studio.design_title.set('Select a view on the phone (Design mode).')
        for v in studio.design_vars.values():
            v.set('')
        studio.design_initial = {}
        studio.design_note.set('')
        return
    try:
        cur = D.current(_text_of(studio, node.path), node)
    except OSError:
        cur = {k: '' for k, _ in FIELDS}
    studio.design_initial = dict(cur)
    for k, v in studio.design_vars.items():
        v.set(cur.get(k, ''))
    has_label = D.literal_label(_text_of(studio, node.path), node) is not None
    try:
        studio.design_widgets['text'].configure(state='normal' if has_label else 'disabled')
    except (tk.TclError, KeyError):
        pass
    studio.design_title.set(f'{node.kind}' + (f' “{node.text[:30]}”' if node.text else '') +
                            f'  ·  {Path(node.path).name}:{studio.ios.line_of(node.path, node.start)}')
    note = ''
    if node.via:
        note = f'Defined inside {node.via[-1][0]}: changes apply to every place it is used.'
    if node.sample or node.props.get('repeat'):
        note = 'This is a row inside a ForEach: changes apply to every row.'
    studio.design_note.set(note)


def _values(studio):
    return {k: v.get() for k, v in studio.design_vars.items()}


def apply(studio, changes=None, label=None):
    node = studio.design_node
    if node is None or studio.run:
        messagebox.showinfo('Design', 'Select a view on the phone in Design mode first.')
        return False
    path = Path(node.path)
    old = _text_of(studio, path)
    if changes is None:
        vals = _values(studio)
        changes = D.modifier_changes(studio.design_initial, vals)
        if vals.get('text') != studio.design_initial.get('text'):
            label = vals.get('text')
    try:
        new = D.apply(old, node, changes, label=label)
    except ValueError as exc:
        messagebox.showinfo('Design', str(exc))
        return False
    if new == old:
        studio.status.set('Nothing to change.')
        return False
    import ios_panel
    key = (path, node.start, node.kind)
    ios_panel.apply_change(studio, path, old, new)
    _reselect(studio, key)
    studio.status.set('Design change written to ' + path.name + ' (Undo reverts it).')
    return True


def _reselect(studio, key):
    """After a rebuild, select the same view again (edits never move its start offset)."""
    path, start, kind = key
    tree = studio.ios.tree
    if tree is None:
        return
    found = next((n for n in tree.walk() if n.path and Path(n.path) == path and n.start == start and n.kind == kind), None)
    if found is None:
        found = next((n for n in tree.walk() if n.path and Path(n.path) == path and n.start == start), None)
    studio.ios.selected = found
    load(studio, found)
    studio.draw()


def move_selection(studio, direction):
    node = studio.ios.selected
    tree = studio.ios.tree
    if node is None or tree is None:
        return
    target = None
    if direction == 'child':
        target = next((c for c in node.children if c.path), None)
    else:
        for n in tree.walk():
            if any(c is node for c in n.children):
                target = n
                break
        while target is not None and not target.path:
            parent = next((n for n in tree.walk() if any(c is target for c in n.children)), None)
            target = parent
    if target is None:
        studio.status.set('No ' + direction + ' view to select.')
        return
    studio.ios.selected = target
    import ios_panel
    ios_panel.select_node(studio, target)
    studio.draw()


def pick_color(studio, key):
    try:
        from tkinter import colorchooser
        rgb, hexcode = colorchooser.askcolor(parent=studio.r, title='Choose colour')
    except Exception:
        return
    if hexcode:
        studio.design_vars[key].set(hexcode.upper())


# ------------------------------------------------------------------ dragging on the phone
def _node_box(studio, node):
    if not studio.ios.frame:
        return None
    for hx, hy, hw, hh, n in studio.ios.frame.hits:
        if n is node:
            return hx, hy, hw, hh
    return None


def drag_motion(studio, e):
    if studio.run or not getattr(studio, 'ios_active', False) or studio.ios.selected is None:
        return
    node = studio.ios.selected
    box = _node_box(studio, node)
    if box is None:
        return
    c = studio.preview
    if studio._drag is None or studio._drag['node'] is not node:
        studio._drag = {'node': node, 'x': c.canvasx(e.x), 'y': c.canvasy(e.y), 'box': box}
        return
    ox, oy, sc = studio.ios_geom
    d = studio._drag
    dx, dy = c.canvasx(e.x) - d['x'], c.canvasy(e.y) - d['y']
    resize = bool(e.state & 0x0001)
    hx, hy, hw, hh = d['box']
    c.delete('drag')
    if resize:
        c.create_rectangle(ox + hx * sc, oy + hy * sc, ox + (hx + hw) * sc + dx, oy + (hy + hh) * sc + dy,
                           outline='#FF9F0A', dash=(4, 3), width=2, tags='drag')
    else:
        c.create_rectangle(ox + hx * sc + dx, oy + hy * sc + dy, ox + (hx + hw) * sc + dx, oy + (hy + hh) * sc + dy,
                           outline='#FF9F0A', dash=(4, 3), width=2, tags='drag')
    d['dx'], d['dy'], d['resize'] = dx, dy, resize


def drag_release(studio, e):
    d = studio._drag
    studio._drag = None
    try:
        studio.preview.delete('drag')
    except tk.TclError:
        pass
    if not d or 'dx' not in d or studio.run:
        return
    sc = studio.ios_geom[2] or 1
    dx, dy = d['dx'] / sc, d['dy'] / sc
    if abs(dx) < 3 and abs(dy) < 3:
        return
    drag(studio, d['node'], dx, dy, d.get('resize', False), size=d['box'][2:])


def drag(studio, node, dx, dy, resize=False, size=None):
    """Move (offset) or resize (frame) node by dx, dy points."""
    path = Path(node.path)
    text = _text_of(studio, path)
    studio.design_node = node
    studio.design_initial = D.current(text, node)
    return apply(studio, D.drag_changes(text, node, dx, dy, resize=resize, size=size))
