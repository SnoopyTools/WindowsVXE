"""Main window layout for Visual Xcode Studio.

Creates every widget Studio and the other modules rely on (files, screen_tree,
screen_query, preview, editor, tree, info, status, mode_label, source_label,
component_mode, syntax_guard) inside a professional IDE-style layout:

  toolbar  | logo · breadcrumb ·  [Design|Run] iPhone 15 Pro · actions · Build
  sidebar  | Files / Screens with icons and filters
  centre   | preview stage (phone) over the source editor with line numbers
  right    | Inspector (selection, actions, iOS preview tools, hierarchy) / Analysis
  status   | message · Ln/Col · language · mode pill
"""
import json
from pathlib import Path
import tkinter as tk
from tkinter import ttk

import ui_theme as T
import ios_panel

RECENT_FILE = Path.home() / '.visual_xcode_studio' / 'recent.json'
VERSION = 'v1.0 RC3'


def build(s):
    r = s.r
    T.apply(r)
    r.title('Visual Xcode Studio')
    r.geometry('1480x920')
    r.minsize(980, 620)
    s.project_name = ''
    s.breadcrumb = tk.StringVar(value='No project open')
    s.cursor_var = tk.StringVar(value='')
    s.ui_mode = tk.StringVar(value='design')
    s.syntax_guard = tk.BooleanVar(value=False)
    s.component_mode = tk.BooleanVar(value=False)
    s.component_tabs = {}
    s.component_model = None
    s.drag = None
    s.job = None
    s.tooltips = []

    _menus(s)
    _toolbar(s)
    s.status = tk.StringVar(value='Open a project folder, ZIP or the demo. Your original files are never modified.')
    _statusbar(s)

    main = ttk.Panedwindow(r, orient='horizontal')
    main.pack(fill='both', expand=True)
    s.main_pane = main
    side = ttk.Frame(main)
    centre = ttk.Frame(main)
    right = ttk.Frame(main)
    main.add(side, weight=1)
    main.add(centre, weight=6)
    main.add(right, weight=2)
    s.side_frame, s.right_frame = side, right

    _sidebar(s, side)
    controls, inspector = _centre(s, centre), None
    inspector = _inspector(s, right)
    ios_panel.install(s, controls, inspector)
    _welcome(s)
    _shortcuts(s)


