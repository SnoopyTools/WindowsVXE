"""What ran / State / Console panels for the iOS preview.

* What ran: every tap (and every screen that appeared) with the Swift that
  executed: the action, each function it called (indented), closures passed
  in from parent views, .onAppear/.task code, state changes as old → new,
  print() output and anything that only runs on a real device. Each code
  block has an "edit" link that opens it in the editor; editing re-renders
  the phone straight away and keeps the app's state.
* State: every live @State / view-model value. Double-click to change one.
* Console: print() output and warnings, with File.swift:line links.

The data comes from preview_controller (traces, console, state_rows); this
module is only the Tk view of it.
"""
import time
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

CODE_LINES = 14


def _colors():
    try:
        import ui_theme as T
        return dict(bg=T.HEADER, fg=T.TEXT, dim=getattr(T, 'MUTED', '#8a94a3'), accent=getattr(T, 'ACCENT', '#4aa3ff'),
                    green='#7ee787', cyan='#79c0ff', amber='#e3b341', red='#ff7b72', code_bg=getattr(T, 'EDITOR_BG', '#0d1117'),
                    font=T.FONTS.get('ui_small', ('Segoe UI', 9)), mono=T.FONTS.get('code', ('Consolas', 10)), sel=T.SELECT)
    except Exception:
        return dict(bg='#101722', fg='#d9e5f3', dim='#8a94a3', accent='#4aa3ff', green='#7ee787', cyan='#79c0ff',
                    amber='#e3b341', red='#ff7b72', code_bg='#0d1117', font=('Segoe UI', 9), mono=('Consolas', 10),
                    sel='#24536b')


def install(studio, controls=None):
    """Add the three tabs to the right-hand notebook and the Run-mode toggles."""
    nb = getattr(studio, 'right_nb', None)
    if nb is None:
        return
    c = _colors()
    studio.ios_inspect_only = tk.BooleanVar(value=False)
    studio.ios_links = []                 # (label, callback) for the What ran links; tests call these
    studio.ios_console_links = []
    studio.ios_trace_open = set()
    studio._ran_sig = None
    studio._console_sig = None

    if controls is not None:
        style = 'Header.TCheckbutton'
        ttk.Checkbutton(controls, text='Inspect only', variable=studio.ios_inspect_only, style=style,
                        command=lambda: _toggle_inspect(studio)).pack(side='right', padx=6)
        ttk.Button(controls, text='Reset state', style='Tool.TButton',
                   command=lambda: reset_state(studio)).pack(side='right', padx=4)

    # ---- What ran
    ran = ttk.Frame(nb, padding=(6, 4, 6, 6))
    nb.add(ran, text='  What ran  ')
    bar = ttk.Frame(ran)
    bar.pack(fill='x')
    ttk.Label(bar, text='Code run by each tap (newest first)', style='Section.TLabel').pack(side='left')
    ttk.Button(bar, text='Clear', command=lambda: clear_traces(studio)).pack(side='right')
    studio.ios_ran = _text(ran, c)
    # ---- State
    st = ttk.Frame(nb, padding=(6, 4, 6, 6))
    nb.add(st, text='  State  ')
    ttk.Label(st, text='Live @State and view-model values · double-click to change', style='Section.TLabel').pack(anchor='w')
    holder = ttk.Frame(st)
    holder.pack(fill='both', expand=True)
    tv = ttk.Treeview(holder, columns=('value',), show='tree headings', height=12)
    tv.heading('#0', text='Name')
    tv.heading('value', text='Value')
    tv.column('#0', width=150)
    tv.column('value', width=200)
    sb = ttk.Scrollbar(holder, orient='vertical', command=tv.yview)
    tv.configure(yscrollcommand=sb.set)
    sb.pack(side='right', fill='y')
    tv.pack(fill='both', expand=True)
    tv.bind('<Double-1>', lambda e: edit_state(studio))
    studio.ios_state = tv
    studio.ios_state_keys = {}
    # ---- Console
    con = ttk.Frame(nb, padding=(6, 4, 6, 6))
    nb.add(con, text='  Console  ')
    bar = ttk.Frame(con)
    bar.pack(fill='x')
    ttk.Label(bar, text='print() output and warnings', style='Section.TLabel').pack(side='left')
    ttk.Button(bar, text='Clear', command=lambda: clear_console(studio)).pack(side='right')
    studio.ios_console = _text(con, c)
    studio.right_tabs = {'ran': ran, 'state': st, 'console': con}


