"""Visual design edits written back into SwiftUI source as ordinary modifiers.

Given a preview node (exact source spans from the parser) this works out the
modifier chain written directly after the view, and produces a new file
text in which modifiers are replaced, removed or inserted in a sensible
order (font before colour, padding before background, background before
corner radius, offset last). Every result is re-parsed and rejected if it
would add syntax errors. Nothing here touches files: callers apply the text
through the Studio's reviewed, undoable edit path.
"""
import re
from pathlib import Path

from swift_parser import parse

ORDER = ['font', 'fontWeight', 'bold', 'italic', 'foregroundStyle', 'foregroundColor', 'multilineTextAlignment',
         'lineLimit', 'padding', 'frame', 'background', 'cornerRadius', 'clipShape', 'overlay', 'border', 'shadow',
         'opacity', 'offset']
ALIASES = {'foregroundStyle': ('foregroundColor',), 'fontWeight': ('bold',)}
COLORS = ['primary', 'secondary', 'accentColor', 'black', 'white', 'gray', 'red', 'orange', 'yellow', 'green', 'mint',
          'teal', 'cyan', 'blue', 'indigo', 'purple', 'pink', 'brown', 'clear']
WEIGHTS = ['ultraLight', 'thin', 'light', 'regular', 'medium', 'semibold', 'bold', 'heavy', 'black']
TEXT_KINDS = {'Text', 'Button', 'Label', 'NavigationLink', 'Toggle', 'Link'}


def own_chain(text, node):
    """Modifiers written directly after the node's view expression, in source order."""
    if not node.path:
        return []
    path = Path(node.path)
    cands = sorted((m for m in node.modifiers if m.path and Path(m.path) == path and m.start >= node.end),
                   key=lambda m: m.start)
    out, pos = [], node.end
    for m in cands:
        if m.start < pos:
            continue
        if text[pos:m.start].strip():
            break
        out.append(m)
        pos = m.end
    return out


def chain_args(text, node):
    """{modifier name: argument text} for the node's own chain (last one wins)."""
    out = {}
    for m in own_chain(text, node):
        seg = text[m.start:m.end]
        i = seg.find('(')
        out[m.name] = seg[i + 1:seg.rfind(')')].strip() if i >= 0 and seg.rstrip().endswith(')') else ''
    return out


def _num(s):
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return int(v) if v == int(v) else v


def current(text, node):
    """Current design values of a node (strings, '' when not set)."""
    a = chain_args(text, node)
    v = dict(text='', font_size='', weight='', fg='', bg='', padding='', width='', height='', radius='', opacity='',
             offset_x='', offset_y='')
    lit = literal_label(text, node)
    if lit is not None:
        v['text'] = lit
    f = a.get('font', '')
    m = re.search(r'size:\s*([\d.]+)', f)
    if m:
        v['font_size'] = m.group(1)
    m = re.search(r'weight:\s*\.(\w+)', f)
    if m:
        v['weight'] = m.group(1)
    m = re.fullmatch(r'\.(\w+)', a.get('fontWeight', ''))
    if m:
        v['weight'] = m.group(1)
    if 'bold' in a and not v['weight']:
        v['weight'] = 'bold'
    v['fg'] = _color_arg(a.get('foregroundStyle', a.get('foregroundColor', '')))
    v['bg'] = _color_arg(a.get('background', ''))
    if _num(a.get('padding')) is not None:
        v['padding'] = a['padding']
    elif a.get('padding', None) == '':
        v['padding'] = '16'
    fr = a.get('frame', '')
    for key in ('width', 'height'):
        m = re.search(key + r':\s*([\d.]+)', fr)
        if m:
            v[key] = m.group(1)
    if _num(a.get('cornerRadius')) is not None:
        v['radius'] = a['cornerRadius']
    m = re.search(r'cornerRadius:\s*([\d.]+)', a.get('clipShape', ''))
    if m:
        v['radius'] = m.group(1)
    if _num(a.get('opacity')) is not None:
        v['opacity'] = a['opacity']
    m = re.search(r'x:\s*(-?[\d.]+)', a.get('offset', ''))
    if m:
        v['offset_x'] = m.group(1)
    m = re.search(r'y:\s*(-?[\d.]+)', a.get('offset', ''))
    if m:
        v['offset_y'] = m.group(1)
    return v