# ------------------------------------------------------------------ menus
def _menus(s):
    r = s.r
    from github_panel import open_panel
    from remote_mac_window import open_remote_mac
    from preview_windows import expanded_window, screenshot_window
    from storyboard_window import open_storyboards
    from compiler_window import open_syntax
    from semantic_window import open_semantic
    from remote_index_window import open_remote_index
    from batch_removal_window import open_batch
    from simulator_session_window import open_session
    from environment_check import show_tools
    import sys

    def st():
        return sys.modules.get('studio') or sys.modules['__main__']

    bar = tk.Menu(r)
    r.configure(menu=bar)
    groups = [
        ('File', [('Open Folder…', s.open_folder, 'Ctrl+O'), ('Open ZIP…', s.open_zip, 'Ctrl+Shift+O'),
                  ('Open Swift File…', s.open_file, ''), ('Open Demo Project', s.open_demo, ''),
                  ('Saved Working Copies…', s.open_saved, ''), None,
                  ('Save', s.save_dialog, 'Ctrl+S'), ('Reload Source from Disk', s.reload_source, ''),
                  ('Export ZIP…', s.export, 'Ctrl+E'), None,
                  ('Save Preview as PNG…', lambda: ios_panel.save_png(s), ''), None,
                  ('Quit', lambda: _quit(s), 'Ctrl+Q')]),
        ('Edit', [('Undo Visual Edit', s.undo, 'Ctrl+Shift+Z'), None, ('Find File…', s.find_file, 'Ctrl+P'), None,
                  ('Edit Visual Properties…', s.properties, ''), ('Add Control…', s.add_control, ''),
                  ('Rename Label…', s.rename, 'F2'), ('Remove Selected Element', s.remove, 'Del')]),
        ('View', [('Design Mode', lambda: _set_mode(s, False), 'Shift+F5'), ('Run Preview', lambda: _set_mode(s, True), 'F5'),
                  ('Back', s.preview_back, 'Alt+Left'), None,
                  ('Toggle Sidebar', lambda: _toggle(s, 'side'), 'Ctrl+1'),
                  ('Toggle Inspector', lambda: _toggle(s, 'right'), 'Ctrl+2'), None,
                  ('Expanded Custom Views (legacy)…', lambda: expanded_window(s, st().mask, st().end_group, st().elements, st().layout, st().CONTAINERS), ''),
                  ('UIKit Storyboard Inspector…', lambda: open_storyboards(s), '')]),
        ('Navigate', [('Open Screen / Target', s.open_screen, ''), ('Navigation Map…', s.navigation_map, ''),
                      ('Retarget Selected Link…', s.retarget_link, ''), ('References…', s.refs, ''),
                      ('Project Analysis…', s.analysis, '')]),
        ('Analyse', [('Compiler Syntax Tree…', lambda: open_syntax(s), ''),
                     ('Compiler-Resolved References…', lambda: open_semantic(s), ''),
                     ('Open Remote Semantic Index…', lambda: open_remote_index(s), ''), None,
                     ('Unused Screens…', s.unused_screens, ''), ('Unused Functions…', s.unused_review, ''),
                     ('Review Feature Dependencies…', s.feature_review, ''),
                     ('Multi-file Feature Removal…', lambda: open_batch(s), ''),
                     ('Unused Assets…', lambda: _unused_assets(s), '')]),
        ('Build', [('GitHub Build Setup…', s.build_setup, ''), ('GitHub Actions…', lambda: open_panel(r, s), 'Ctrl+B'), None,
                   ('Remote Mac Simulator…', lambda: open_remote_mac(r), ''),
                   ('Interactive Remote Simulator…', lambda: open_session(r, studio=s), ''),
                   ('Open Simulator Screenshot…', lambda: screenshot_window(r), '')]),
        ('Help', [('Keyboard Shortcuts', lambda: _shortcut_help(s), ''),
                  ('Environment and Dependencies…', lambda: show_tools(r), ''),
                  ('About Visual Xcode Studio', lambda: _about(s), '')]),
    ]
    for name, items in groups:
        m = tk.Menu(bar, tearoff=False)
        bar.add_cascade(label=name, menu=m)
        for it in items:
            if it is None:
                m.add_separator()
            else:
                label, fn, accel = it
                m.add_command(label=label, command=fn, accelerator=accel)


def _quit(s):
    if hasattr(s, 'close'):
        s.close()
    else:
        s.r.destroy()


def _unused_assets(s):
    import unused_assets_window
    unused_assets_window.open_window(s)


def _toggle(s, which):
    frame = s.side_frame if which == 'side' else s.right_frame
    panes = [str(p) for p in s.main_pane.panes()]
    if str(frame) in panes:
        s.main_pane.forget(frame)
    else:
        if which == 'side':
            s.main_pane.insert(0, frame, weight=1)
        else:
            s.main_pane.add(frame, weight=2)


def _set_mode(s, run):
    s.ui_mode.set('run' if run else 'design')
    s.set_mode(run)
    _mode_pill(s)


def _mode_pill(s):
    run = s.ui_mode.get() == 'run'
    try:
        s.mode_pill.configure(text='RUN' if run else 'DESIGN', style='ModeRun.TLabel' if run else 'Mode.TLabel')
    except Exception:
        pass


# ------------------------------------------------------------------ toolbar
def _tool(s, parent, icon, tip, cmd, text=''):
    b = ttk.Button(parent, image=T.icon(s.r, icon), text=text, compound='left' if text else 'image',
                   style='Tool.TButton', command=cmd)
    s.tooltips.append(T.Tooltip(b, tip))
    return b


