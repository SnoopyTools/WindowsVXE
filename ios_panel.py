"""Tk wiring for the iOS-accurate preview (v0.50).

All behaviour lives in preview_controller.PreviewController; this module only
connects it to the Studio window: drawing, clicks, context menu, the
presentations list, exact removal through the existing approve/undo flow
and PNG export.
"""
import difflib
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path

from preview_controller import PreviewController
from render_backends import TkBackend, render_png
import run_panels
import design_panel

PHONE_W = 393


def install(studio, controls, inspector):
    studio.ios = PreviewController()
    studio.ios_enabled = tk.BooleanVar(value=True)
    studio.ios_dark = tk.BooleanVar(value=False)
    studio.ios_active = False
    studio.ios_geom = (0, 0, 1.0)
    studio.ios_pres_rows = []
    try:
        import ui_theme as T
        head_style, colors = 'Header.TCheckbutton', dict(bg=T.HEADER, fg=T.TEXT, sel=T.SELECT)
    except Exception:
        T, head_style, colors = None, 'TCheckbutton', dict(bg='#101722', fg='#d9e5f3', sel='#24536b')
    ttk.Checkbutton(controls, text='Dark appearance', variable=studio.ios_dark, command=studio.draw,
                    style=head_style).pack(side='right', padx=6)
    ttk.Checkbutton(controls, text='iOS renderer', variable=studio.ios_enabled, command=studio.draw,
                    style=head_style).pack(side='right', padx=6)

    ttk.Label(inspector, text='PREVIEW TOOLS', style='Section.TLabel').pack(anchor='w')
    grid = ttk.Frame(inspector)
    grid.pack(fill='x')
    tools = [('Switch if / else', lambda: flip_branch(studio), 'branch'),
             ('Remove modifier…', lambda: modifier_menu(studio), 'design'),
             ('Save PNG…', lambda: save_png(studio), 'export'),
             ('Close popup', lambda: (studio.ios.dismiss(), studio.draw()), 'eye')]
    for i, (label, fn, icon) in enumerate(tools):
        img = T.icon(studio.r, icon) if T else None
        b = ttk.Button(grid, text=label, image=img or '', compound='left' if img else 'none', command=fn)
        b.grid(row=i // 2, column=i % 2, sticky='ew', padx=(0 if i % 2 == 0 else 4, 0), pady=2)
    grid.columnconfigure(0, weight=1, uniform='t')
    grid.columnconfigure(1, weight=1, uniform='t')
    ttk.Label(inspector, text='ALERTS, SHEETS & MENUS', style='Section.TLabel').pack(anchor='w')
    studio.ios_pres = tk.Listbox(inspector, height=5, bg=colors['bg'], fg=colors['fg'], selectbackground=colors['sel'],
                                 exportselection=False, relief='flat', borderwidth=0, highlightthickness=0,
                                 activestyle='none')
    studio.ios_pres.pack(fill='x')
    studio.ios_pres.bind('<<ListboxSelect>>', lambda e: show_presentation(studio))

    run_panels.install(studio, controls)
    design_panel.install(studio)

    c = studio.preview
    c.bind('<Button-1>', lambda e: click(studio, e), add='+')
    c.bind('<Button-3>', lambda e: context_menu(studio, e), add='+')
    c.bind('<Button-2>', lambda e: context_menu(studio, e), add='+')
    c.bind('<Delete>', lambda e: remove_selected(studio), add='+')


def reset(studio):
    """Call when a project or file changes."""
    if getattr(studio, '_keep_preview', False):
        return                       # opened from What ran / Console: keep the phone where it is
    if hasattr(studio, 'ios'):
        studio.ios._appeared = set()
        studio.ios.screen = None
        studio.ios.stack = []
        studio.ios.presentation = None
        studio.ios.selected = None
        studio.ios.branches.clear()


def draw(studio):
    """Draw with the iOS renderer. Returns False to let the legacy renderer draw."""
    studio.ios_active = False
    if not hasattr(studio, 'ios_enabled') or not studio.ios_enabled.get() or not studio.path or studio.path.suffix != '.swift' or not studio.root:
        return False
    ios = studio.ios
    if ios.run != studio.run:
        ios.set_mode(studio.run)
    ios.set_source(studio.root, studio.path, studio.source())
    tree = ios.build()
    if tree is None:
        return False
    frame = ios.render(dark=studio.ios_dark.get())
    c = studio.preview
    c.delete('all')
    studio.images = []
    cw = max(200, c.winfo_width())
    scale = min(1.0, (cw - 48) / PHONE_W)
    ox = (cw - PHONE_W * scale) / 2
    oy = 30
    bez = 10 * scale
    c.create_text(cw / 2, 14, text=(('Inspect only: taps show the code they would run' if ios.inspect_only else
                                     'Run: taps run your Swift code (simulated, nothing is compiled)')
                                    if studio.run else 'Click to select · right-click for options'),
                  fill='#6c717a', font=('Segoe UI', 9))
    from render_backends import _round_rect
    _round_rect(c, ox - bez, oy - bez, ox + PHONE_W * scale + bez, oy + frame.height * scale + bez, 44 * scale,
                fill='#1c1c1e', outline='#3a3a3c', width=2)
    _round_rect(c, ox, oy, ox + PHONE_W * scale, oy + frame.height * scale, 36 * scale, fill='#ffffff', outline='')
    TkBackend(c).draw(frame, ox, oy, scale)
    c.configure(scrollregion=(0, 0, cw, oy + frame.height * scale + 30))
    studio.ios_geom = (ox, oy, scale)
    studio.ios_active = True
    refresh_presentations(studio)
    run_panels.refresh(studio)
    unknown = sum(1 for n in tree.walk() if n.kind == 'Unknown')
    screen = ios.screen or Path(studio.path).stem
    studio.mode_label.set(f'{screen}' + (f'   ·   {unknown} unresolved value' + ('s' if unknown != 1 else '') if unknown else ''))
    try:
        import ui_shell
        studio.ui_mode.set('run' if studio.run else 'design')
        ui_shell._mode_pill(studio)
        ui_shell.show_welcome(studio, False)
    except Exception:
        pass
    return True


def to_screen(studio, e):
    ox, oy, scale = studio.ios_geom
    return (studio.preview.canvasx(e.x) - ox) / scale, (studio.preview.canvasy(e.y) - oy) / scale


def click(studio, e):
    if not studio.ios_active:
        return
    studio.preview.focus_set()
    x, y = to_screen(studio, e)
    before = len(studio.ios.traces)
    r = studio.ios.click(x, y)
    if r.kind == 'select':
        if r.node is not None and not isinstance(r.node, tuple) and r.node.action is not None and studio.ios.project:
            try:
                studio.ios._record(studio.ios.run_node(r.node, dry_run=True))
            except Exception:
                pass
        select_node(studio, r.node)
        studio.draw()
        return
    if len(studio.ios.traces) > before:
        run_panels.show_tab(studio, 'ran')
    if r.kind in ('changed', 'push', 'back'):
        if r.message:
            studio.status.set(r.message)
        studio.draw()
    elif r.kind == 'input':
        from tkinter.simpledialog import askstring
        value = askstring('Simulated input', r.prompt, initialvalue=r.initial, parent=studio.r,
                          show='*' if r.node.kind == 'SecureField' else '')
        if value is not None:
            studio.ios.set_input(r.node, value)
            studio.draw()
    elif r.kind == 'info':
        studio.status.set(r.message)
        if len(studio.ios.traces) > before:
            studio.draw()


def select_node(studio, node):
    if isinstance(node, tuple) or node is None:
        return
    path = Path(node.path) if node.path else None
    if path and path != studio.path and path in studio.mapping.values():
        item = next(i for i, p in studio.mapping.items() if p == path)
        studio._keep_preview = True          # show the code, keep the phone on the same screen
        try:
            studio.files.selection_set(item)
            studio.load()
        finally:
            studio._keep_preview = False
    if not studio.run:
        design_panel.load(studio, node)
    if path == studio.path:
        ed = studio.editor
        ed.tag_remove('selection_node', '1.0', 'end')
        ed.tag_add('selection_node', f'1.0+{node.start}c', f'1.0+{node.end}c')
        ed.see(f'1.0+{node.start}c')
        # keep legacy tools (Edit properties, Rename, ↑ ↓ Duplicate) working on the same element
        matches = [i for i, n in enumerate(studio.nodes) if n[0] == node.start]
        if len(matches) == 1:
            studio.selected = matches[0]
            try:
                studio.tree.selection_set(str(matches[0]))
                studio.tree.see(str(matches[0]))
            except tk.TclError:
                pass
    info = studio.ios.describe(node)
    label = studio.ios.branch_label(node)
    studio.show(info + ('\n' + label if label else ''))
    studio.status.set(f'Selected {node.kind}' + (f' “{node.text}”' if node.text else ''))


def refresh_presentations(studio):
    lb = studio.ios_pres
    rows = studio.ios.presentations()
    studio.ios_pres_rows = rows
    lb.delete(0, 'end')
    for label, node, i in rows:
        lb.insert('end', label)


def show_presentation(studio):
    sel = studio.ios_pres.curselection()
    if not sel or not studio.ios_active:
        return
    label, node, i = studio.ios_pres_rows[sel[0]]
    studio.ios.show_presentation(node, i)
    studio.draw()


def texts(studio):
    out = {}
    if studio.path:
        out[studio.path] = studio.source()
    return out


def remove_selected(studio):
    node = studio.ios.selected
    if not studio.ios_active or node is None or studio.run:
        messagebox.showinfo('Remove from screen', 'Select an element in the iOS preview (Design mode) first.')
        return
    try:
        path, old, new, warning = studio.ios.removal(node, texts(studio))
    except ValueError as exc:
        messagebox.showinfo('Remove from screen', str(exc))
        return
    if not confirm_diff(studio, f'Remove {node.kind}' + (f' “{node.text}”' if node.text else ''), path, old, new, warning):
        return
    apply_change(studio, path, old, new)
    studio.ios.selected = None
    studio.status.set('Removed. Declarations were kept; Undo restores the source.')


def apply_change(studio, path, old, new):
    """Apply through Studio's reviewed, recoverable transaction path."""
    from syntax_guard import approve
    if path == studio.path:
        studio.change(new)
        return
    if not approve(studio.r, {path: (old, new)}, studio.syntax_guard.get()):
        return
    try:
        studio.save()
        if hasattr(studio, 'apply_changes'):
            recorded = studio.apply_changes({path: (old, new)})
        else:
            if path.read_text(encoding='utf-8') != old:
                raise ValueError('File changed on disk; reopen and try again.')
            path.write_text(new, encoding='utf-8')
            recorded = {path: (old, new)}
    except Exception as exc:
        messagebox.showerror('Edit failed', str(exc), parent=studio.r)
        return
    studio.history.append(recorded)
    studio.draw()


def confirm_diff(studio, title, path, old, new, warning):
    win = tk.Toplevel(studio.r)
    win.title(title)
    win.geometry('860x520')
    win.transient(studio.r)
    ttk.Label(win, text=f'{path.name}: only this statement is removed; declarations and other files are unchanged.').pack(anchor='w', padx=8, pady=4)
    if warning:
        ttk.Label(win, text='⚠ ' + warning, foreground='#e0a030').pack(anchor='w', padx=8)
    txt = tk.Text(win, wrap='none', bg='#0b131e', fg='#d5e5f5', font=('Consolas', 10))
    txt.pack(fill='both', expand=True, padx=8)
    for line in difflib.unified_diff(old.splitlines(True), new.splitlines(True), path.name + ' before', path.name + ' after', n=3):
        tag = 'add' if line.startswith('+') and not line.startswith('+++') else 'del' if line.startswith('-') and not line.startswith('---') else ''
        txt.insert('end', line, tag)
    txt.tag_config('add', foreground='#7ee787')
    txt.tag_config('del', foreground='#ff7b72')
    txt.configure(state='disabled')
    result = {'ok': False}
    bar = ttk.Frame(win)
    bar.pack(fill='x', pady=6)
    ttk.Button(bar, text='Apply', command=lambda: (result.update(ok=True), win.destroy())).pack(side='right', padx=8)
    ttk.Button(bar, text='Cancel', command=win.destroy).pack(side='right')
    win.grab_set()
    studio.r.wait_window(win)
    return result['ok']


def flip_branch(studio):
    node = studio.ios.selected
    if node is None or not studio.ios.flip_branch(node):
        messagebox.showinfo('Switch branch', 'Select an element that is shown by an if / else to switch branches.')
        return
    studio.ios.selected = None
    studio.draw()


def modifier_menu(studio, event=None):
    node = studio.ios.selected
    if node is None or not node.modifiers:
        messagebox.showinfo('Remove modifier', 'Select an element with modifiers first.')
        return
    m = tk.Menu(studio.r, tearoff=False)
    for mod in node.modifiers:
        m.add_command(label='.' + mod.name + '(…)', command=lambda mod=mod: remove_modifier(studio, node, mod))
    x = event.x_root if event else studio.r.winfo_pointerx()
    y = event.y_root if event else studio.r.winfo_pointery()
    m.tk_popup(x, y)


def remove_modifier(studio, node, mod):
    try:
        path, old, new = studio.ios.remove_modifier(node, mod, texts(studio))
    except ValueError as exc:
        messagebox.showinfo('Remove modifier', str(exc))
        return
    if confirm_diff(studio, 'Remove .' + mod.name, path, old, new, ''):
        apply_change(studio, path, old, new)


def context_menu(studio, e):
    if not studio.ios_active:
        return
    x, y = to_screen(studio, e)
    node = studio.ios.hit(x, y)
    if node is None or isinstance(node, tuple):
        return
    studio.ios.selected = node
    select_node(studio, node)
    studio.draw()
    m = tk.Menu(studio.r, tearoff=False)
    m.add_command(label=f'{node.kind}' + (f' “{node.text[:30]}”' if node.text else ''), state='disabled')
    m.add_separator()
    if not studio.run:
        m.add_command(label='Remove from screen…', command=lambda: remove_selected(studio))
        if node.modifiers:
            sub = tk.Menu(m, tearoff=False)
            for mod in node.modifiers:
                sub.add_command(label='.' + mod.name, command=lambda mod=mod: remove_modifier(studio, node, mod))
            m.add_cascade(label='Remove modifier', menu=sub)
    if node.props.get('branch') or node.conditional:
        m.add_command(label='Switch if / else branch', command=lambda: flip_branch(studio))
    if node.presentations:
        sub = tk.Menu(m, tearoff=False)
        for i, p in enumerate(node.presentations):
            sub.add_command(label=p[0] + (f' “{p[1]}”' if p[1] else ''),
                            command=lambda i=i: (studio.ios.show_presentation(node, i), studio.draw()))
        m.add_cascade(label='Show', menu=sub)
    if node.component and not studio.run:
        m.add_command(label=f'Open {node.component} as screen', command=lambda: open_component(studio, node.component))
    m.add_command(label='Review dependencies (legacy)…', command=studio.feature_review)
    m.tk_popup(e.x_root, e.y_root)


def open_component(studio, name):
    info = studio.ios.project.types.get(name) if studio.ios.project else None
    if not info:
        return
    path = Path(info.decls[0][0])
    if path != studio.path and path in studio.mapping.values():
        item = next(i for i, p in studio.mapping.items() if p == path)
        studio.files.selection_set(item)
        studio.load()
    studio.ios.screen = name
    studio.ios.stack = []
    studio.draw()


def save_png(studio):
    frame = studio.ios.frame
    if frame is None:
        messagebox.showinfo('Save preview', 'Open a SwiftUI screen first.')
        return
    f = filedialog.asksaveasfilename(defaultextension='.png', filetypes=[('PNG image', '*.png')],
                                     initialfile=(studio.ios.screen or 'preview') + '.png')
    if not f:
        return
    try:
        render_png(frame, f, scale=3.0)
        studio.status.set('Saved ' + f)
    except ImportError:
        studio.preview.postscript(file=str(Path(f).with_suffix('.eps')))
        messagebox.showinfo('Save preview', 'Pillow is not installed, so the preview was saved as EPS instead:\n' + str(Path(f).with_suffix('.eps')))
