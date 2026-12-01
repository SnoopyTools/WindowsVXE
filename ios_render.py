"""iOS-style layout and rendering of a `view_tree` UI tree.

Produces a backend-neutral display list (rectangles, rounded rectangles,
text, lines, symbols, images) in iOS points plus hit regions that map
screen areas back to UI nodes (and so to exact source spans).

The layout follows SwiftUI's behaviour closely enough to be recognisable:
navigation bars with large/inline titles and toolbar items, search fields,
inset-grouped List/Form sections, stacks with spacing, alignment and
Spacer distribution, frames, padding, backgrounds, tab bars and safe-area
insets. It is an approximation: fonts are estimated, custom drawing,
GeometryReader maths and UIKit views are shown as labelled placeholders.
"""
from dataclasses import dataclass, field
from pathlib import Path
import json
import math
import re

from view_tree import UINode, Unknown, show, is_unknown

SCREEN_W, SCREEN_H = 393, 852
STATUS_H = 54
HOME_H = 34

COLORS = {
    'red': '#FF3B30', 'orange': '#FF9500', 'yellow': '#FFCC00', 'green': '#34C759', 'mint': '#00C7BE',
    'teal': '#30B0C7', 'cyan': '#32ADE6', 'blue': '#007AFF', 'indigo': '#5856D6', 'purple': '#AF52DE',
    'pink': '#FF2D55', 'brown': '#A2845E', 'gray': '#8E8E93', 'grey': '#8E8E93', 'black': '#000000',
    'white': '#FFFFFF', 'clear': None, 'primary': '#000000', 'secondary': '#8A8A8E', 'tertiary': '#C4C4C7',
    'accentColor': '#007AFF', 'accent': '#007AFF', 'label': '#000000', 'secondaryLabel': '#8A8A8E',
    'systemBackground': '#FFFFFF', 'secondarySystemBackground': '#F2F2F7', 'systemGroupedBackground': '#F2F2F7',
    'systemGray': '#8E8E93', 'systemGray2': '#AEAEB2', 'systemGray3': '#C7C7CC', 'systemGray4': '#D1D1D6',
    'systemGray5': '#E5E5EA', 'systemGray6': '#F2F2F7', 'quaternary': '#E5E5EA', 'background': '#FFFFFF',
    'systemBlue': '#007AFF', 'systemRed': '#FF3B30', 'systemGreen': '#34C759', 'systemOrange': '#FF9500',
}
DARK = {'primary': '#FFFFFF', 'label': '#FFFFFF', 'secondary': '#98989F', 'systemBackground': '#000000',
        'background': '#000000', 'systemGroupedBackground': '#000000', 'secondarySystemBackground': '#1C1C1E',
        'blue': '#0A84FF', 'accentColor': '#0A84FF', 'red': '#FF453A', 'green': '#30D158'}

FONTS = {   # size, weight
    'largeTitle': (34, 'bold'), 'title': (28, 'regular'), 'title2': (22, 'regular'), 'title3': (20, 'regular'),
    'headline': (17, 'semibold'), 'body': (17, 'regular'), 'callout': (16, 'regular'),
    'subheadline': (15, 'regular'), 'footnote': (13, 'regular'), 'caption': (12, 'regular'),
    'caption2': (11, 'regular'),
}

LIST_KINDS = {'List', 'Form'}


@dataclass
class Item:
    op: str                  # rect, text, line, symbol, image, oval
    x: float
    y: float
    w: float = 0
    h: float = 0
    fill: str = None
    stroke: str = None
    radius: float = 0
    text: str = ''
    size: float = 17
    weight: str = 'regular'
    align: str = 'left'      # left, center, right
    image: str = None
    italic: bool = False
    width: float = 1
    dash: bool = False


@dataclass
class Frame:
    items: list
    hits: list               # (x, y, w, h, node)
    width: float
    height: float
    notes: list = field(default_factory=list)


@dataclass
class Ctx:
    font: tuple = (17, 'regular')
    fg: str = None
    tint: str = '#007AFF'
    in_list: bool = False
    list_style: str = 'insetGrouped'
    button_style: str = ''
    dark: bool = False
    sel: object = None
    stack_axis: str = 'v'

    def copy(self, **kw):
        c = Ctx(**self.__dict__)
        c.__dict__.update(kw)
        return c


@dataclass
class Size:
    w: float
    h: float
    hflex: bool = False
    vflex: bool = False