def _text(parent, c):
    holder = ttk.Frame(parent)
    holder.pack(fill='both', expand=True)
    t = tk.Text(holder, bg=c['bg'], fg=c['fg'], font=c['font'], wrap='word', relief='flat', bd=0, padx=8, pady=6,
                highlightthickness=0, cursor='arrow', height=20)
    sb = ttk.Scrollbar(holder, orient='vertical', command=t.yview)
    t.configure(yscrollcommand=sb.set)
    sb.pack(side='right', fill='y')
    t.pack(fill='both', expand=True)
    t.tag_configure('h', font=(c['font'][0], c['font'][1] + 1, 'bold'), foreground=c['fg'], spacing1=6)
    t.tag_configure('time', foreground=c['dim'])
    t.tag_configure('title', foreground=c['accent'], font=(c['font'][0], c['font'][1], 'bold'))
    t.tag_configure('code', font=c['mono'], foreground='#c9d1d9', background=c['code_bg'])
    t.tag_configure('state', foreground=c['green'], font=c['mono'])
    t.tag_configure('print', foreground=c['cyan'], font=c['mono'])
    t.tag_configure('warn', foreground=c['amber'])
    t.tag_configure('note', foreground=c['dim'])
    t.tag_configure('link', foreground=c['accent'], underline=True)
    t.tag_configure('dry', foreground=c['amber'], font=(c['font'][0], c['font'][1], 'italic'))
    t.configure(state='disabled')
    return t


# ------------------------------------------------------------------ refresh
def refresh(studio):
    if not hasattr(studio, 'ios_ran'):
        return
    _refresh_ran(studio)
    _refresh_state(studio)
    _refresh_console(studio)
    _highlight_ran(studio)


def _link(studio, t, label, fn, store):
    tag = 'lnk%d' % len(store)
    store.append((label, fn))
    t.insert('end', label, ('link', tag))
    t.tag_bind(tag, '<Button-1>', lambda e: fn())
    t.tag_bind(tag, '<Enter>', lambda e: t.configure(cursor='hand2'))
    t.tag_bind(tag, '<Leave>', lambda e: t.configure(cursor='arrow'))


def _clear_links(t, store):
    for i in range(len(store)):
        try:
            t.tag_delete('lnk%d' % i)
        except tk.TclError:
            pass
    store.clear()