def _color_arg(arg):
    arg = arg.strip()
    m = re.fullmatch(r'(?:Color)?\.(\w+)', arg)
    if m:
        return m.group(1)
    m = re.fullmatch(r'Color\(\s*red:\s*([\d.]+)\s*,\s*green:\s*([\d.]+)\s*,\s*blue:\s*([\d.]+)\s*\)', arg)
    if m:
        return '#' + ''.join('%02X' % round(float(x) * 255) for x in m.groups())
    m = re.fullmatch(r'Color\(\s*"([^"]+)"\s*\)', arg)
    if m:
        return 'asset:' + m.group(1)
    return arg


def color_code(value):
    """'red' -> '.red', '#3366CC' -> 'Color(red: 0.2, green: 0.4, blue: 0.8)'."""
    value = value.strip()
    if not value:
        return ''
    if value.startswith('#') and re.fullmatch(r'#[0-9a-fA-F]{6}', value):
        r, g, b = (int(value[i:i + 2], 16) / 255 for i in (1, 3, 5))
        return 'Color(red: %s, green: %s, blue: %s)' % tuple(_fmt(x) for x in (r, g, b))
    if value.startswith('asset:'):
        return 'Color("%s")' % value[6:]
    if re.fullmatch(r'\w+', value):
        return '.' + value
    return value


def _fmt(x):
    s = ('%.3f' % x).rstrip('0').rstrip('.')
    return s or '0'


def literal_label(text, node):
    """The plain string literal label of Text("…") / Button("…"), else None."""
    if node.kind not in TEXT_KINDS:
        return None
    m = re.match(r'(\w+)\s*\(\s*"((?:[^"\\\n]|\\[^(])*)"', text[node.start:node.end])
    if not m:
        return None
    return m.group(2).replace('\\"', '"').replace('\\\\', '\\')


def modifier_changes(old, new):
    """Turn edited design values into {modifier: args or None (remove)}."""
    ch = {}

    def changed(*keys):
        return any((new.get(k, '') or '').strip() != (old.get(k, '') or '').strip() for k in keys)

    if changed('font_size'):
        size = _num(new['font_size'])
        ch['font'] = '.system(size: %s)' % _fmt(size) if size is not None else None
    if changed('weight'):
        w = new['weight'].strip().lstrip('.')
        ch['fontWeight'] = '.' + w if w else None
    if changed('fg'):
        ch['foregroundStyle'] = color_code(new['fg']) or None
    if changed('bg'):
        ch['background'] = color_code(new['bg']) or None
    if changed('padding'):
        p = _num(new['padding'])
        ch['padding'] = _fmt(p) if p is not None else None
    if changed('width', 'height'):
        parts = []
        for key in ('width', 'height'):
            n = _num(new.get(key))
            if n is not None:
                parts.append('%s: %s' % (key, _fmt(n)))
        ch['frame'] = ', '.join(parts) if parts else None
    if changed('radius'):
        r = _num(new['radius'])
        ch['cornerRadius'] = _fmt(r) if r is not None else None
    if changed('opacity'):
        o = _num(new['opacity'])
        ch['opacity'] = _fmt(o) if o is not None and o != 1 else None
    if changed('offset_x', 'offset_y'):
        x, y = _num(new.get('offset_x')) or 0, _num(new.get('offset_y')) or 0
        ch['offset'] = 'x: %s, y: %s' % (_fmt(x), _fmt(y)) if (x or y) else None
    return ch