class Renderer:
    def __init__(self, root=None, dark=False):
        self.root = Path(root) if root else None
        self.dark = dark
        self._assets = None

    # --------------------------------------------------------------- colours
    def color(self, name, default=None, opacity=None):
        if opacity is not None:
            base = self.color(name, default)
            if base and len(base) == 7:
                r, g, b = int(base[1:3], 16), int(base[3:5], 16), int(base[5:7], 16)
                f = max(0.0, min(1.0, opacity))
                return '#%02X%02X%02X' % tuple(int(c * f + 255 * (1 - f)) for c in (r, g, b))
            return base
        if name is None:
            return default
        if name == 'unresolved':
            return '#5E8FD8'
        if name == 'unresolved_bg':
            return '#F2F2F7' if not self.dark else '#1C1C1E'
        if isinstance(name, str) and name.startswith('#'):
            return name
        if isinstance(name, str) and name.startswith('asset:'):
            return self.asset_color(name[6:]) or default
        if self.dark and name in DARK:
            return DARK[name]
        if name in COLORS:
            return COLORS[name]
        return self.asset_color(name) or default

    def assets(self):
        if self._assets is None:
            self._assets = {}
            if self.root and self.root.is_dir():
                for p in self.root.rglob('*.colorset'):
                    self._assets.setdefault('color:' + p.stem, p)
                for p in self.root.rglob('*.imageset'):
                    self._assets.setdefault('image:' + p.stem, p)
        return self._assets

    def asset_color(self, name):
        p = self.assets().get('color:' + name)
        if not p:
            return None
        try:
            data = json.loads((p / 'Contents.json').read_text(encoding='utf-8'))
            for entry in data.get('colors', []):
                if any(a.get('value') == 'dark' for a in entry.get('appearances', [])) and not self.dark:
                    continue
                comp = entry['color']['components']
                vals = []
                for key in ('red', 'green', 'blue'):
                    v = str(comp[key])
                    f = int(v, 16) / 255 if v.startswith('0x') else float(v)
                    vals.append(round(f * 255) if f <= 1 else round(f))
                return '#%02X%02X%02X' % tuple(max(0, min(255, x)) for x in vals)
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return None

    def asset_image(self, name):
        p = self.assets().get('image:' + str(name))
        if not p:
            return None
        for f in sorted(p.iterdir()):
            if f.suffix.lower() in ('.png', '.gif'):
                return str(f)
        return None

    # --------------------------------------------------------------- entry
    def render(self, tree, presentation=None, width=SCREEN_W, height=SCREEN_H, selected=None, sheet=False, back=None):
        self.items = []
        self.hits = []
        self.notes = []
        self._mcache = {}
        self.selected = selected
        bg = self.color('systemBackground')
        root = tree
        # Navigation chrome: search the top of the tree for nav containers and chrome
        nav = self.find_nav(root)
        tabs = self.find_tabs(root)
        content_root = root
        tab_items = []
        if tabs is not None:
            tab_items, content_root, selected_tab = self.tab_content(tabs)
            nav = self.find_nav(content_root)
        chrome = self.collect_chrome(content_root)
        list_root = self.first_list(content_root)
        if list_root is not None and list_root.props.get('listStyle') not in ('plain', 'sidebar'):
            bg = self.color('systemGroupedBackground')
        has_nav = nav is not None or chrome.get('title') or chrome.get('toolbar') or back
        top = 16 if sheet else STATUS_H
        if back:
            chrome['back'] = back
        nav_h = 0
        if has_nav and not chrome.get('nav_hidden'):
            inline = chrome.get('display') == 'inline' or not chrome.get('title')
            nav_h = 44 + (52 if not inline else 0) + (46 if chrome.get('search') else 0)
        tab_h = 49 + HOME_H if tab_items else 0
        bottom_tools = [t for t in chrome.get('toolbar', []) if t.props.get('placement') == 'bottomBar']
        bottom_h = (44 if bottom_tools else 0)
        insets = chrome.get('bottom_insets', [])
        inset_sizes = []
        ctx = Ctx(dark=self.dark, tint=self.color(chrome.get('tint')) or self.color('accentColor'))
        for layer in insets:
            sz = self.measure_list(layer, width, ctx)
            inset_sizes.append(sz)
        inset_h = sum(s.h for s in inset_sizes)
        view_h = height - top - nav_h - tab_h - bottom_h - inset_h - (0 if tab_items else HOME_H)
        content_body = self.unwrap_nav(content_root)
        # measure content
        sz = self.measure(content_body, width, ctx)
        content_h = max(view_h, sz.h)
        total_h = top + nav_h + content_h + inset_h + bottom_h + tab_h + (0 if tab_items else HOME_H)
        self.rect(0, 0, width, total_h, bg)
        self.place(content_body, 0, top + nav_h, width, content_h if sz.vflex or content_h == view_h else sz.h, ctx,
                   avail_h=content_h)
        # status bar
        self.rect(0, 0, width, top, bg)
        if not sheet:
            self.text(24, 18, 60, '9:41', 17, 'semibold', self.color('primary'))
            self.rect(width - 40, 21, 26, 12, None, self.color('primary'), 3)
            self.rect(width - 38, 23, 19, 8, self.color('primary'), None, 2)
        if nav_h:
            self.draw_nav(chrome, 0, top, width, nav_h, ctx, bg)
        y = top + nav_h + content_h
        for layer, s in zip(insets, inset_sizes):
            self.place_list(layer, 0, y, width, s.h, ctx)
            y += s.h
        if bottom_tools:
            self.rect(0, y, width, bottom_h, self.color('secondarySystemBackground'))
            self.line(0, y, width, y, '#C6C6C8')
            self.toolbar_row(bottom_tools, 16, y + 10, width - 32, ctx, spread=True)
            y += bottom_h
        if tab_items:
            self.draw_tabbar(tab_items, selected_tab, 0, y, width, ctx)
        elif not sheet:
            self.rect(width / 2 - 67, total_h - 13, 134, 5, self.color('primary'), None, 3)
        overlay_from = None
        if presentation is not None:
            overlay_from = len(self.hits)
            self.draw_presentation(presentation, width, total_h, ctx)
        frame = Frame(self.items, self.hits, width, total_h, self.notes)
        frame.overlay_from = overlay_from
        return frame

    # --------------------------------------------------------------- primitives
    def rect(self, x, y, w, h, fill, stroke=None, radius=0, dash=False):
        if w <= 0 or h <= 0:
            return
        self.items.append(Item('rect', x, y, w, h, fill=fill, stroke=stroke, radius=radius, dash=dash))

    def oval(self, x, y, w, h, fill, stroke=None):
        self.items.append(Item('oval', x, y, w, h, fill=fill, stroke=stroke))

    def line(self, x1, y1, x2, y2, color, width=1):
        self.items.append(Item('line', x1, y1, x2 - x1, y2 - y1, stroke=color, width=width))

    def text(self, x, y, w, text, size, weight, color, align='left', italic=False):
        text = ' '.join(str(text).split()) if text and '\n' in str(text) else text
        if text:
            self.items.append(Item('text', x, y, w, size * 1.25, fill=color, text=text, size=size, weight=weight,
                                   align=align, italic=italic))

    def symbol(self, x, y, size, name, color):
        self.items.append(Item('symbol', x, y, size, size, stroke=color, text=name or ''))

    def hit(self, node, x, y, w, h):
        self.hits.append((x, y, w, h, node))
        if self.selected is not None and node is self.selected:
            self.items.append(Item('rect', x - 1, y - 1, w + 2, h + 2, stroke='#FF9F0A', radius=4, width=2))

    # --------------------------------------------------------------- tree queries
    def find_nav(self, node, depth=0):
        if node is None or depth > 6:
            return None
        if node.kind in ('NavigationStack', 'NavigationView', 'NavigationSplitView'):
            return node
        if node.kind in ('Group', 'Custom', 'Layout') or node.component:
            for c in node.children:
                r = self.find_nav(c, depth + 1)
                if r is not None:
                    return r
        return None

    def find_tabs(self, node, depth=0):
        if node is None or depth > 6:
            return None
        if node.kind == 'TabView':
            return node
        if node.kind in ('Group', 'NavigationStack', 'NavigationView') or node.component:
            for c in node.children:
                r = self.find_tabs(c, depth + 1)
                if r is not None:
                    return r
        return None

    def tab_content(self, tabs):
        items = []
        pages = []
        for c in tabs.children:
            for page in ([c] if c.kind != 'ForEach' else c.children):
                label = page.chrome.get('tab') or []
                title, icon = '', ''
                for l in label:
                    title = title or l.text
                    icon = icon or l.system_image
                    for ch in l.children:
                        title = title or ch.text
                        icon = icon or ch.system_image
                badge = page.chrome.get('badge')
                items.append((title or page.component or page.name, icon, page, badge))
                pages.append(page)
        sel = 0
        if tabs.binding is not None and tabs.value is not None and not is_unknown(tabs.value):
            for i, page in enumerate(pages):
                if page.props.get('tag') is not None and show(page.props['tag']) == show(tabs.value):
                    sel = i
        sel = tabs.props.get('selected_index', sel)
        if not pages:
            return [], tabs, 0
        sel = max(0, min(sel, len(pages) - 1))
        return items, pages[sel], sel

    def unwrap_nav(self, node):
        if node.kind in ('NavigationStack', 'NavigationView') and len(node.children) == 1:
            child = node.children[0]
            return self.unwrap_nav(child)
        if node.kind == 'NavigationSplitView' and node.children:
            return node.children[0] if len(node.children) == 1 else _group(node.children)
        if node.kind in ('NavigationStack', 'NavigationView'):
            return _group(node.children)
        return node

    def collect_chrome(self, node):
        chrome = {}
        bottom = []

        def visit(n, depth):
            if depth > 30:
                return
            for k, v in n.chrome.items():
                if k == 'toolbar':
                    chrome.setdefault('toolbar', []).extend(v)
                elif k not in ('tab', 'badge'):
                    chrome.setdefault(k, v)
            for name, edge, layer in n.props.get('layers', []):
                if name == 'safeAreaInset' and edge == 'bottom' and depth < 4:
                    bottom.append(_group(layer))
            if n.props.get('tint') and 'tint' not in chrome:
                chrome['tint'] = n.props['tint']
            if n.props.get('nav_hidden'):
                chrome['nav_hidden'] = True
            if n.kind in LIST_KINDS or n.kind in ('ScrollView',):
                # chrome is commonly attached to the list itself; don't descend into rows
                return
            for c in n.children:
                visit(c, depth + 1)

        visit(node, 0)
        chrome['bottom_insets'] = bottom
        return chrome

    def first_list(self, node, depth=0):
        if depth > 8:
            return None
        if node.kind in LIST_KINDS:
            return node
        if node.kind in ('VStack', 'Group', 'NavigationStack', 'NavigationView', 'ZStack') or node.component:
            for c in node.children:
                r = self.first_list(c, depth + 1)
                if r is not None:
                    return r
        return None

    # --------------------------------------------------------------- nav bar / tab bar
    def draw_nav(self, chrome, x, y, w, h, ctx, bg):
        self.rect(x, y, w, h, bg)
        title = chrome.get('title') or ''
        inline = chrome.get('display') == 'inline' or not title
        tools = [t for t in chrome.get('toolbar', []) if t.props.get('placement') not in ('bottomBar', 'keyboard', 'status', 'principal')
                 and t.name not in ('ToolbarTitleMenu', 'ToolbarSpacer')]
        leading = [t for t in tools if t.props.get('placement') in ('navigationBarLeading', 'topBarLeading', 'cancellationAction')]
        trailing = [t for t in tools if t not in leading]
        if inline:
            self.text(x + 80, y + 11, w - 160, title, 17, 'semibold', self.color('primary'), 'center')
        else:
            self.text(x + 16, y + 48, w - 32, title, 34, 'bold', self.color('primary'))
        if chrome.get('back') and not leading:
            self.symbol(x + 8, y + 11, 22, 'chevron.left', ctx.tint)
            self.text(x + 30, y + 11, 90, chrome['back'], 17, 'regular', ctx.tint)
            self.hits.append((x, y, 120, 44, ('back',)))
        if leading:
            self.toolbar_row(leading, x + 16, y + 10, w / 2 - 40, ctx)
        if trailing:
            self.toolbar_row(trailing, x + w - 16, y + 10, w / 2 - 40, ctx, right=True)
        if chrome.get('search'):
            sy = y + h - 44
            self.rect(x + 16, sy, w - 32, 36, '#E3E3E8' if not self.dark else '#1C1C1E', None, 10)
            self.symbol(x + 24, sy + 9, 18, 'magnifyingglass', '#8E8E93')
            self.text(x + 48, sy + 8, w - 80, chrome['search'], 17, 'regular', '#8E8E93')

    def toolbar_row(self, items, x, y, maxw, ctx, right=False, spread=False):
        widths = []
        for it in items:
            label, icon = self.button_label(it)
            widths.append(26 if icon and not label else _text_w(label, 17) + (26 if icon else 0))
        if spread and len(items) > 1:
            gap = max(8, (maxw - sum(widths)) / (len(items) - 1))
        else:
            gap = 18
        cx = x - (sum(widths) + gap * (len(items) - 1)) if right else x
        for it, wd in zip(items, widths):
            label, icon = self.button_label(it)
            color = self.color(it.props.get('fg')) or ctx.tint
            if it.role == 'destructive':
                color = self.color('red')
            if it.props.get('disabled'):
                color = '#C7C7CC'
            if icon:
                self.symbol(cx, y + 1, 22, icon, color)
                if label and not (icon and it.kind == 'Label' and False):
                    pass
            if label and not icon:
                self.text(cx, y + 1, wd + 4, label, 17, 'regular' if it.role != 'confirm' else 'semibold', color)
            elif label and icon and it.kind not in ('Button', 'Menu', 'Label', 'NavigationLink', 'ShareLink'):
                self.text(cx + 26, y + 1, wd, label, 17, 'regular', color)
            self.hit(it, cx - 4, y - 6, wd + 8, 36)
            cx += wd + gap

    def button_label(self, n):
        """(text, symbol) used for compact rendering in bars and menus."""
        text, icon = n.text, n.system_image
        for c in n.walk():
            if c is n:
                continue
            if not icon and c.system_image:
                icon = c.system_image
            if not text and c.text and c.kind in ('Text', 'Label'):
                text = c.text
        if n.kind == 'Label' or any(c.kind == 'Label' for c in n.children):
            if icon:
                return '', icon         # toolbars show the icon of a Label
        return text, icon

    def draw_tabbar(self, items, sel, x, y, w, ctx):
        bg = '#F9F9F9' if not self.dark else '#121212'
        self.rect(x, y, w, 49 + HOME_H, bg)
        self.line(x, y, x + w, y, '#C6C6C8')
        n = max(1, len(items))
        cw = w / n
        for i, (title, icon, page, badge) in enumerate(items):
            color = ctx.tint if i == sel else '#999999'
            cx = x + i * cw
            self.symbol(cx + cw / 2 - 12, y + 6, 24, icon or 'square', color)
            self.text(cx, y + 32, cw, title, 10, 'medium', color, 'center')
            if badge and badge not in ('0', '‹›'):
                self.oval(cx + cw / 2 + 6, y + 3, 18, 18, self.color('red'))
                self.text(cx + cw / 2 + 6, y + 5, 18, badge[:2], 11, 'semibold', '#FFFFFF', 'center')
            self.hit(page, cx, y, cw, 49)
            self.hits[-1] = (cx, y, cw, 49, ('tab', i, page))

    # --------------------------------------------------------------- presentations
    def draw_presentation(self, pres, width, total_h, ctx):
        kind, title, nodes = pres
        self.rect(0, 0, width, total_h, '#00000066')
        if kind in ('alert',):
            w = 270
            buttons = [n for n in nodes if n.kind == 'Button']
            fields = [n for n in nodes if n.kind in ('TextField', 'SecureField')]
            msgs = [n for n in nodes if n.kind == 'Text']
            h = 20 + 22 + 14 * len(msgs) + 40 * len(fields) + 12 + 44 * (1 if len(buttons) <= 2 else len(buttons))
            x, y = (width - w) / 2, SCREEN_H / 2 - h / 2
            self.rect(x, y, w, h, '#F2F2F2' if not self.dark else '#2C2C2E', None, 14)
            self.text(x + 16, y + 19, w - 32, title, 17, 'semibold', self.color('primary'), 'center')
            yy = y + 44
            for m in msgs:
                self.text(x + 16, yy, w - 32, m.text, 13, 'regular', self.color('primary'), 'center'); yy += 16
            for f in fields:
                self.rect(x + 16, yy, w - 32, 30, '#FFFFFF', '#C7C7CC', 6)
                self.text(x + 22, yy + 6, w - 44, f.text, 13, 'regular', '#8E8E93')
                self.hit(f, x + 16, yy, w - 32, 30); yy += 40
            yy = y + h - (44 if len(buttons) <= 2 else 44 * len(buttons))
            self.line(x, yy, x + w, yy, '#C7C7CC')
            if len(buttons) <= 2:
                bw = w / max(1, len(buttons))
                for i, b in enumerate(buttons):
                    label, _ = self.button_label(b)
                    color = self.color('red') if b.role == 'destructive' else ctx.tint
                    self.text(x + i * bw, yy + 11, bw, label, 17, 'semibold' if b.role == 'cancel' else 'regular', color, 'center')
                    if i:
                        self.line(x + i * bw, yy, x + i * bw, yy + 44, '#C7C7CC')
                    self.hit(b, x + i * bw, yy, bw, 44)
            else:
                for i, b in enumerate(buttons):
                    label, _ = self.button_label(b)
                    color = self.color('red') if b.role == 'destructive' else ctx.tint
                    self.text(x, yy + 11 + i * 44, w, label, 17, 'regular', color, 'center')
                    self.line(x, yy + i * 44, x + w, yy + i * 44, '#C7C7CC')
                    self.hit(b, x, yy + i * 44, w, 44)
        elif kind in ('confirmationDialog', 'contextMenu', 'menu', 'swipeActions'):
            buttons = [n for n in _flatten(nodes) if n.kind in ('Button', 'Menu', 'NavigationLink', 'ShareLink', 'Divider', 'Toggle', 'Picker')]
            w = width - 16 if kind == 'confirmationDialog' else 250
            h = 44 * len([b for b in buttons if b.kind != 'Divider']) + 8 * len([b for b in buttons if b.kind == 'Divider']) + (40 if title else 0)
            x = 8 if kind == 'confirmationDialog' else width - w - 16
            y = (total_h - h - 100) if kind == 'confirmationDialog' else 160
            self.rect(x, y, w, h, '#F2F2F2' if not self.dark else '#2C2C2E', None, 13)
            yy = y
            if title:
                self.text(x, yy + 12, w, title, 13, 'semibold', '#8A8A8E', 'center'); yy += 40
            for b in buttons:
                if b.kind == 'Divider':
                    self.rect(x, yy, w, 8, '#E0E0E0'); yy += 8; continue
                label, icon = self.button_label(b)
                if not label and b.kind == 'Button':
                    label = self.button_label(b)[0] or b.text
                color = self.color('red') if b.role == 'destructive' else (ctx.tint if kind == 'confirmationDialog' else self.color('primary'))
                if kind == 'confirmationDialog':
                    self.text(x, yy + 11, w, label, 17, 'regular', color, 'center')
                else:
                    self.text(x + 16, yy + 11, w - 56, label, 17, 'regular', color)
                    if icon:
                        self.symbol(x + w - 36, yy + 11, 20, icon, color)
                self.line(x, yy, x + w, yy, '#D1D1D6')
                self.hit(b, x, yy, w, 44)
                yy += 44
        else:   # sheet, fullScreenCover, popover, navigationDestination, inspector
            y = 0 if kind in ('fullScreenCover', 'navigationDestination') else 60
            self.rect(0, y, width, total_h - y, self.color('systemBackground'), None, 12 if y else 0)
            if y:
                self.rect(width / 2 - 18, y + 6, 36, 5, '#C7C7CC', None, 3)
            body = _group(nodes)
            sub = Renderer(self.root, self.dark)
            frame = sub.render(body, width=width, height=total_h - y, sheet=True)
            for it in frame.items:
                it.y += y
                self.items.append(it)
            for (hx, hy, hw, hh, n) in frame.hits:
                self.hits.append((hx, hy + y, hw, hh, n))

    # --------------------------------------------------------------- measuring
    def measure(self, n, pw, ctx):
        key = (id(n), round(pw, 1), ctx.font, ctx.in_list, ctx.stack_axis, ctx.button_style, ctx.list_style, ctx.fg, ctx.tint)
        cache = self.__dict__.setdefault('_mcache', {})
        hit = cache.get(key)
        if hit is not None and hit[0] is n:
            return hit[1]
        size = self._measure(n, pw, ctx)
        cache[key] = (n, size)
        return size

    def _measure(self, n, pw, ctx):
        ctx = self.node_ctx(n, ctx)
        p = n.props
        pad = p.get('padding') or [0, 0, 0, 0]
        inner_w = max(0, pw - pad[1] - pad[3])
        if isinstance(p.get('width'), (int, float)):
            inner_w = max(0, p['width'] - pad[1] - pad[3])
        elif isinstance(p.get('maxWidth'), (int, float)):
            inner_w = min(inner_w, p['maxWidth'])
        s = self.measure_core(n, inner_w, ctx)
        w, h = s.w + pad[1] + pad[3], s.h + pad[0] + pad[2]
        hflex, vflex = s.hflex, s.vflex
        if isinstance(p.get('width'), (int, float)):
            w = p['width']; hflex = False
        if isinstance(p.get('height'), (int, float)):
            h = p['height']; vflex = False
        if p.get('maxWidth') == 'inf':
            w = pw; hflex = True
        if p.get('maxHeight') == 'inf':
            vflex = True
        if isinstance(p.get('minWidth'), (int, float)):
            w = max(w, p['minWidth'])
        if isinstance(p.get('minHeight'), (int, float)):
            h = max(h, p['minHeight'])
        return Size(min(w, pw) if not isinstance(p.get('width'), (int, float)) else w, h, hflex, vflex)

    def node_ctx(self, n, ctx):
        p = n.props
        if 'font' in p or 'font_size' in p or 'weight' in p or 'fg' in p or 'tint' in p or 'buttonStyle' in p or 'listStyle' in p:
            size, weight = ctx.font
            if p.get('font') in FONTS:
                size, weight = FONTS[p['font']]
            if isinstance(p.get('font_size'), (int, float)):
                size = p['font_size']
            if p.get('weight'):
                weight = p['weight']
            ctx = ctx.copy(font=(size, weight),
                           fg=self.color(p.get('fg')) or ctx.fg,
                           tint=self.color(p.get('tint')) or ctx.tint,
                           button_style=p.get('buttonStyle', ctx.button_style),
                           list_style=p.get('listStyle', ctx.list_style))
        return ctx

    def measure_core(self, n, pw, ctx):
        k = n.kind
        size, weight = ctx.font
        if k == 'Text':
            return Size(*self.text_size(n.text, size, pw, n.props.get('lineLimit')))
        if k in ('Image',):
            if n.system_image:
                s = size * 1.25 if n.props.get('imageScale') != 'large' else size * 1.6
                return Size(s, s)
            if n.props.get('resizable') or n.props.get('remote'):
                return Size(pw, min(pw, 200) if not n.props.get('remote') else 60, True, False)
            return Size(min(pw, 80), 80)
        if k in ('Spacer',):
            return Size(0, 0, ctx.stack_axis == 'h', ctx.stack_axis == 'v')
        if k == 'Divider':
            return Size(pw, 1, True, False)
        if k in ('Color', 'Rectangle', 'RoundedRectangle', 'Circle', 'Capsule', 'Ellipse', 'UnevenRoundedRectangle',
                 'LinearGradient', 'RadialGradient', 'AngularGradient'):
            return Size(pw, 60 if ctx.stack_axis == 'v' else 30, True, True)
        if k == 'Label':
            tw, th = self.text_size(n.text, size, pw - size * 1.6)
            return Size(min(pw, tw + (size * 1.6 if n.system_image else 0)), max(th, size * 1.25))
        if k in ('Button', 'NavigationLink', 'Link', 'ShareLink', 'Menu', 'EditButton'):
            return self.measure_button(n, pw, ctx)
        if k == 'Toggle':
            return Size(pw, 31, True)
        if k in ('TextField', 'SecureField'):
            return Size(pw, 34 if ctx.in_list else 36, True)
        if k == 'TextEditor':
            return Size(pw, 120, True, True)
        if k in ('Slider',):
            return Size(pw, 30, True)
        if k in ('Stepper', 'DatePicker', 'ColorPicker', 'Picker', 'LabeledContent'):
            return Size(pw, max(32, self.text_size(n.text, size, pw - 120)[1]), True)
        if k in ('ProgressView', 'Gauge'):
            return Size(pw if n.value is not None else 24, 24 if n.value is None else 6, n.value is not None)
        if k == 'ContentUnavailableView':
            return Size(pw, 200, True, True)
        if k in ('VStack', 'LazyVStack', 'Group', 'ForEach', 'Section', 'ScrollView', 'GroupBox', 'DisclosureGroup',
                 'Tab', 'GeometryReader', 'ScrollViewReader', 'ViewThatFits', 'NavigationStack', 'NavigationView',
                 'WindowGroup', 'TimelineView', 'Layout', 'TabView', 'NavigationSplitView', 'ControlGroup', 'Grid') or (
                k == 'Custom' and n.children):
            if k == 'ScrollView' and n.props.get('axis') == 'horizontal':
                s = self.measure_h(n.children, pw * 4, ctx, _num(n.props.get('spacing'), 8))
                return Size(pw, s.h, True)
            s = self.measure_v(self.flat(n.children), pw, ctx, _num(n.props.get('spacing'), 8))
            if k in ('ScrollView', 'GeometryReader'):
                return Size(pw, s.h, True, True)
            if k == 'GroupBox':
                return Size(pw, s.h + 32 + (24 if n.text else 0), True)
            return s
        if k in ('HStack', 'LazyHStack', 'GridRow', 'ControlGroup'):
            return self.measure_h(self.flat(n.children), pw, ctx, _num(n.props.get('spacing'), 8))
        if k == 'ZStack':
            sizes = [self.measure(c, pw, ctx) for c in self.flat(n.children)]
            return Size(max([s.w for s in sizes] or [0]), max([s.h for s in sizes] or [0]),
                        any(s.hflex for s in sizes), any(s.vflex for s in sizes))
        if k in ('LazyVGrid', 'LazyHGrid'):
            cols = max(1, n.props.get('columns', 2))
            spacing = _num(n.props.get('spacing'), 8)
            cw = (pw - spacing * (cols - 1)) / cols
            rows = self.flat(n.children)
            h = 0
            for i in range(0, len(rows), cols):
                h += max(self.measure(c, cw, ctx).h for c in rows[i:i + cols]) + (spacing if i else 0)
            return Size(pw, h, True)
        if k in LIST_KINDS:
            return self.measure_list(n, pw, ctx)
        # Custom / Unknown placeholder
        label = n.text or n.name
        tw, th = self.text_size(label, 13, pw - 16)
        return Size(min(pw, max(tw + 16, 60)), max(36, th + 12), False)

    def measure_button(self, n, pw, ctx):
        size, _ = ctx.font
        style = n.props.get('buttonStyle', ctx.button_style)
        if n.children:
            s = self.measure_h(self.flat(n.children), pw, ctx, 8) if len(n.children) > 1 else self.measure(n.children[0], pw, ctx)
        else:
            label = n.text
            tw, th = self.text_size(label, size, pw)
            iw = size * 1.25 if n.system_image else 0
            s = Size(min(pw, tw + iw + (6 if iw and label else 0)), max(th, iw))
        if style in ('borderedProminent', 'bordered', 'BorderedProminentButtonStyle', 'BorderedButtonStyle'):
            return Size(min(pw, s.w + 28), s.h + 14, s.hflex, s.vflex)
        return s

    def measure_v(self, children, pw, ctx, spacing):
        c2 = ctx.copy(stack_axis='v')
        sizes = [self.measure(c, pw, c2) for c in children]
        vis = [s for s in sizes]
        h = sum(s.h for s in vis) + spacing * max(0, len(vis) - 1)
        w = max([s.w for s in vis] or [0])
        return Size(w, h, any(s.hflex for s in vis), any(s.vflex for s in vis))

    def measure_h(self, children, pw, ctx, spacing):
        widths = self.h_widths(children, pw, ctx, spacing)
        c2 = ctx.copy(stack_axis='h')
        h = 0
        flex = False
        for c, w in zip(children, widths):
            s = self.measure(c, w, c2)
            h = max(h, s.h)
            flex = flex or s.hflex
        total = sum(widths) + spacing * max(0, len(children) - 1)
        return Size(min(pw, total) if not flex else pw, h, flex)

    def h_widths(self, children, pw, ctx, spacing):
        c2 = ctx.copy(stack_axis='h')
        avail = pw - spacing * max(0, len(children) - 1)
        sizes = [self.measure(c, avail, c2) for c in children]
        fixed = [s.w if not s.hflex else 0 for s in sizes]
        flex_idx = [i for i, s in enumerate(sizes) if s.hflex]
        total_fixed = sum(fixed)
        if total_fixed > avail:
            # shrink text-like children proportionally
            scale = avail / max(1, total_fixed)
            widths = [f * scale for f in fixed]
        else:
            widths = list(fixed)
            rest = avail - total_fixed
            if flex_idx:
                for i in flex_idx:
                    widths[i] = rest / len(flex_idx)
        return widths

    def measure_list(self, n, pw, ctx):
        if n.kind not in LIST_KINDS:
            return self.measure(n, pw, ctx)
        layout = self.list_layout(n, pw, ctx)
        return Size(pw, layout[-1] if layout else 0, True, True)

    def text_size(self, text, size, maxw, line_limit=None):
        if not text:
            return 0, 0
        lines = wrap(text, size, max(10, maxw))
        if line_limit:
            lines = lines[:line_limit]
        w = max(_text_w(l, size) for l in lines)
        return min(w, maxw), len(lines) * size * 1.22

    def flat(self, children):
        out = []
        for c in children:
            if c.kind in ('ForEach',) or (c.kind == 'Group' and not c.props and not c.modifiers):
                out.extend(self.flat(c.children))
            elif c.props.get('hidden') is True and False:
                continue
            else:
                out.append(c)
        return out

    # --------------------------------------------------------------- placing
    def place(self, n, x, y, w, h, ctx, avail_h=None):
        ctx = self.node_ctx(n, ctx)
        p = n.props
        if p.get('hidden'):
            return
        if p.get('offset'):
            x, y = x + p['offset'][0], y + p['offset'][1]     # .offset moves drawing, not layout
        opacity = p.get('opacity')
        pad = p.get('padding') or [0, 0, 0, 0]
        start_items = len(self.items)
        bg = p.get('background_color')
        radius = p.get('bg_radius', p.get('radius', 0))
        if radius == 999:
            radius = min(w, h) / 2
        for name, edge, layer in p.get('layers', []):
            if name == 'background':
                for c in layer:
                    self.place(c, x, y, w, h, ctx)
        if bg == 'unresolved_bg' and (ctx.fg == '#FFFFFF' or any(c.props.get('fg') == 'white' for c in n.walk())):
            bg = 'unresolved'          # unknown backdrop behind white content: use a saturated stand-in
        if bg:
            self.rect(x, y, w, h, self.color(bg, '#E5E5EA', p.get('background_opacity')), None, radius)
        if p.get('border'):
            self.rect(x, y, w, h, None, self.color(p['border'], '#8E8E93'), radius)
        if p.get('shadow') and (bg or radius):
            pass
        ix, iy, iw, ih = x + pad[1], y + pad[0], max(0, w - pad[1] - pad[3]), max(0, h - pad[0] - pad[2])
        # frame alignment: center content inside a larger fixed frame
        core = self.measure_core(n, iw, ctx)
        align = p.get('frame_alignment', 'center')
        if n.kind not in ('Text', 'Label') or not (p.get('maxWidth') == 'inf' or isinstance(p.get('width'), (int, float))):
            pass
        if (p.get('maxWidth') == 'inf' or isinstance(p.get('width'), (int, float))) and not core.hflex and core.w < iw:
            if 'leading' in align:
                cw = core.w
                dx = 0
            elif 'trailing' in align:
                cw = core.w; dx = iw - core.w
            else:
                cw = core.w; dx = (iw - core.w) / 2
            ix, iw = ix + dx, cw
        if (p.get('maxHeight') == 'inf' or isinstance(p.get('height'), (int, float))) and not core.vflex and core.h < ih:
            dy = (ih - core.h) / 2 if 'top' not in align and 'bottom' not in align else (0 if 'top' in align else ih - core.h)
            iy, ih = iy + dy, core.h
        self.place_core(n, ix, iy, iw, ih, ctx, avail_h)
        for name, edge, layer in p.get('layers', []):
            if name == 'overlay':
                for c in layer:
                    s = self.measure(c, w, ctx)
                    self.place(c, x + (w - s.w) / 2, y + (h - s.h) / 2, s.w, s.h, ctx)
        if isinstance(opacity, (int, float)) and opacity < 1:
            for it in self.items[start_items:]:
                it.dash = it.dash or opacity < 0.5
        if n.kind not in ('Group', 'ForEach') and not (n.kind in ('VStack', 'HStack') and not n.text and False):
            self.hit(n, x, y, w, h)

    def place_core(self, n, x, y, w, h, ctx, avail_h=None):
        k = n.kind
        size, weight = ctx.font
        fg = ctx.fg or self.color('primary')
        if k == 'Text':
            lines = wrap(n.text, size, max(10, w))
            if n.props.get('lineLimit'):
                lines = lines[:n.props['lineLimit']]
            align = {'center': 'center', 'trailing': 'right'}.get(n.props.get('textAlign'), 'left')
            if len(lines) == 1 and align == 'left' and ctx.stack_axis == 'v' and False:
                align = 'left'
            color = fg
            italic = n.props.get('italic', False)
            if '‹' in n.text:
                color = fg if fg != self.color('primary') else '#6E6E73'
            for i, line in enumerate(lines):
                self.text(x, y + i * size * 1.22, w, line, size, weight, color, align, italic)
            return
        if k == 'Image':
            self.draw_image(n, x, y, w, h, ctx)
            return
        if k == 'Spacer':
            return
        if k == 'Divider':
            self.line(x, y, x + w, y, '#C6C6C8')
            return
        if k in ('Color', 'LinearGradient', 'RadialGradient', 'AngularGradient'):
            self.rect(x, y, w, h, self.color(n.props.get('color'), '#C7C7CC', n.props.get('opacity')), None,
                      min(n.props.get('radius', 0), min(w, h) / 2))
            return
        if k in ('Rectangle', 'RoundedRectangle', 'Circle', 'Capsule', 'Ellipse', 'UnevenRoundedRectangle', 'Path'):
            fill = self.color(n.props.get('fg'), None, n.props.get('fg_opacity')) or ctx.fg or self.color('primary')
            if n.props.get('stroke_only'):
                self.rect(x, y, w, h, None, fill, n.props.get('radius', 0))
                return
            if k in ('Circle', 'Ellipse'):
                d = min(w, h) if k == 'Circle' else None
                if d:
                    self.oval(x + (w - d) / 2, y + (h - d) / 2, d, d, fill)
                else:
                    self.oval(x, y, w, h, fill)
            else:
                r = n.props.get('radius', 0)
                self.rect(x, y, w, h, fill, None, min(r, h / 2) if k != 'Capsule' else h / 2)
            return
        if k == 'Label':
            if n.system_image:
                self.symbol(x, y + (h - size * 1.2) / 2, size * 1.2, n.system_image, ctx.tint if not ctx.fg else fg)
                tx = x + size * 1.6
            else:
                tx = x
            self.text(tx, y + (h - size * 1.22) / 2, w - (tx - x) + 8, n.text, size, weight, fg)
            return
        if k in ('Button', 'NavigationLink', 'Link', 'ShareLink', 'Menu', 'EditButton'):
            self.draw_button(n, x, y, w, h, ctx)
            return
        if k == 'Toggle':
            self.text(x, y + 5, w - 60, n.text, size, weight, fg)
            on = n.value is True
            sw_x = x + w - 51
            self.rect(sw_x, y, 51, 31, self.color('green') if on else '#E9E9EB', None, 15.5)
            self.oval(sw_x + (22 if on else 2), y + 2, 27, 27, '#FFFFFF', '#D1D1D6')
            return
        if k in ('TextField', 'SecureField'):
            val = n.value
            has_val = isinstance(val, str) and val != ''
            if not ctx.in_list and n.props.get('textFieldStyle') != 'plain':
                self.rect(x, y, w, h, self.color('systemBackground'), '#C7C7CC', 6)
            shown = ('•' * len(val) if k == 'SecureField' else val) if has_val else (n.detail or n.text)
            self.text(x + (8 if not ctx.in_list else 0), y + (h - 21) / 2, w - 16, shown, 17, 'regular',
                      fg if has_val else '#C4C4C7')
            return
        if k == 'TextEditor':
            self.rect(x, y, w, h, None, '#E5E5EA', 6)
            self.text(x + 6, y + 6, w - 12, show(n.value) if n.value is not None and not is_unknown(n.value) else '', 17, 'regular', fg)
            return
        if k == 'Slider':
            lo, hi = n.props.get('range', (0, 1))
            v = n.value if isinstance(n.value, (int, float)) and not isinstance(n.value, bool) else (lo + hi) / 2
            frac = 0 if hi == lo else max(0, min(1, (v - lo) / (hi - lo)))
            self.rect(x, y + 13, w, 4, '#E5E5EA', None, 2)
            self.rect(x, y + 13, w * frac, 4, ctx.tint, None, 2)
            self.oval(x + w * frac - 14, y + 1, 28, 28, '#FFFFFF', '#D1D1D6')
            return
        if k in ('Stepper',):
            label = n.text or ''
            self.text(x, y + 6, w - 110, label, size, weight, fg)
            self.rect(x + w - 94, y, 94, 32, '#EEEEF0', None, 8)
            self.text(x + w - 94, y + 3, 47, '−', 20, 'regular', fg, 'center')
            self.line(x + w - 47, y + 7, x + w - 47, y + 25, '#C7C7CC')
            self.text(x + w - 47, y + 3, 47, '+', 20, 'regular', fg, 'center')
            return
        if k in ('Picker', 'DatePicker', 'ColorPicker', 'LabeledContent'):
            self.text(x, y + 6, w * 0.55, n.text, size, weight, fg)
            value = n.detail
            if k == 'Picker':
                value = self.picker_value(n)
            if k == 'DatePicker':
                value = 'Jun 9, 2026'
            self.text(x + w * 0.45, y + 6, w * 0.55, value or '', size, 'regular',
                      '#8A8A8E' if k != 'Picker' else ctx.tint, 'right')
            if k == 'ColorPicker':
                self.oval(x + w - 28, y + 2, 28, 28, None, ctx.tint)
            return
        if k in ('ProgressView', 'Gauge'):
            if n.value is None:
                cx = x + w / 2
                for i in range(8):
                    a = i * math.pi / 4
                    self.line(cx + 6 * math.cos(a), y + 12 + 6 * math.sin(a), cx + 10 * math.cos(a), y + 12 + 10 * math.sin(a), '#8E8E93', 2)
            else:
                self.rect(x, y, w, 6, '#E5E5EA', None, 3)
                self.rect(x, y, w * max(0, min(1, n.value)), 6, ctx.tint, None, 3)
            return
        if k == 'ContentUnavailableView':
            self.symbol(x + w / 2 - 24, y + 30, 48, n.system_image or 'questionmark', '#8E8E93')
            self.text(x, y + 96, w, n.text, 22, 'bold', fg, 'center')
            self.text(x + 20, y + 128, w - 40, n.detail, 15, 'regular', '#8A8A8E', 'center')
            if n.children:
                self.place_h(self.flat(n.children), x + w / 2 - 40, y + 160, 80, 30, ctx, 8)
            return
        if k in LIST_KINDS:
            self.place_list(n, x, y, w, h, ctx)
            return
        if k in ('HStack', 'LazyHStack', 'GridRow') or (k == 'ScrollView' and n.props.get('axis') == 'horizontal'):
            self.place_h(self.flat(n.children), x, y, w, h, ctx, _num(n.props.get('spacing'), 8), n.props.get('alignment', 'center'),
                         scroll=k == 'ScrollView')
            return
        if k == 'ZStack':
            c2 = ctx
            for c in self.flat(n.children):
                s = self.measure(c, w, c2)
                cw = w if s.hflex else s.w
                ch = h if s.vflex else s.h
                self.place(c, x + (w - cw) / 2, y + (h - ch) / 2, cw, ch, c2)
            return
        if k in ('LazyVGrid', 'LazyHGrid'):
            cols = max(1, n.props.get('columns', 2))
            spacing = _num(n.props.get('spacing'), 8)
            cw = (w - spacing * (cols - 1)) / cols
            rows = self.flat(n.children)
            yy = y
            for i in range(0, len(rows), cols):
                row = rows[i:i + cols]
                rh = max(self.measure(c, cw, ctx).h for c in row)
                for j, c in enumerate(row):
                    s = self.measure(c, cw, ctx)
                    self.place(c, x + j * (cw + spacing) + (cw - (cw if s.hflex else s.w)) / 2, yy, cw if s.hflex else s.w, s.h if not s.vflex else rh, ctx)
                yy += rh + spacing
            return
        if k == 'GroupBox':
            self.rect(x, y, w, h, '#F2F2F7' if not self.dark else '#1C1C1E', None, 10)
            yy = y + 16
            if n.text:
                self.text(x + 16, yy, w - 32, n.text, 17, 'semibold', fg); yy += 24
            self.place_v(self.flat(n.children), x + 16, yy, w - 32, h - (yy - y) - 16, ctx, 8, 'leading')
            return
        if k in ('VStack', 'LazyVStack', 'Group', 'ForEach', 'Section', 'ScrollView', 'DisclosureGroup', 'Tab',
                 'GeometryReader', 'ScrollViewReader', 'ViewThatFits', 'NavigationStack', 'NavigationView',
                 'WindowGroup', 'TimelineView', 'Layout', 'TabView', 'NavigationSplitView', 'Grid') or (k == 'Custom' and n.children):
            align = n.props.get('alignment', 'center' if k in ('VStack', 'LazyVStack', 'Group', 'Layout', 'Custom') else 'center')
            spacing = _num(n.props.get('spacing'), 8)
            if k == 'Custom':
                self.rect(x, y, w, h, None, '#B0B0B8', 6, dash=True)
            self.place_v(self.flat(n.children), x, y, w, h, ctx, spacing, align)
            return
        # Custom / Unknown placeholder
        label = n.text or n.name
        self.rect(x, y, w, h, '#F4F4F8' if k != 'Unknown' else '#FFF6E5', '#B0B0B8' if k != 'Unknown' else '#E0B050', 6, dash=True)
        self.text(x + 8, y + (h - 16) / 2, w - 16, label, 13, 'regular', '#6E6E73', 'center')

    def picker_value(self, n):
        opts = n.props.get('options') or []
        flat = [o for o in self.flat(opts)]
        for o in flat:
            if o.props.get('tag') is not None and n.value is not None and show(o.props['tag']) == show(n.value):
                return o.text or self.button_label(o)[0]
        if n.value is not None and not is_unknown(n.value):
            return show(n.value).lstrip('.')
        return (flat[0].text if flat else '') or ''

    def place_v(self, children, x, y, w, h, ctx, spacing, align='center'):
        c2 = ctx.copy(stack_axis='v')
        sizes = [self.measure(c, w, c2) for c in children]
        used = sum(s.h for s in sizes) + spacing * max(0, len(children) - 1)
        extra = max(0, h - used)
        flex = [i for i, s in enumerate(sizes) if s.vflex]
        yy = y
        for i, (c, s) in enumerate(zip(children, sizes)):
            ch = s.h + (extra / len(flex) if i in flex else 0)
            cw = w if s.hflex else s.w
            if align == 'leading':
                cx = x
            elif align == 'trailing':
                cx = x + w - cw
            else:
                cx = x + (w - cw) / 2
            self.place(c, cx, yy, cw, ch, c2)
            yy += ch + spacing

    def place_h(self, children, x, y, w, h, ctx, spacing, align='center', scroll=False):
        c2 = ctx.copy(stack_axis='h')
        widths = self.h_widths(children, w if not scroll else w * 4, ctx, spacing)
        xx = x
        for c, cw in zip(children, widths):
            s = self.measure(c, cw, c2)
            ch = h if s.vflex else s.h
            if align == 'top':
                cy = y
            elif align == 'bottom':
                cy = y + h - ch
            else:
                cy = y + (h - ch) / 2
            if scroll and xx > x + w:
                break
            self.place(c, xx, cy, cw, ch, c2)
            xx += cw + spacing

    def draw_image(self, n, x, y, w, h, ctx):
        if n.system_image:
            color = self.color(n.props.get('fg'), None, n.props.get('fg_opacity')) or ctx.fg or ctx.tint
            if ctx.in_list and not n.props.get('fg') and not ctx.fg:
                color = ctx.tint
            s = min(w, h)
            self.symbol(x + (w - s) / 2, y + (h - s) / 2, s, n.system_image, color)
            return
        path = self.asset_image(n.props.get('asset')) if n.props.get('asset') else None
        if path:
            self.items.append(Item('image', x, y, w, h, image=path, radius=n.props.get('radius', 0)))
            return
        self.rect(x, y, w, h, '#E5E5EA', None, n.props.get('radius', 0))
        self.symbol(x + w / 2 - 12, y + h / 2 - 12, 24, 'photo', '#8E8E93')

    def draw_button(self, n, x, y, w, h, ctx):
        size, weight = ctx.font
        style = n.props.get('buttonStyle', ctx.button_style)
        color = ctx.tint
        if n.role == 'destructive':
            color = self.color('red')
        if n.props.get('fg'):
            color = self.color(n.props['fg'], color)
        if n.props.get('disabled'):
            color = '#C7C7CC'
        if style in ('borderedProminent', 'BorderedProminentButtonStyle'):
            self.rect(x, y, w, h, color, None, min(h / 2, n.props.get('radius', 10) if n.props.get('buttonBorderShape') != 'capsule' else h / 2))
            fg = '#FFFFFF'
            inner = (x + 14, y + 7, w - 28, h - 14)
        elif style in ('bordered', 'BorderedButtonStyle'):
            self.rect(x, y, w, h, _tint_bg(color), None, 10)
            fg = color
            inner = (x + 14, y + 7, w - 28, h - 14)
        else:
            fg = color if not (n.kind == 'NavigationLink' and ctx.in_list) else (ctx.fg or self.color('primary'))
            inner = (x, y, w, h)
        bx, by, bw, bh = inner
        if n.children:
            c2 = ctx.copy(fg=fg if (style or n.kind != 'NavigationLink') else ctx.fg, tint=fg)
            kids = self.flat(n.children)
            if len(kids) == 1:
                s = self.measure(kids[0], bw, c2)
                cw = bw if s.hflex else s.w
                cx = bx if ctx.in_list else bx + (bw - cw) / 2
                self.place(kids[0], cx, by + (bh - s.h) / 2, cw, s.h, c2)
            else:
                self.place_h(kids, bx, by, bw, bh, c2, 8)
        else:
            cx = bx
            if n.system_image:
                s = size * 1.2
                tw = _text_w(n.text, size)
                total = s + (6 + tw if n.text else 0)
                cx = bx + (bw - total) / 2 if not ctx.in_list else bx
                self.symbol(cx, by + (bh - s) / 2, s, n.system_image, fg)
                cx += s + 6
                self.text(cx, by + (bh - size * 1.22) / 2, bw - (cx - bx), n.text, size, weight, fg)
            else:
                self.text(bx, by + (bh - size * 1.22) / 2, bw, n.text, size, weight if style != 'borderedProminent' else 'semibold',
                          fg, 'left' if ctx.in_list else 'center')

    # --------------------------------------------------------------- lists
    def list_sections(self, n):
        """Group List/Form content into [(header, footer, rows, section_node)]."""
        sections = []
        loose = []
        for c in self.flat(n.children):
            if c.kind == 'Section':
                if loose:
                    sections.append(('', '', loose, None)); loose = []
                sections.append((c.props.get('header', ''), c.props.get('footer', ''), self.flat(c.children), c))
            else:
                loose.append(c)
        if loose:
            sections.append(('', '', loose, None))
        return sections

    def list_layout(self, n, pw, ctx):
        plain = n.props.get('listStyle', ctx.list_style) in ('plain', 'sidebar', 'PlainListStyle')
        c2 = ctx.copy(in_list=True)
        y = 0 if plain else 8
        heights = []
        for header, footer, rows, sec in self.list_sections(n):
            y += 38 if header else (0 if plain else 20)
            for r in rows:
                s = self.measure(r, pw - (32 if not plain else 0) - 32, c2)
                heights.append(max(44, s.h + 22))
                y += heights[-1]
            y += 30 if footer else 8
        return heights + [y + 20]

    def place_list(self, n, x, y, w, h, ctx):
        if n.kind not in LIST_KINDS:
            self.place(n, x, y, w, h, ctx)
            return
        plain = n.props.get('listStyle', ctx.list_style) in ('plain', 'sidebar', 'PlainListStyle')
        c2 = ctx.copy(in_list=True)
        inset = 0 if plain else 16
        yy = y + (0 if plain else 8)
        fg = ctx.fg or self.color('primary')
        for header, footer, rows, sec in self.list_sections(n):
            if header:
                self.text(x + inset + 16, yy + 14, w - 2 * inset - 32, header.upper() if not plain else header, 13, 'regular', '#6D6D72')
                yy += 38
            elif not plain:
                yy += 20
            heights = [max(44, self.measure(r, w - 2 * inset - 32, c2).h + 22) for r in rows]
            block = sum(heights)
            if rows:
                self.rect(x + inset, yy, w - 2 * inset, block, '#FFFFFF' if not self.dark else '#1C1C1E', None, 10 if not plain else 0)
            for i, (r, rh) in enumerate(zip(rows, heights)):
                rx, rw = x + inset + 16, w - 2 * inset - 32
                if r.props.get('row_bg'):
                    self.rect(x + inset, yy, w - 2 * inset, rh, self.color(r.props['row_bg']), None, 0)
                chevron = r.kind == 'NavigationLink' and not r.props.get('buttonStyle')
                s = self.measure(r, rw - (18 if chevron else 0), c2)
                cw = (rw - (18 if chevron else 0)) if (s.hflex or r.kind in ('NavigationLink', 'Button', 'Toggle', 'Picker', 'HStack', 'Label', 'TextField', 'LabeledContent', 'Stepper')) else s.w
                self.place(r, rx, yy + (rh - s.h) / 2, cw, s.h, c2)
                if chevron:
                    self.symbol(rx + rw - 10, yy + rh / 2 - 7, 14, 'chevron.right', '#C4C4C7')
                if r.presentations:
                    self.notes.append(('row-actions', r))
                if i < len(rows) - 1:
                    self.line(rx, yy + rh, x + w - inset, yy + rh, '#E0E0E5' if not self.dark else '#38383A')
                yy += rh
            if footer:
                self.text(x + inset + 16, yy + 8, w - 2 * inset - 32, footer, 13, 'regular', '#6D6D72')
                yy += 30
            else:
                yy += 8
            if sec is not None:
                self.hits.append((x + inset, yy - block - 8, w - 2 * inset, block, sec))