def _toolbar(s):
    from github_panel import open_panel
    r = s.r
    bar = ttk.Frame(r, style='Toolbar.TFrame', padding=(10, 6))
    bar.pack(fill='x')
    ttk.Label(bar, image=T.icon(r, 'logo', 24 if T.scale(r) < 1.3 else 32), style='Toolbar.TLabel').pack(side='left', padx=(0, 8))
    ttk.Label(bar, text='Visual Xcode Studio', style='AppTitle.TLabel').pack(side='left')
    ttk.Separator(bar, orient='vertical').pack(side='left', fill='y', padx=12, pady=2)
    ttk.Label(bar, textvariable=s.breadcrumb, style='ToolbarDim.TLabel').pack(side='left')

    right = ttk.Frame(bar, style='Toolbar.TFrame')
    right.pack(side='right')
    open_btn = ttk.Menubutton(right, image=T.icon(r, 'open'), text='Open', compound='left', style='Tool.TMenubutton')
    m = tk.Menu(open_btn, tearoff=False)
    m.add_command(label='Folder…', command=s.open_folder)
    m.add_command(label='ZIP…', command=s.open_zip)
    m.add_command(label='Swift File…', command=s.open_file)
    m.add_separator()
    m.add_command(label='Demo Project', command=s.open_demo)
    open_btn['menu'] = m
    open_btn.pack(side='left', padx=2)
    for icon, tip, cmd in (('save', 'Save (Ctrl+S)', s.save_dialog), ('undo', 'Undo visual edit (Ctrl+Shift+Z)', s.undo),
                           ('search', 'Find file (Ctrl+P)', s.find_file), ('export', 'Export ZIP (Ctrl+E)', s.export)):
        _tool(s, right, icon, tip, cmd).pack(side='left', padx=1)
    ttk.Separator(right, orient='vertical').pack(side='left', fill='y', padx=8, pady=2)
    _tool(s, right, 'sidebar', 'Toggle sidebar (Ctrl+1)', lambda: _toggle(s, 'side')).pack(side='left', padx=1)
    _tool(s, right, 'inspector', 'Toggle inspector (Ctrl+2)', lambda: _toggle(s, 'right')).pack(side='left', padx=1)
    ttk.Separator(right, orient='vertical').pack(side='left', fill='y', padx=8, pady=2)
    b = ttk.Button(right, text='Build', image=T.icon(r, 'build'), compound='left', style='Accent.TButton',
                   command=lambda: open_panel(r, s))
    b.pack(side='left', padx=(2, 0))
    s.tooltips.append(T.Tooltip(b, 'Build on GitHub Actions (Ctrl+B)'))

    mid = ttk.Frame(bar, style='Toolbar.TFrame')
    mid.pack(side='left', expand=True)
    seg = ttk.Frame(mid, style='Toolbar.TFrame')
    seg.pack(side='left')
    ttk.Radiobutton(seg, text='Design', image=T.icon(r, 'design'), compound='left', value='design',
                    variable=s.ui_mode, style='Segment.Toolbutton', command=lambda: _set_mode(s, False)).pack(side='left')
    ttk.Radiobutton(seg, text='Run', image=T.icon(r, 'play'), compound='left', value='run',
                    variable=s.ui_mode, style='Segment.Toolbutton', command=lambda: _set_mode(s, True)).pack(side='left')
    ttk.Label(mid, image=T.icon(r, 'phone'), text=' iPhone 15 Pro · iOS 18', compound='left',
              style='ToolbarDim.TLabel').pack(side='left', padx=(14, 0))


