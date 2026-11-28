"""Visual Xcode Studio look and feel: palette, fonts, ttk styles, icons and
Windows integration (DPI awareness, dark title bar, app icon).

Every step is defensive: if a style option is not supported by the local Tk,
it is skipped rather than stopping the application from starting.
"""
import base64
import sys
from pathlib import Path

import tkinter as tk
from tkinter import ttk

# ------------------------------------------------------------------ palette
BG = '#1e1f22'          # editor / fields
PANEL = '#25272b'       # side panels
HEADER = '#2b2d31'      # toolbar, panel headers
RAISED = '#34363b'      # buttons
HOVER = '#3e4147'
PRESSED = '#484b52'
BORDER = '#383a3f'
STAGE = '#161719'       # preview background behind the phone
STATUS = '#1a1b1e'
TEXT = '#e3e5e8'
DIM = '#a0a5ad'
FAINT = '#6c717a'
ACCENT = '#0a84ff'
ACCENT_HOVER = '#3b9cff'
ACCENT_PRESS = '#0a6fd6'
SELECT = '#1d4a7c'
SUCCESS = '#30d158'
WARNING = '#ffcc00'
DANGER = '#ff453a'

SYNTAX = {'keyword': '#fc5fa3', 'string': '#fc6a5d', 'comment': '#6c7986', 'number': '#d0bf69'}

UI_FAMILIES = ['Segoe UI Variable Text', 'Segoe UI', 'SF Pro Text', 'Helvetica Neue', 'Inter', 'DejaVu Sans', 'Helvetica']
CODE_FAMILIES = ['Cascadia Mono', 'Cascadia Code', 'Consolas', 'SF Mono', 'Menlo', 'JetBrains Mono', 'DejaVu Sans Mono', 'Courier New']

FONTS = {}