def _num(v, default):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def _group(nodes):
    if len(nodes) == 1:
        return nodes[0]
    g = UINode('VStack', 'Group')
    g.children = list(nodes)
    g.props['spacing'] = 8
    return g


def _flatten(nodes):
    out = []
    for n in nodes:
        if n.kind in ('ForEach', 'Group', 'Section'):
            out.extend(_flatten(n.children))
        else:
            out.append(n)
    return out


def _tint_bg(hex_color):
    try:
        r, g, b = int(hex_color[1:3], 16), int(hex_color[3:5], 16), int(hex_color[5:7], 16)
        return '#%02X%02X%02X' % tuple(int(c * 0.15 + 255 * 0.85) for c in (r, g, b))
    except (TypeError, ValueError):
        return '#E5F0FF'


_NARROW = set('iljtf.,:;\'|!I ')
_WIDE = set('mwMWOQG@%')


def _text_w(text, size):
    if not text:
        return 0
    w = 0
    for ch in text:
        if ch in _NARROW:
            w += 0.30
        elif ch in _WIDE:
            w += 0.82
        elif ch.isupper() or ch.isdigit():
            w += 0.68
        else:
            w += 0.56
    return w * size


def wrap(text, size, maxw):
    lines = []
    for para in str(text).split('\n'):
        words = para.split(' ')
        cur = ''
        for word in words:
            trial = (cur + ' ' + word) if cur else word
            if _text_w(trial, size) <= maxw or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines or ['']