def apply(text, node, changes, label=None):
    """Return the new file text with `changes` ({name: args or None}) and an optional new label."""
    chain = own_chain(text, node)
    edits = []                               # (start, end, replacement)
    handled = set()
    for name, args in changes.items():
        names = (name,) + ALIASES.get(name, ())
        if name == 'cornerRadius':
            names += ('clipShape',) if any(m.name == 'clipShape' and 'cornerRadius' in text[m.start:m.end] for m in chain) else ()
        existing = [m for m in chain if m.name in names]
        if not existing:
            continue
        handled.add(name)
        for i, m in enumerate(existing):
            if args is not None and i < len(existing) - 1:
                continue                     # e.g. .padding(.vertical) before .padding(.leading): keep, edit the last
            if args is None:
                s = m.start
                while s > 0 and text[s - 1] in ' \t':
                    s -= 1
                if s > 0 and text[s - 1] == '\n':
                    s -= 1
                else:
                    s = m.start
                edits.append((s, m.end, ''))
            else:
                edits.append((m.start, m.end, '.%s(%s)' % (name, args)))
    # insertions, grouped by anchor (never next to a modifier that is being removed)
    removed = {id(m) for name, args in changes.items() if args is None
               for m in chain if m.name in (name,) + ALIASES.get(name, ())}
    kept = [m for m in chain if id(m) not in removed]
    inserts = [n for n, a in changes.items() if n not in handled and a is not None]
    newline, indent = _style(text, node, chain, len(inserts))
    groups = {}
    for name, args in changes.items():
        if name in handled or args is None:
            continue
        rank = ORDER.index(name) if name in ORDER else len(ORDER)
        after = [m for m in kept if (ORDER.index(m.name) if m.name in ORDER else -1) > rank]
        anchor = after[0].start if after else (kept[-1].end if kept else node.end)
        groups.setdefault((anchor, bool(after)), []).append((rank, '.%s(%s)' % (name, args)))
    for (anchor, before_existing), items in groups.items():
        items.sort()
        sep = ('\n' + indent) if newline else ''
        calls = [c for _, c in items]
        if before_existing:
            edits.append((anchor, anchor, sep.join(calls) + sep if newline else ''.join(calls)))
        else:
            edits.append((anchor, anchor, ''.join(sep + c for c in calls)))
    if label is not None:
        cur = literal_label(text, node)
        if cur is not None and label != cur:
            m = re.match(r'(\w+)\s*\(\s*"', text[node.start:node.end])
            s = node.start + m.end()
            e = text.index('"', s)
            while text[e - 1] == '\\':
                e = text.index('"', e + 1)
            edits.append((s, e, label.replace('\\', '\\\\').replace('"', '\\"')))
    if not edits:
        return text
    out = text
    for s, e, rep in sorted(edits, key=lambda t: (t[0], t[1]), reverse=True):
        out = out[:s] + rep + out[e:]
    if len(parse(out).errors) > len(parse(text).errors):
        raise ValueError('This change would leave the Swift source unparseable; edit it in the code instead.')
    return out


def _style(text, node, chain, inserts=1):
    """(newline?, indent) matching how the existing chain is written."""
    if chain:
        gap = text[node.end:chain[0].start]
        if '\n' in gap:
            return True, gap.split('\n')[-1]
        return False, ''
    line_start = text.rfind('\n', 0, node.start) + 1
    base_indent = re.match(r'[ \t]*', text[line_start:]).group(0)
    if inserts <= 1 and '\n' not in text[node.start:node.end] and len(text[line_start:node.end]) < 60:
        return False, ''
    return True, base_indent + '    '


def drag_changes(text, node, dx, dy, resize=False, size=None):
    """Changes for dragging a view by (dx, dy) points: move (.offset) or, with resize, .frame."""
    cur = current(text, node)
    new = dict(cur)
    if resize:
        w0, h0 = size if size else (0, 0)
        w = (_num(cur['width']) or w0) + dx
        h = (_num(cur['height']) or h0) + dy
        new['width'], new['height'] = _fmt(max(1, round(w))), _fmt(max(1, round(h)))
    else:
        new['offset_x'] = _fmt(round((_num(cur['offset_x']) or 0) + dx))
        new['offset_y'] = _fmt(round((_num(cur['offset_y']) or 0) + dy))
    return modifier_changes(cur, new)