# ------------------------------------------------------------------ sidebar
def _sidebar(s, side):
    r = s.r
    nb = ttk.Notebook(side)
    nb.pack(fill='both', expand=True)
    s.sidebar_tabs = nb
    files = ttk.Frame(nb, padding=(4, 6, 0, 0))
    screens = ttk.Frame(nb, padding=(4, 6, 0, 0))
    nb.add(files, text='  Files  ')
    nb.add(screens, text='  Screens  ')

    ttk.Label(files, text='PROJECT', style='Section.TLabel').pack(anchor='w', padx=6)
    holder = ttk.Frame(files)
    holder.pack(fill='both', expand=True)
    s.files = ttk.Treeview(holder, show='tree', selectmode='browse')
    sb = ttk.Scrollbar(holder, orient='vertical', command=s.files.yview)
    s.files.configure(yscrollcommand=sb.set)
    sb.pack(side='right', fill='y')
    s.files.pack(fill='both', expand=True)
    s.files.bind('<<TreeviewSelect>>', s.load)

    top = ttk.Frame(screens)
    top.pack(fill='x', padx=(2, 6))
    s.screen_query = tk.StringVar()
    e = ttk.Entry(top, textvariable=s.screen_query)
    e.pack(side='left', fill='x', expand=True)
    _placeholder(e, s.screen_query, 'Filter screens')
    b = _tool(s, top, 'refresh', 'Refresh screens', s.refresh_screens)
    b.configure(style='Flat.TButton')
    b.pack(side='left', padx=(4, 0))
    ttk.Label(screens, text='SWIFTUI SCREENS', style='Section.TLabel').pack(anchor='w', padx=6)
    holder = ttk.Frame(screens)
    holder.pack(fill='both', expand=True)
    s.screen_tree = ttk.Treeview(holder, show='tree', selectmode='browse')
    sb = ttk.Scrollbar(holder, orient='vertical', command=s.screen_tree.yview)
    s.screen_tree.configure(yscrollcommand=sb.set)
    sb.pack(side='right', fill='y')
    s.screen_tree.pack(fill='both', expand=True)
    s.screen_tree.bind('<Double-1>', s.go_screen)
    s.screen_tree.bind('<Return>', s.go_screen)
    s.screen_symbols = []
    s.screen_visible = []
    s.screen_query.trace_add('write', lambda *_: s.filter_screens())
    e.event_generate('<FocusOut>') if False else None
    try:
        s.screen_query.set('Filter screens')
        e.placeholder['hint'] = True
        e.configure(foreground=T.FAINT)
    except Exception:
        pass


def _placeholder(entry, var, text):
    """Grey hint text shown while an Entry is empty and unfocused."""
    state = {'hint': False}

    def show(e=None):
        if not var.get():
            state['hint'] = True
            var.set(text)
            try:
                entry.configure(foreground=T.FAINT)
            except Exception:
                pass

    def hide(e=None):
        if state['hint']:
            state['hint'] = False
            var.set('')
            try:
                entry.configure(foreground=T.TEXT)
            except Exception:
                pass

    entry.bind('<FocusIn>', hide, add='+')
    entry.bind('<FocusOut>', show, add='+')
    entry.placeholder = state
    entry.placeholder_text = text


def query_text(s):
    """Filter text without the placeholder hint."""
    v = s.screen_query.get() or ''
    return '' if v == 'Filter screens' else v