def _refresh_ran(studio):
    ios = studio.ios
    traces = list(reversed(ios.traces))
    sig = (len(ios.traces), id(ios.traces[-1]) if ios.traces else 0, frozenset(studio.ios_trace_open))
    if sig == studio._ran_sig:
        return
    studio._ran_sig = sig
    t = studio.ios_ran
    t.configure(state='normal')
    t.delete('1.0', 'end')
    _clear_links(t, studio.ios_links)
    if not traces:
        t.insert('end', 'Switch to Run and tap a button: the Swift it runs appears here — the action, every function '
                        'it calls, state changes (old → new), print() output and anything that only works on a device.\n\n'
                        'Turn on “Inspect only” to see what a tap would run without running it.', 'note')
    for i, tr in enumerate(traces):
        stamp = getattr(tr, 'stamp', None) or time.strftime('%H:%M:%S')
        tr.stamp = stamp
        open_ = i == 0 or id(tr) in studio.ios_trace_open
        t.insert('end', ('' if i == 0 else '\n') + tr.title, ('h', 'dry') if tr.dry_run else 'h')
        t.insert('end', '   ' + stamp + '   ', 'time')
        if i > 0:
            _link(studio, t, 'hide ▾' if open_ else 'show ▸', lambda tr=tr: _toggle_trace(studio, tr), studio.ios_links)
        t.insert('end', '\n')
        if not open_:
            continue
        if tr.dry_run:
            t.insert('end', 'Inspect only — nothing was changed.\n', 'dry')
        if not tr.entries:
            t.insert('end', '  (nothing ran)\n', 'note')
        for e in tr.entries:
            pad = '    ' * e.depth
            if e.kind == 'block':
                t.insert('end', pad + '▸ ' + e.title + '   ', 'title')
                if e.path:
                    _link(studio, t, '✎ edit', lambda e=e: jump(studio, e.path, e.start, e.end), studio.ios_links)
                    t.insert('end', '  ' + Path(e.path).name + ':' + str(ios.line_of(e.path, e.start)), 'time')
                t.insert('end', '\n')
                lines = _dedent(e.text).split('\n')
                if len(lines) > CODE_LINES:
                    lines = lines[:CODE_LINES] + ['… (%d more lines)' % (len(lines) - CODE_LINES)]
                for ln in lines:
                    t.insert('end', pad + '  ' + ln + '\n', 'code')
            elif e.kind == 'state':
                t.insert('end', pad + '  ● ' + e.title + ':  ' + e.text + '\n', 'state')
            elif e.kind == 'print':
                t.insert('end', pad + '  › ' + e.text + '\n', 'print')
            elif e.kind in ('skip', 'device'):
                t.insert('end', pad + '  ⚠ ' + e.title + (':  ' + ' '.join(e.text.split())[:140] if e.text else '') + '  ', 'warn')
                if e.path:
                    _link(studio, t, 'go to', lambda e=e: jump(studio, e.path, e.start, e.end), studio.ios_links)
                t.insert('end', '\n')
            elif e.kind == 'event':
                t.insert('end', pad + '  ↩ ' + e.title + '\n', 'note')
            else:
                t.insert('end', pad + '  · ' + e.title + '\n', 'note')
    t.configure(state='disabled')
    t.see('1.0')


def _dedent(text):
    lines = text.replace('\t', '    ').split('\n')
    if len(lines) < 2:
        return text.strip()
    rest = [l for l in lines[1:] if l.strip()]
    if not rest:
        return text.strip()
    cut = min(len(l) - len(l.lstrip()) for l in rest)
    last = lines[-1]
    cut = min(cut, len(last) - len(last.lstrip())) if last.strip() else cut
    return '\n'.join([lines[0].strip()] + [l[cut:] for l in lines[1:]])


def _toggle_trace(studio, tr):
    if id(tr) in studio.ios_trace_open:
        studio.ios_trace_open.discard(id(tr))
    else:
        studio.ios_trace_open.add(id(tr))
    _refresh_ran(studio)


def _refresh_state(studio):
    tv = studio.ios_state
    rows = studio.ios.state_rows() if studio.ios.run else []
    sel = tv.selection()
    keep = studio.ios_state_keys.get(sel[0]) if sel else None
    tv.delete(*tv.get_children())
    studio.ios_state_keys = {}
    for label, value, key in rows:
        iid = tv.insert('', 'end', text=label, values=(value[:300],))
        studio.ios_state_keys[iid] = key
        if key == keep:
            tv.selection_set(iid)


def _refresh_console(studio):
    con = studio.ios.console
    sig = (len(con), con[-1] if con else None)
    if sig == studio._console_sig:
        return
    studio._console_sig = sig
    t = studio.ios_console
    t.configure(state='normal')
    t.delete('1.0', 'end')
    _clear_links(t, studio.ios_console_links)
    if not con:
        t.insert('end', 'print() output from the app appears here while you use it in Run mode.', 'note')
    for kind, text, path, line in con:
        tag = 'print' if kind == 'print' else 'warn' if kind in ('skip', 'device') else 'note'
        t.insert('end', ('› ' if kind == 'print' else '⚠ ' if tag == 'warn' else '· ') + text + '  ', tag)
        if path and line:
            _link(studio, t, f'{Path(path).name}:{line}', lambda p=path, l=line: jump_line(studio, p, l),
                  studio.ios_console_links)
        t.insert('end', '\n')
    t.configure(state='disabled')
    t.see('end')