# ------------------------------------------------------------------- symbols
# A small vector set approximating common SF Symbols. Coordinates are in a
# 0..1 box. Unknown names fall back to a rounded square with an initial.
SYMBOLS = {
    'chevron.right': [('l', .35, .15, .7, .5), ('l', .7, .5, .35, .85)],
    'chevron.left': [('l', .65, .15, .3, .5), ('l', .3, .5, .65, .85)],
    'chevron.down': [('l', .15, .35, .5, .7), ('l', .5, .7, .85, .35)],
    'chevron.up': [('l', .15, .65, .5, .3), ('l', .5, .3, .85, .65)],
    'plus': [('l', .5, .12, .5, .88), ('l', .12, .5, .88, .5)],
    'minus': [('l', .12, .5, .88, .5)],
    'xmark': [('l', .2, .2, .8, .8), ('l', .8, .2, .2, .8)],
    'checkmark': [('l', .15, .55, .4, .8), ('l', .4, .8, .88, .2)],
    'magnifyingglass': [('o', .1, .1, .62, .62), ('l', .6, .6, .9, .9)],
    'gear': [('o', .18, .18, .64, .64), ('o', .38, .38, .24, .24)] + [('l', .5 + .32 * math.cos(a), .5 + .32 * math.sin(a), .5 + .45 * math.cos(a), .5 + .45 * math.sin(a)) for a in [i * math.pi / 4 for i in range(8)]],
    'ellipsis': [('d', .2, .5), ('d', .5, .5), ('d', .8, .5)],
    'ellipsis.circle': [('o', .05, .05, .9, .9), ('d', .3, .5), ('d', .5, .5), ('d', .7, .5)],
    'folder': [('p', [(.08, .25), (.4, .25), (.48, .35), (.92, .35), (.92, .82), (.08, .82), (.08, .25)])],
    'doc': [('p', [(.22, .08), (.62, .08), (.8, .26), (.8, .92), (.22, .92), (.22, .08)]), ('l', .62, .08, .62, .26), ('l', .62, .26, .8, .26)],
    'doc.text': [('p', [(.22, .08), (.62, .08), (.8, .26), (.8, .92), (.22, .92), (.22, .08)]), ('l', .34, .45, .68, .45), ('l', .34, .6, .68, .6), ('l', .34, .75, .6, .75)],
    'trash': [('l', .15, .22, .85, .22), ('p', [(.25, .22), (.3, .9), (.7, .9), (.75, .22)]), ('l', .4, .1, .6, .1), ('l', .42, .38, .42, .75), ('l', .58, .38, .58, .75)],
    'square.and.arrow.up': [('p', [(.3, .4), (.18, .4), (.18, .92), (.82, .92), (.82, .4), (.7, .4)]), ('l', .5, .08, .5, .62), ('l', .32, .25, .5, .08), ('l', .5, .08, .68, .25)],
    'star': [('p', [(.5, .06), (.62, .38), (.95, .38), (.68, .58), (.79, .92), (.5, .72), (.21, .92), (.32, .58), (.05, .38), (.38, .38), (.5, .06)])],
    'heart': [('p', [(.5, .88), (.1, .48), (.12, .2), (.32, .12), (.5, .3), (.68, .12), (.88, .2), (.9, .48), (.5, .88)])],
    'person': [('o', .32, .08, .36, .36), ('p', [(.12, .92), (.18, .62), (.5, .52), (.82, .62), (.88, .92)])],
    'house': [('p', [(.08, .5), (.5, .1), (.92, .5)]), ('p', [(.2, .4), (.2, .9), (.8, .9), (.8, .4)])],
    'bell': [('p', [(.15, .75), (.25, .62), (.25, .4), (.5, .15), (.75, .4), (.75, .62), (.85, .75), (.15, .75)]), ('l', .42, .88, .58, .88)],
    'info.circle': [('o', .05, .05, .9, .9), ('l', .5, .45, .5, .75), ('d', .5, .3)],
    'line.3.horizontal': [('l', .12, .25, .88, .25), ('l', .12, .5, .88, .5), ('l', .12, .75, .88, .75)],
    'photo': [('p', [(.08, .2), (.92, .2), (.92, .82), (.08, .82), (.08, .2)]), ('p', [(.15, .75), (.4, .48), (.58, .66), (.7, .55), (.88, .75)]), ('d', .7, .35)],
    'square.grid.2x2': [('p', [(.1, .1), (.44, .1), (.44, .44), (.1, .44), (.1, .1)]), ('p', [(.56, .1), (.9, .1), (.9, .44), (.56, .44), (.56, .1)]), ('p', [(.1, .56), (.44, .56), (.44, .9), (.1, .9), (.1, .56)]), ('p', [(.56, .56), (.9, .56), (.9, .9), (.56, .9), (.56, .56)])],
    'list.bullet': [('d', .15, .25), ('d', .15, .5), ('d', .15, .75), ('l', .32, .25, .9, .25), ('l', .32, .5, .9, .5), ('l', .32, .75, .9, .75)],
    'arrow.up.arrow.down': [('l', .3, .1, .3, .9), ('l', .12, .28, .3, .1), ('l', .3, .1, .48, .28), ('l', .7, .1, .7, .9), ('l', .52, .72, .7, .9), ('l', .7, .9, .88, .72)],
    'pencil': [('p', [(.15, .85), (.2, .65), (.7, .15), (.85, .3), (.35, .8), (.15, .85)])],
    'square.and.pencil': [('p', [(.5, .15), (.12, .15), (.12, .88), (.85, .88), (.85, .5)]), ('l', .4, .6, .88, .12)],
    'lock': [('p', [(.2, .45), (.8, .45), (.8, .9), (.2, .9), (.2, .45)]), ('p', [(.32, .45), (.32, .25), (.5, .1), (.68, .25), (.68, .45)])],
    'arrow.clockwise': [('p', [(.75, .3), (.55, .12), (.3, .15), (.13, .38), (.15, .65), (.35, .85), (.62, .86), (.82, .65)]), ('l', .75, .3, .78, .08), ('l', .75, .3, .55, .3)],
    'checkmark.circle': [('o', .05, .05, .9, .9), ('l', .28, .52, .45, .7), ('l', .45, .7, .74, .32)],
    'circle': [('o', .05, .05, .9, .9)],
    'play.fill': [('p', [(.25, .12), (.85, .5), (.25, .88), (.25, .12)])],
    'questionmark': [('p', [(.3, .3), (.35, .15), (.5, .1), (.65, .15), (.7, .3), (.5, .5), (.5, .65)]), ('d', .5, .85)],
    'archivebox': [('p', [(.08, .15), (.92, .15), (.92, .35), (.08, .35), (.08, .15)]), ('p', [(.15, .35), (.15, .88), (.85, .88), (.85, .35)]), ('l', .38, .5, .62, .5)],
}
SYMBOL_ALIASES = {'gearshape': 'gear', 'person.circle': 'person', 'house.fill': 'house', 'star.fill': 'star',
                  'heart.fill': 'heart', 'bell.fill': 'bell', 'folder.fill': 'folder', 'doc.fill': 'doc',
                  'trash.fill': 'trash', 'person.fill': 'person', 'plus.circle': 'plus', 'plus.circle.fill': 'plus',
                  'xmark.circle': 'xmark', 'xmark.circle.fill': 'xmark', 'lock.fill': 'lock', 'lock.slash': 'lock',
                  'magnifyingglass.circle': 'magnifyingglass', 'gearshape.fill': 'gear',
                  'checkmark.circle.fill': 'checkmark.circle', 'ellipsis.circle.fill': 'ellipsis.circle',
                  'line.horizontal.3': 'line.3.horizontal', 'doc.on.doc': 'doc', 'photo.fill': 'photo',
                  'archivebox.fill': 'archivebox', 'square': 'circle'}


def symbol_shapes(name):
    name = str(name or '')
    if name in SYMBOLS:
        return SYMBOLS[name]
    if name in SYMBOL_ALIASES:
        return SYMBOLS[SYMBOL_ALIASES[name]]
    if name.startswith('‹'):
        return [('o', .15, .15, .7, .7), ('d', .5, .5)]
    base = name.split('.')[0]
    for key in SYMBOLS:
        if key.split('.')[0] == base:
            return SYMBOLS[key]
    return None