def prepare_platform():
    """Call before creating tk.Tk(): crisp text on high-DPI Windows displays."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
        try:   # taskbar groups under our own icon instead of python.exe
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('SnoopyTools.VisualXcodeStudio')
        except Exception:
            pass
    except Exception:
        pass


def _pick(root, families):
    try:
        from tkinter import font
        available = {f.lower() for f in font.families(root)}
    except Exception:
        return families[-1]
    for f in families:
        if f.lower() in available:
            return f
    return families[-1]


def scale(root):
    try:
        return max(1.0, float(root.winfo_fpixels('1i')) / 96.0)
    except Exception:
        return 1.0


def apply(root):
    """Apply the theme to the whole application."""
    ui = _pick(root, UI_FAMILIES)
    code = _pick(root, CODE_FAMILIES)
    FONTS.update(ui=(ui, 10), ui_small=(ui, 9), ui_bold=(ui, 10, 'bold'), title=(ui, 11, 'bold'),
                 section=(ui, 8, 'bold'), code=(code, 11), code_small=(code, 10), big=(ui, 20, 'bold'),
                 subtitle=(ui, 11))
    try:
        from tkinter import font
        for name in ('TkDefaultFont', 'TkTextFont', 'TkMenuFont', 'TkHeadingFont', 'TkCaptionFont',
                     'TkSmallCaptionFont', 'TkIconFont', 'TkTooltipFont'):
            try:
                font.nametofont(name, root).configure(family=ui, size=10 if name != 'TkSmallCaptionFont' else 9)
            except Exception:
                pass
        try:
            font.nametofont('TkFixedFont', root).configure(family=code, size=11)
        except Exception:
            pass
    except Exception:
        pass

    try:
        root.configure(bg=PANEL)
    except Exception:
        pass
    _option_database(root)
    style = ttk.Style(root)
    try:
        style.theme_use('clam')
    except Exception:
        pass
    sc = scale(root)
    _styles(style, sc)
    _windows_chrome(root)
    return style


def _option_database(root):
    opts = [
        ('*Text.background', BG), ('*Text.foreground', TEXT), ('*Text.insertBackground', TEXT),
        ('*Text.selectBackground', SELECT), ('*Text.selectForeground', TEXT), ('*Text.relief', 'flat'),
        ('*Text.borderWidth', 0), ('*Text.highlightThickness', 0),
        ('*Listbox.background', PANEL), ('*Listbox.foreground', TEXT), ('*Listbox.selectBackground', SELECT),
        ('*Listbox.selectForeground', TEXT), ('*Listbox.relief', 'flat'), ('*Listbox.borderWidth', 0),
        ('*Listbox.highlightThickness', 0),
        ('*Canvas.background', BG), ('*Canvas.highlightThickness', 0),
        ('*Menu.background', HEADER), ('*Menu.foreground', TEXT), ('*Menu.activeBackground', ACCENT),
        ('*Menu.activeForeground', '#ffffff'), ('*Menu.relief', 'flat'), ('*Menu.borderWidth', 1),
        ('*Menu.activeBorderWidth', 0), ('*Menu.tearOff', 0), ('*Menu.disabledForeground', FAINT),
        ('*Toplevel.background', PANEL),
        ('*TCombobox*Listbox.background', HEADER), ('*TCombobox*Listbox.foreground', TEXT),
        ('*TCombobox*Listbox.selectBackground', ACCENT), ('*TCombobox*Listbox.selectForeground', '#ffffff'),
    ]
    for key, value in opts:
        try:
            root.option_add(key, value)
        except Exception:
            pass


def _cfg(style, name, **kw):
    try:
        style.configure(name, **kw)
    except Exception:
        for k, v in kw.items():           # apply what this Tk understands
            try:
                style.configure(name, **{k: v})
            except Exception:
                pass


def _map(style, name, **kw):
    try:
        style.map(name, **kw)
    except Exception:
        pass


def _styles(style, sc):
    f = FONTS
    _cfg(style, '.', background=PANEL, foreground=TEXT, fieldbackground=BG, bordercolor=BORDER,
         darkcolor=PANEL, lightcolor=PANEL, troughcolor=PANEL, focuscolor=PANEL, selectbackground=SELECT,
         selectforeground=TEXT, insertcolor=TEXT, font=f['ui'], borderwidth=0)
    _map(style, '.', foreground=[('disabled', FAINT)])

    for name, bg in (('TFrame', PANEL), ('Toolbar.TFrame', HEADER), ('Header.TFrame', HEADER),
                     ('Stage.TFrame', STAGE), ('Status.TFrame', STATUS), ('Card.TFrame', HEADER),
                     ('Editor.TFrame', BG)):
        _cfg(style, name, background=bg)

    _cfg(style, 'TLabel', background=PANEL, foreground=TEXT)
    _cfg(style, 'Dim.TLabel', background=PANEL, foreground=DIM)
    _cfg(style, 'Section.TLabel', background=PANEL, foreground=FAINT, font=f['section'], padding=(2, 10, 2, 4))
    _cfg(style, 'Toolbar.TLabel', background=HEADER, foreground=TEXT)
    _cfg(style, 'ToolbarDim.TLabel', background=HEADER, foreground=DIM)
    _cfg(style, 'AppTitle.TLabel', background=HEADER, foreground=TEXT, font=f['title'])
    _cfg(style, 'Header.TLabel', background=HEADER, foreground=DIM, font=f['ui_small'])
    _cfg(style, 'Status.TLabel', background=STATUS, foreground=DIM, font=f['ui_small'], padding=(8, 3))
    _cfg(style, 'Mode.TLabel', background=ACCENT, foreground='#ffffff', font=('{}'.format(f['ui'][0]), 8, 'bold'), padding=(8, 2))
    _cfg(style, 'ModeRun.TLabel', background=SUCCESS, foreground='#06210f', font=('{}'.format(f['ui'][0]), 8, 'bold'), padding=(8, 2))
    _cfg(style, 'Stage.TLabel', background=STAGE, foreground=DIM)
    _cfg(style, 'WelcomeTitle.TLabel', background=HEADER, foreground=TEXT, font=f['big'])
    _cfg(style, 'WelcomeSub.TLabel', background=HEADER, foreground=DIM, font=f['subtitle'])
    _cfg(style, 'Card.TLabel', background=HEADER, foreground=TEXT)
    _cfg(style, 'CardDim.TLabel', background=HEADER, foreground=DIM, font=f['ui_small'])

    pad = (10, 5)
    _cfg(style, 'TButton', background=RAISED, foreground=TEXT, bordercolor=RAISED, lightcolor=RAISED,
         darkcolor=RAISED, relief='flat', padding=pad, anchor='center', focuscolor=RAISED)
    _map(style, 'TButton', background=[('pressed', PRESSED), ('active', HOVER), ('disabled', PANEL)],
         bordercolor=[('focus', ACCENT)], lightcolor=[('pressed', PRESSED), ('active', HOVER)],
         darkcolor=[('pressed', PRESSED), ('active', HOVER)])
    _cfg(style, 'Accent.TButton', background=ACCENT, foreground='#ffffff', bordercolor=ACCENT,
         lightcolor=ACCENT, darkcolor=ACCENT, font=f['ui_bold'], focuscolor=ACCENT)
    _map(style, 'Accent.TButton', background=[('pressed', ACCENT_PRESS), ('active', ACCENT_HOVER)],
         lightcolor=[('pressed', ACCENT_PRESS), ('active', ACCENT_HOVER)],
         darkcolor=[('pressed', ACCENT_PRESS), ('active', ACCENT_HOVER)])
    _cfg(style, 'Danger.TButton', background=RAISED, foreground='#ff8a80')
    _map(style, 'Danger.TButton', background=[('pressed', '#5c2320'), ('active', '#4a2422')])
    for name, bg in (('Tool.TButton', HEADER), ('Flat.TButton', PANEL), ('Card.TButton', HEADER)):
        _cfg(style, name, background=bg, bordercolor=bg, lightcolor=bg, darkcolor=bg, padding=(6, 4),
             focuscolor=bg)
        _map(style, name, background=[('pressed', PRESSED), ('active', HOVER)],
             lightcolor=[('pressed', PRESSED), ('active', HOVER)], darkcolor=[('pressed', PRESSED), ('active', HOVER)])
    _cfg(style, 'Link.TButton', background=HEADER, foreground=ACCENT_HOVER, bordercolor=HEADER, lightcolor=HEADER,
         darkcolor=HEADER, padding=(2, 2), anchor='w', focuscolor=HEADER)
    _map(style, 'Link.TButton', foreground=[('active', '#7dbaff')], background=[('active', HEADER)])
    _cfg(style, 'Tool.TMenubutton', background=HEADER, foreground=TEXT, bordercolor=HEADER, lightcolor=HEADER,
         darkcolor=HEADER, padding=(6, 4), arrowcolor=DIM, relief='flat')
    _map(style, 'Tool.TMenubutton', background=[('pressed', PRESSED), ('active', HOVER)])

    # segmented Design | Run control
    for name in ('Segment.Toolbutton', 'Toolbutton'):
        _cfg(style, name, background=RAISED, foreground=DIM, bordercolor=RAISED, lightcolor=RAISED,
             darkcolor=RAISED, padding=(14, 4), anchor='center', font=f['ui_small'], focuscolor=RAISED)
        _map(style, name, background=[('selected', ACCENT), ('active', HOVER)],
             foreground=[('selected', '#ffffff'), ('active', TEXT)],
             lightcolor=[('selected', ACCENT)], darkcolor=[('selected', ACCENT)], bordercolor=[('selected', ACCENT)])

    for name, bg in (('TCheckbutton', PANEL), ('Header.TCheckbutton', HEADER)):
        _cfg(style, name, background=bg, foreground=DIM, indicatorbackground=BG, indicatorforeground='#ffffff',
             indicatormargin=(0, 0, 6, 0), focuscolor=bg, font=f['ui_small'])
        _map(style, name, indicatorbackground=[('selected', ACCENT), ('pressed', HOVER)],
             foreground=[('active', TEXT)], background=[('active', bg)])

    _cfg(style, 'TEntry', fieldbackground=BG, foreground=TEXT, bordercolor=BORDER, lightcolor=BG, darkcolor=BG,
         insertcolor=TEXT, padding=(6, 4))
    _map(style, 'TEntry', bordercolor=[('focus', ACCENT)], lightcolor=[('focus', ACCENT)])
    _cfg(style, 'TCombobox', fieldbackground=BG, background=RAISED, foreground=TEXT, bordercolor=BORDER,
         lightcolor=BG, darkcolor=BG, arrowcolor=DIM, padding=(6, 3), selectbackground=BG, selectforeground=TEXT)
    _map(style, 'TCombobox', fieldbackground=[('readonly', BG)], bordercolor=[('focus', ACCENT)],
         background=[('active', HOVER)])

    row = int(round(24 * sc))
    _cfg(style, 'Treeview', background=PANEL, fieldbackground=PANEL, foreground=TEXT, bordercolor=PANEL,
         lightcolor=PANEL, darkcolor=PANEL, rowheight=row, borderwidth=0, font=f['ui'])
    _map(style, 'Treeview', background=[('selected', SELECT)], foreground=[('selected', '#ffffff')])
    _cfg(style, 'Treeview.Heading', background=HEADER, foreground=DIM, bordercolor=BORDER, lightcolor=HEADER,
         darkcolor=HEADER, relief='flat', font=f['ui_small'], padding=(6, 4))
    _map(style, 'Treeview.Heading', background=[('active', HOVER)])
    try:
        style.layout('Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])   # no outer border
    except Exception:
        pass

    _cfg(style, 'TNotebook', background=PANEL, bordercolor=PANEL, lightcolor=PANEL, darkcolor=PANEL,
         tabmargins=(6, 6, 6, 0), borderwidth=0)
    _cfg(style, 'TNotebook.Tab', background=PANEL, foreground=FAINT, bordercolor=PANEL, lightcolor=PANEL,
         darkcolor=PANEL, padding=(12, 5), font=f['ui_small'], focuscolor=PANEL)
    _map(style, 'TNotebook.Tab', background=[('selected', HEADER), ('active', HOVER)],
         foreground=[('selected', TEXT), ('active', TEXT)], lightcolor=[('selected', ACCENT)],
         bordercolor=[('selected', HEADER)], expand=[('selected', (0, 0, 0, 0))])

    _cfg(style, 'TPanedwindow', background=BORDER)
    _cfg(style, 'Sash', sashthickness=max(4, int(4 * sc)), gripcount=0, background=BORDER, lightcolor=BORDER,
         bordercolor=BORDER)

    _cfg(style, 'TLabelframe', background=PANEL, bordercolor=BORDER, lightcolor=PANEL, darkcolor=PANEL,
         relief='solid', borderwidth=1, padding=(8, 6))
    _cfg(style, 'TLabelframe.Label', background=PANEL, foreground=FAINT, font=f['section'])

    thickness = max(10, int(10 * sc))
    for orient in ('Vertical', 'Horizontal'):
        name = orient + '.TScrollbar'
        _cfg(style, name, background=RAISED, troughcolor=PANEL, bordercolor=PANEL, lightcolor=RAISED,
             darkcolor=RAISED, arrowcolor=DIM, gripcount=0, arrowsize=thickness, width=thickness, relief='flat')
        _map(style, name, background=[('pressed', PRESSED), ('active', HOVER)],
             lightcolor=[('active', HOVER)], darkcolor=[('active', HOVER)])
        try:   # thin, arrow-less scrollbars
            style.layout(name, [(orient + '.Scrollbar.trough', {'sticky': 'ns' if orient == 'Vertical' else 'ew',
                                 'children': [(orient + '.Scrollbar.thumb', {'expand': '1', 'sticky': 'nswe'})]})])
        except Exception:
            pass
    _cfg(style, 'TSeparator', background=BORDER)
    _cfg(style, 'Toolbar.TSeparator', background=BORDER)
    _cfg(style, 'TProgressbar', background=ACCENT, troughcolor=BG, bordercolor=BG, lightcolor=ACCENT, darkcolor=ACCENT)


def _windows_chrome(root):
    """Dark title bar and the app icon (Windows 10 1809+ / 11)."""
    try:
        root.iconphoto(True, icon(root, 'logo', 32), icon(root, 'logo', 16), icon(root, 'logo', 64))
    except Exception:
        pass
    if sys.platform != 'win32':
        return
    ico = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'app.ico'
    try:
        if ico.exists():
            root.iconbitmap(default=str(ico))
    except Exception:
        pass
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        value = ctypes.c_int(1)
        for attribute in (20, 19):          # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
    except Exception:
        pass


def dark_title(window):
    """Apply the dark title bar to a Toplevel (call after it is created)."""
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:
        pass


# ------------------------------------------------------------------ icons
_ICON_CACHE = {}


def icon(root, name, size=None):
    """Return a cached PhotoImage for an embedded icon, sized for the display DPI."""
    if size is None:
        s = scale(root)
        size = 16 if s < 1.3 else 24 if s < 1.8 else 32
    key = (id(root), name, size)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    try:
        from icons import ICONS
        data = ICONS.get(f'{name}@{size}') or ICONS.get(f'{name}@16')
        img = tk.PhotoImage(master=root, data=data, format='png') if data else ''
    except Exception:
        img = ''
    _ICON_CACHE[key] = img
    return img


FILE_ICONS = {'.swift': 'swift', '.json': 'json', '.plist': 'plist', '.png': 'image', '.jpg': 'image',
              '.jpeg': 'image', '.gif': 'image', '.pdf': 'image', '.svg': 'image', '.storyboard': 'storyboard',
              '.xib': 'storyboard', '.pbxproj': 'xcodeproj', '.xcodeproj': 'xcodeproj', '.xcworkspace': 'xcodeproj',
              '.md': 'text', '.txt': 'text', '.strings': 'text', '.xcstrings': 'json', '.yml': 'text', '.yaml': 'text',
              '.entitlements': 'plist', '.xcconfig': 'text', '.h': 'text', '.m': 'text', '.mm': 'text'}


def file_icon(root, path):
    path = Path(path)
    if path.is_dir():
        return icon(root, 'xcodeproj' if path.suffix in ('.xcodeproj', '.xcworkspace') else 'folder')
    return icon(root, FILE_ICONS.get(path.suffix.lower(), 'file'))


class Tooltip:
    """Small delayed tooltip for icon buttons."""

    def __init__(self, widget, text, delay=500):
        self.widget, self.text, self.delay = widget, text, delay
        self.tip = None
        self.job = None
        try:
            widget.bind('<Enter>', self._schedule, add='+')
            widget.bind('<Leave>', self._hide, add='+')
            widget.bind('<ButtonPress>', self._hide, add='+')
        except Exception:
            pass

    def _schedule(self, e=None):
        self._hide()
        try:
            self.job = self.widget.after(self.delay, self._show)
        except Exception:
            pass

    def _show(self):
        try:
            x = self.widget.winfo_rootx() + 8
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.configure(bg=BORDER)
            tk.Label(tw, text=self.text, bg=HEADER, fg=TEXT, font=FONTS.get('ui_small', 'TkDefaultFont'), padx=8, pady=4).pack(padx=1, pady=1)
            tw.wm_geometry(f'+{x}+{y}')
            self.tip = tw
        except Exception:
            self.tip = None

    def _hide(self, e=None):
        try:
            if self.job:
                self.widget.after_cancel(self.job)
            if self.tip is not None:
                self.tip.destroy()
        except Exception:
            pass
        self.job = None
        self.tip = None