def _highlight_ran(studio):
    """Tint, in the editor, the code the latest tap ran in the open file."""
    ed = studio.editor
    try:
        ed.tag_remove('ran', '1.0', 'end')
        ed.tag_configure('ran', background='#1b3324')
        ed.tag_lower('ran')
    except (tk.TclError, AttributeError):
        return
    if not studio.ios.traces or not studio.path:
        return
    for e in studio.ios.traces[-1].entries:
        if e.kind == 'block' and e.path and Path(e.path) == Path(studio.path) and e.end > e.start:
            ed.tag_add('ran', f'1.0+{e.start}c', f'1.0+{e.end}c')


# ------------------------------------------------------------------ actions
def jump(studio, path, start, end):
    """Open path in the editor with [start, end) selected, keeping the phone on its current screen."""
    path = Path(path)
    if studio.path is None or Path(studio.path) != path:
        if path not in studio.mapping.values():
            messagebox.showinfo('Open code', f'{path.name} is not part of the open project.')
            return False
        item = next(i for i, p in studio.mapping.items() if p == path)
        studio._keep_preview = True
        try:
            studio.files.selection_set(item)
            studio.load()
        finally:
            studio._keep_preview = False
    ed = studio.editor
    ed.tag_remove('sel', '1.0', 'end')
    ed.tag_add('sel', f'1.0+{start}c', f'1.0+{end}c')
    ed.mark_set('insert', f'1.0+{start}c')
    ed.see(f'1.0+{start}c')
    ed.focus_set()
    studio.status.set(f'Editing {path.name}: changes re-render the phone and keep the app state.')
    return True


def jump_line(studio, path, line):
    path = Path(path)
    text = studio.source() if studio.path and Path(studio.path) == path else path.read_text(encoding='utf-8', errors='replace')
    lines = text.split('\n')
    start = sum(len(l) + 1 for l in lines[:max(0, line - 1)])
    end = start + (len(lines[line - 1]) if 0 < line <= len(lines) else 0)
    return jump(studio, path, start, end)


def edit_state(studio):
    sel = studio.ios_state.selection()
    if not sel:
        return
    key = studio.ios_state_keys.get(sel[0])
    if key is None:
        return
    from tkinter.simpledialog import askstring
    import swift_runtime as rt
    cur = rt.fmt(studio.ios.state.get(key))
    value = askstring('Change value', rt.key_label(key), initialvalue=cur, parent=studio.r)
    if value is None:
        return
    try:
        studio.ios.set_state_value(key, value)
    except (ValueError, TypeError) as exc:
        messagebox.showinfo('Change value', str(exc))
        return
    studio.draw()


def reset_state(studio):
    ios = studio.ios
    ios.state.clear()
    ios.stack = []
    ios.presentation = None
    ios._appeared = set()
    studio.status.set('App state reset: the app starts fresh.')
    studio.draw()


def clear_traces(studio):
    studio.ios.traces.clear()
    studio._ran_sig = None
    refresh(studio)


def clear_console(studio):
    studio.ios.console.clear()
    studio._console_sig = None
    refresh(studio)


def _toggle_inspect(studio):
    studio.ios.inspect_only = bool(studio.ios_inspect_only.get())
    studio.status.set('Inspect only: taps show the code they would run without running it.'
                      if studio.ios.inspect_only else 'Taps run the app’s code again.')


def show_tab(studio, name):
    nb = getattr(studio, 'right_nb', None)
    tab = getattr(studio, 'right_tabs', {}).get(name)
    if nb is not None and tab is not None:
        try:
            nb.select(tab)
        except tk.TclError:
            pass