# ------------------------------------------------------------------ centre
def _centre(s, centre):
    r = s.r
    split = ttk.Panedwindow(centre, orient='vertical')
    split.pack(fill='both', expand=True)
    stage = ttk.Frame(split, style='Stage.TFrame')
    editor = ttk.Frame(split, style='Editor.TFrame')
    split.add(stage, weight=3)
    split.add(editor, weight=2)

    head = ttk.Frame(stage, style='Header.TFrame', padding=(10, 4))
    head.pack(fill='x')
    ttk.Label(head, image=T.icon(r, 'eye'), style='Header.TLabel').pack(side='left', padx=(0, 6))
    s.mode_label = tk.StringVar(value='Preview')
    ttk.Label(head, textvariable=s.mode_label, style='Header.TLabel').pack(side='left')
    controls = ttk.Frame(head, style='Header.TFrame')
    controls.pack(side='right')
    b = _tool(s, controls, 'undo', 'Back (Alt+Left)', s.preview_back)
    b.configure(style='Tool.TButton')
    b.pack(side='right', padx=(6, 0))
    ttk.Checkbutton(controls, text='Validate edits', variable=s.syntax_guard, style='Header.TCheckbutton').pack(side='right', padx=6)
    ttk.Checkbutton(controls, text='Legacy expanded components', variable=s.component_mode, command=s.draw,
                    style='Header.TCheckbutton').pack(side='right', padx=6)
    s.preview_controls = controls

    body = ttk.Frame(stage, style='Stage.TFrame')
    body.pack(fill='both', expand=True)
    s.stage_body = body
    s.preview = tk.Canvas(body, bg=T.STAGE, highlightthickness=0, height=360, bd=0)
    ps = ttk.Scrollbar(body, orient='vertical', command=s.preview.yview)
    s.preview.configure(yscrollcommand=ps.set)
    ps.pack(side='right', fill='y')
    s.preview.pack(fill='both', expand=True)
    p = s.preview
    p.bind('<MouseWheel>', lambda e: p.yview_scroll(-int(e.delta / 120), 'units'))
    p.bind('<Button-4>', lambda e: p.yview_scroll(-1, 'units'))
    p.bind('<Button-5>', lambda e: p.yview_scroll(1, 'units'))
    p.bind('<Configure>', lambda e: s.draw())
    p.bind('<ButtonRelease-1>', s.drop_control)

    # editor
    ehead = ttk.Frame(editor, style='Header.TFrame', padding=(10, 4))
    ehead.pack(fill='x')
    s.source_icon = ttk.Label(ehead, image=T.icon(r, 'swift'), style='Header.TLabel')
    s.source_icon.pack(side='left', padx=(0, 6))
    s.source_label = tk.StringVar(value='No file')
    ttk.Label(ehead, textvariable=s.source_label, style='Header.TLabel').pack(side='left')
    ttk.Label(ehead, textvariable=s.cursor_var, style='Header.TLabel').pack(side='right')
    frame = ttk.Frame(editor, style='Editor.TFrame')
    frame.pack(fill='both', expand=True)
    s.gutter = tk.Canvas(frame, width=48, bg=T.BG, highlightthickness=0, bd=0)
    s.gutter.pack(side='left', fill='y')
    s.editor = tk.Text(frame, bg=T.BG, fg=T.TEXT, insertbackground=T.TEXT, undo=True, font=T.FONTS['code'],
                       wrap='none', height=19, relief='flat', bd=0, padx=8, pady=6, selectbackground=T.SELECT,
                       highlightthickness=0, spacing1=1, spacing3=1, insertwidth=2)
    ys = ttk.Scrollbar(frame, orient='vertical', command=lambda *a: (s.editor.yview(*a), _gutter(s)))
    xs = ttk.Scrollbar(editor, orient='horizontal', command=s.editor.xview)

    def yscroll(*a):
        ys.set(*a)
        _gutter(s)
    s.editor.configure(yscrollcommand=yscroll, xscrollcommand=xs.set)
    ys.pack(side='right', fill='y')
    xs.pack(side='bottom', fill='x')
    s.editor.pack(fill='both', expand=True)
    s.editor.tag_config('selection_node', background='#2c4a66')
    s.editor.bind('<KeyRelease>', lambda e: (s.schedule(e), _cursor(s)))
    s.editor.bind('<ButtonRelease-1>', lambda e: _cursor(s), add='+')
    s.editor.bind('<Configure>', lambda e: _gutter(s), add='+')
    for tag, color in T.SYNTAX.items():
        s.editor.tag_config(tag, foreground=color)
    return controls


def _gutter(s):
    g = getattr(s, 'gutter', None)
    if g is None:
        return
    try:
        g.delete('all')
        i = s.editor.index('@0,0')
        while True:
            dl = s.editor.dlineinfo(i)
            if dl is None:
                break
            line = str(i).split('.')[0]
            g.create_text(40, dl[1] + dl[3] / 2, anchor='e', text=line, fill=T.FAINT, font=T.FONTS.get('code_small'))
            nxt = s.editor.index(f'{i}+1line')
            if nxt == i:
                break
            i = nxt
    except Exception:
        pass


def _cursor(s):
    try:
        line, col = str(s.editor.index('insert')).split('.')
        s.cursor_var.set(f'Ln {line}, Col {int(col) + 1}')
    except Exception:
        pass
    _gutter(s)


# ------------------------------------------------------------------ inspector
def _inspector(s, right):
    from compiler_window import open_syntax
    from semantic_window import open_semantic
    from remote_index_window import open_remote_index
    r = s.r
    nb = ttk.Notebook(right)
    nb.pack(fill='both', expand=True)
    s.right_nb = nb
    ui = ttk.Frame(nb, padding=(10, 4, 10, 8))
    review = ttk.Frame(nb, padding=(10, 4, 10, 8))
    nb.add(ui, text='  Inspector  ')
    nb.add(review, text='  Analysis  ')

    ttk.Label(ui, text='SELECTION', style='Section.TLabel').pack(anchor='w')
    s.info = tk.Text(ui, height=7, bg=T.HEADER, fg=T.TEXT, font=T.FONTS['ui_small'], wrap='word', relief='flat',
                     bd=0, padx=8, pady=6, highlightthickness=0)
    s.info.pack(fill='x')
    s.info.insert('1.0', 'Click an element in the preview to inspect it.')

    ttk.Label(ui, text='EDIT', style='Section.TLabel').pack(anchor='w')
    grid = ttk.Frame(ui)
    grid.pack(fill='x')
    actions = [('Properties…', s.properties, 'gear'), ('Add control…', s.add_control, 'design'),
               ('Rename label…', s.rename, 'text'), ('Open target', s.open_screen, 'screen')]
    for i, (label, fn, icon) in enumerate(actions):
        ttk.Button(grid, text=label, image=T.icon(r, icon), compound='left', command=fn).grid(
            row=i // 2, column=i % 2, sticky='ew', padx=(0 if i % 2 == 0 else 4, 0), pady=2)
    grid.columnconfigure(0, weight=1, uniform='a')
    grid.columnconfigure(1, weight=1, uniform='a')
    ttk.Button(ui, text='Remove from screen', image=T.icon(r, 'trash'), compound='left', style='Danger.TButton',
               command=s.remove).pack(fill='x', pady=(4, 0))

    inspector = ttk.Frame(ui)
    inspector.pack(fill='x')

    ttk.Label(ui, text='HIERARCHY (LEGACY)', style='Section.TLabel').pack(anchor='w')
    holder = ttk.Frame(ui)
    holder.pack(fill='both', expand=True)
    s.tree = ttk.Treeview(holder, show='tree', height=6)
    sb = ttk.Scrollbar(holder, orient='vertical', command=s.tree.yview)
    s.tree.configure(yscrollcommand=sb.set)
    sb.pack(side='right', fill='y')
    s.tree.pack(fill='both', expand=True)
    s.tree.bind('<<TreeviewSelect>>', s.select)
    editbar = ttk.Frame(ui)
    editbar.pack(fill='x', pady=(4, 0))
    for label, op in (('Move up', 'up'), ('Move down', 'down'), ('Duplicate', 'duplicate')):
        ttk.Button(editbar, text=label, command=lambda op=op: s.edit_control(op)).pack(side='left', expand=True, fill='x', padx=1)

    from batch_removal_window import open_batch
    groups = [('PROJECT', [('Project analysis', s.analysis), ('Navigation map', s.navigation_map),
                           ('Review feature dependencies', s.feature_review),
                           ('Multi-file feature removal', lambda: open_batch(s))]),
              ('UNUSED CODE', [('Unused screens', s.unused_screens), ('Unused functions', s.unused_review),
                               ('Unused assets', lambda: _unused_assets(s))]),
              ('COMPILER', [('Compiler syntax tree', lambda: open_syntax(s)),
                            ('Compiler-resolved references', lambda: open_semantic(s)),
                            ('Open remote semantic index', lambda: open_remote_index(s))])]
    for title, items in groups:
        ttk.Label(review, text=title, style='Section.TLabel').pack(anchor='w')
        for label, fn in items:
            ttk.Button(review, text=label, command=fn, style='TButton').pack(fill='x', pady=2)
    return inspector


# ------------------------------------------------------------------ status bar
def _statusbar(s):
    bar = ttk.Frame(s.r, style='Status.TFrame')
    bar.pack(side='bottom', fill='x')
    s.mode_pill = ttk.Label(bar, text='DESIGN', style='Mode.TLabel')
    s.mode_pill.pack(side='left', padx=(6, 2), pady=3)
    ttk.Label(bar, textvariable=s.status, style='Status.TLabel').pack(side='left', fill='x', expand=True)
    ttk.Label(bar, text='Swift', style='Status.TLabel').pack(side='right')
    ttk.Label(bar, textvariable=s.cursor_var, style='Status.TLabel').pack(side='right')
    ttk.Label(bar, text=VERSION, style='Status.TLabel').pack(side='right')


# ------------------------------------------------------------------ welcome
def _welcome(s):
    r = s.r
    card = ttk.Frame(s.stage_body, style='Card.TFrame', padding=(36, 28))
    s.welcome = card
    ttk.Label(card, image=T.icon(r, 'logo', 64), style='Card.TLabel').pack(pady=(0, 10))
    ttk.Label(card, text='Visual Xcode Studio', style='WelcomeTitle.TLabel').pack()
    ttk.Label(card, text='Preview, redesign and trim iOS apps on Windows.', style='WelcomeSub.TLabel').pack(pady=(2, 18))
    row = ttk.Frame(card, style='Card.TFrame')
    row.pack()
    ttk.Button(row, text='Open Folder…', image=T.icon(r, 'open'), compound='left', style='Accent.TButton',
               command=s.open_folder).pack(side='left', padx=4)
    ttk.Button(row, text='Open ZIP…', image=T.icon(r, 'zip'), compound='left', command=s.open_zip).pack(side='left', padx=4)
    ttk.Button(row, text='Try the Demo', image=T.icon(r, 'play'), compound='left', command=s.open_demo).pack(side='left', padx=4)
    s.recent_box = ttk.Frame(card, style='Card.TFrame')
    s.recent_box.pack(fill='x', pady=(20, 0))
    ttk.Label(card, text='Projects are copied before editing. Originals are never changed.',
              style='CardDim.TLabel').pack(pady=(16, 0))
    refresh_recent(s)
    show_welcome(s, True)


def show_welcome(s, visible):
    try:
        if visible:
            s.welcome.place(relx=0.5, rely=0.46, anchor='center')
            s.welcome.lift()
        else:
            s.welcome.place_forget()
    except Exception:
        pass


def recent_projects():
    try:
        items = json.loads(RECENT_FILE.read_text(encoding='utf-8'))
        return [p for p in items if isinstance(p, str)][:8]
    except Exception:
        return []


def remember_project(path):
    try:
        path = str(Path(path).resolve())
        items = [p for p in recent_projects() if p != path]
        items.insert(0, path)
        RECENT_FILE.parent.mkdir(parents=True, exist_ok=True)
        RECENT_FILE.write_text(json.dumps(items[:8], indent=1), encoding='utf-8')
    except Exception:
        pass


def refresh_recent(s):
    box = getattr(s, 'recent_box', None)
    if box is None:
        return
    try:
        for w in box.winfo_children():
            w.destroy()
    except Exception:
        pass
    items = [p for p in recent_projects() if Path(p).exists()][:6]
    if not items:
        return
    ttk.Label(box, text='RECENT', style='CardDim.TLabel').pack(anchor='w')
    for p in items:
        path = Path(p)
        ttk.Button(box, text=f'{path.name}    {path.parent}', image=T.file_icon(s.r, path), compound='left',
                   style='Link.TButton', command=lambda path=path: s.import_project(path)).pack(fill='x')


# ------------------------------------------------------------------ shortcuts / dialogs
def _shortcuts(s):
    from github_panel import open_panel
    r = s.r
    binds = {'<Control-s>': s.save_dialog, '<Control-p>': s.find_file, '<Control-o>': s.open_folder,
             '<Control-O>': s.open_zip, '<Control-e>': s.export, '<Control-Z>': s.undo,
             '<F5>': lambda: _set_mode(s, True), '<Shift-F5>': lambda: _set_mode(s, False),
             '<Alt-Left>': s.preview_back, '<Control-Key-1>': lambda: _toggle(s, 'side'),
             '<Control-Key-2>': lambda: _toggle(s, 'right'), '<Control-b>': lambda: open_panel(r, s),
             '<F2>': s.rename, '<Control-q>': lambda: _quit(s)}
    for seq, fn in binds.items():
        r.bind(seq, lambda e, fn=fn: fn())
        # the editor's built-in Emacs keys (Ctrl+O/P/E/B...) must not also fire
        s.editor.bind(seq, lambda e, fn=fn: (fn(), 'break')[1])


def _dialog(s, title, rows):
    win = tk.Toplevel(s.r)
    win.title(title)
    win.transient(s.r)
    win.resizable(False, False)
    T.dark_title(win)
    frame = ttk.Frame(win, padding=(22, 18))
    frame.pack(fill='both', expand=True)
    for kind, text in rows:
        style = {'title': 'TLabel', 'dim': 'Dim.TLabel', 'section': 'Section.TLabel'}.get(kind, 'TLabel')
        lbl = ttk.Label(frame, text=text, style=style, justify='left')
        if kind == 'title':
            lbl.configure(font=T.FONTS.get('title', 'TkHeadingFont'))
        lbl.pack(anchor='w', pady=1)
    ttk.Button(frame, text='Close', style='Accent.TButton', command=win.destroy).pack(anchor='e', pady=(14, 0))
    return win


def _shortcut_help(s):
    rows = [('title', 'Keyboard shortcuts'), ('section', 'PROJECT'),
            ('', 'Ctrl+O  Open folder      Ctrl+Shift+O  Open ZIP      Ctrl+E  Export ZIP'),
            ('', 'Ctrl+S  Save      Ctrl+Shift+Z  Undo visual edit      Ctrl+P  Find file'),
            ('section', 'PREVIEW'),
            ('', 'F5  Run preview      Shift+F5  Design mode      Alt+Left  Back'),
            ('', 'Click  select element      Right-click  element options      Del  remove element'),
            ('section', 'WINDOW'),
            ('', 'Ctrl+1  Toggle sidebar      Ctrl+2  Toggle inspector      Ctrl+B  GitHub Actions')]
    _dialog(s, 'Keyboard Shortcuts', rows)


def _about(s):
    rows = [('title', f'Visual Xcode Studio {VERSION}'),
            ('dim', 'Import iOS source projects, preview SwiftUI screens, remove or redesign\n'
                    'interface elements on safe working copies, and build through GitHub Actions.'),
            ('dim', 'Built by gremlin247 with Claude.')]
    _dialog(s, 'About', rows)


def after_import(s, original, label=None):
    """Remember an imported project (folders only: ZIP temp folders vanish)."""
    if original is not None and Path(original).is_dir() and not str(original).startswith(tempfile_dir()):
        remember_project(original)
    refresh_recent(s)


def tempfile_dir():
    import tempfile
    return str(Path(tempfile.gettempdir()).resolve())


def after_activate(s, root, label=None):
    """Update chrome whenever a working copy becomes active (import or reopen)."""
    name = label
    if not name:
        try:
            meta = json.loads((Path(root).parent / 'workspace.json').read_text(encoding='utf-8'))
            name = meta.get('label') if isinstance(meta.get('label'), str) else None
        except Exception:
            name = None
    s.project_name = name or Path(root).name
    s.breadcrumb.set(s.project_name)
    show_welcome(s, False)


def after_load(s, path):
    try:
        rel = Path(path).relative_to(s.root)
        s.breadcrumb.set(f'{s.project_name}  ›  ' + '  ›  '.join(rel.parts))
        s.source_label.set(rel.name)
        img = T.file_icon(s.r, path)
        if img is not None:
            s.source_icon.configure(image=img)
    except Exception:
        pass
    _cursor(s)
