"""Tk-free controller for the iOS preview: building, hit-testing, Run-mode
interaction and exact source edits. The Tk window only forwards clicks and
draws the frames this produces, so all behaviour here is unit-testable.
"""
from dataclasses import dataclass
from pathlib import Path
import re

from view_tree import (Project, Resolver, UINode, Unknown, Ref, EnumCase, run_action, is_unknown, show,
                       evaluate)
from ios_render import Renderer
from swift_parser import parse
import swift_runtime as rt

MAX_TRACES = 30
MAX_CONSOLE = 500


@dataclass
class ClickResult:
    kind: str                    # select, changed, input, push, back, tab, info, none
    node: object = None
    message: str = ''
    prompt: str = ''             # for kind == 'input'
    initial: str = ''


class PreviewController:
    def __init__(self):
        self.reset()

    def reset(self):
        self.root = None
        self.path = None
        self.text = ''
        self.screen = None            # View type name or None (first in file)
        self.run = False
        self.state = {}
        self.branches = {}
        self.stack = []               # run-mode pushes: (title, [UINode])
        self.presentation = None      # (kind, title, [UINode], ref)
        self.tab_sel = {}             # (path, start) -> index
        self.selected = None
        self.project = None
        self.tree = None
        self.frame = None
        self.resolver = None
        self.notes = []
        self.traces = []              # newest last: swift_runtime.Trace for every tap / appearance
        self.console = []             # (kind, text, path, line)
        self.inspect_only = False     # Run mode: show what a tap would run without running it
        self._appeared = set()
        self._tap_trace = None

    # ------------------------------------------------------------ building
    def set_source(self, root, path, text):
        self.root = Path(root) if root else None
        self.path = Path(path) if path else None
        self.text = text

    def screens(self):
        if not self.project:
            return []
        return self.project.view_types(self.path)

    def build(self):
        if not self.root or not self.path or self.path.suffix != '.swift':
            self.tree = None
            return None
        self.project = Project(self.root, overrides={self.path: self.text})
        self.resolver = Resolver(self.project, self.state, branches=self.branches)
        tree = None
        if self.stack:
            if self._built_text is not None and self._built_text != (self.path, self.text):
                self._replay_stack()          # code changed: rebuild pushed screens from the new source
            self._built_text = (self.path, self.text)
            title, thunk = self.stack[-1]
            tree = _group(thunk())
            tree.chrome.setdefault('title', title)
            return self._finish(tree)
        self._built_text = (self.path, self.text)
        return self._finish(self._root_tree())

    def _root_tree(self):
        tree = None
        name = self.screen
        if name and name in self.project.types:
            tree = self.resolver.screen(name)
        else:
            in_file = self.project.view_types(self.path)
            if in_file:
                self.screen = name = in_file[0][2]
                tree = self.resolver.screen(name)
            else:
                previews = self.project.preview_for(self.path)
                if previews:
                    tree = self.resolver.preview(previews[0][1], self.path)
                elif self.project.entry_view():
                    app = self.project.types[self.project.entry_view()]
                    tree = self.resolver.body_of(app, self.resolver.instantiate(app, [], [], _env(self), (), ('app',)))
        return tree

    # ---- pushed screens survive code edits
    _built_text = None

    def _stack_key(self, kind, path, start, end):
        sf = self.project.files.get(Path(path)) if self.project and path else None
        return (kind, Path(path) if path else None, ' '.join(sf.text[start:end].split()) if sf else '')

    def _locate(self, tree, key):
        kind, path, text = key
        for n in tree.walk():
            if kind == 'link' and n.kind == 'NavigationLink' and n.destination is not None:
                expr, env = n.destination
                if env.path == path and ' '.join(env.text(expr).split()) == text:
                    resolver = self.resolver
                    return lambda expr=expr, env=env: resolver.view(expr, env)
            if kind == 'dest':
                for pres in n.presentations:
                    m = pres[3]
                    if pres[0] == 'navigationDestination' and m is not None and Path(m.path) == path and callable(pres[2]):
                        if self._stack_key('dest', m.path, m.start, m.end)[2] == text:
                            return pres[2]
        return None

    def _replay_stack(self):
        keys = getattr(self, 'stack_keys', [])[:len(self.stack)]
        if len(keys) != len(self.stack):
            return
        tree = self._root_tree()
        for i, key in enumerate(keys):
            if tree is None or key is None:
                return
            thunk = self._locate(tree, key)
            if thunk is None:
                return
            self.stack[i] = (self.stack[i][0], thunk)
            tree = _group(thunk())

    def _finish(self, tree):
        self.tree = tree
        sel = self.selected
        if sel is not None and not isinstance(sel, tuple) and tree is not None and not any(n is sel for n in tree.walk()):
            # rebuilt after an edit or file switch: keep the same view selected
            self.selected = next((n for n in tree.walk() if n.path and sel.path and Path(n.path) == Path(sel.path)
                                  and n.start == sel.start and n.kind == sel.kind), None)
        if self.run and tree is not None and not self.inspect_only:
            key = (len(self.stack), self.stack[-1][0] if self.stack else self.screen)
            if key not in self._appeared:
                self._appeared.add(key)
                if self._run_lifecycle(tree):
                    self.resolver = Resolver(self.project, self.state, branches=self.branches)
                    tree = self.tree = (_group(self.stack[-1][1]()) if self.stack else self._rebuild_root())
        if tree is not None:
            for n in tree.walk():
                if n.kind == 'TabView':
                    key = (n.path, n.start)
                    if key in self.tab_sel:
                        n.props['selected_index'] = self.tab_sel[key]
        if self.run and tree is not None and self.presentation is None:
            for n in tree.walk():
                for pres in n.presentations:
                    if pres[4] and pres[0] in ('sheet', 'fullScreenCover', 'alert', 'confirmationDialog', 'popover'):
                        self.presentation = (pres[0], pres[1], pres[2]() if callable(pres[2]) else [], pres[5])
                        break
                if self.presentation:
                    break
        elif self.run and self.presentation is not None and self.presentation[3] is not None:
            # refresh contents of an open presentation; close it if its binding went false
            ref = self.presentation[3]
            val = self.state.get(ref.key)
            if not val or is_unknown(val):
                self.presentation = None
            else:
                for n in tree.walk():
                    for pres in n.presentations:
                        if pres[5] == ref:
                            self.presentation = (pres[0], pres[1], pres[2]() if callable(pres[2]) else [], ref)
        return tree

    def _rebuild_root(self):
        name = self.screen
        if name and name in self.project.types:
            return self.resolver.screen(name)
        return self.tree

    def _run_lifecycle(self, tree):
        nodes = [n for n in tree.walk() if n.props.get('lifecycle')]
        if not nodes:
            return False
        trace = self._tap_trace
        own = trace is None
        if own:
            trace = rt.Trace(title='Screen appeared: ' + (self.stack[-1][0] if self.stack else (self.screen or '')))
        before = len(trace.entries)
        rt.run_lifecycle(nodes, self.state, self.project, trace)
        if own and trace.entries:
            self._record(trace)
        return any(e.kind == 'state' for e in trace.entries[before:])

    def _record(self, trace):
        self.traces.append(trace)
        del self.traces[:-MAX_TRACES]
        for e in trace.entries:
            if e.kind in ('print', 'skip', 'device', 'note'):
                line = self.line_of(e.path, e.start) if e.path else 0
                self.console.append((e.kind, ('(inspect) ' if trace.dry_run else '') + e.text if e.kind == 'print' else (e.title + (': ' + ' '.join(e.text.split())[:160] if e.text else '')),
                                     e.path, line))
        del self.console[:-MAX_CONSOLE]

    def run_node(self, node, dry_run=False):
        """Run (or dry-run) a node's action. Returns the Trace."""
        label = f'{node.kind}' + (f' “{node.text}”' if node.text else '')
        trace = rt.run_action(node.action, self.state, self.project,
                              title=('Would run: ' if dry_run else 'Tap: ') + label, dry_run=dry_run)
        trace.node = node
        return trace

    def state_rows(self):
        return rt.visible_state(self.state)

    def set_state_value(self, key, text):
        """Edit a live state value from the State panel (bool / number / string)."""
        cur = self.state.get(key)
        t = text.strip()
        if isinstance(cur, bool):
            v = t.lower() in ('true', '1', 'yes', 'on')
        elif isinstance(cur, int):
            v = int(float(t))
        elif isinstance(cur, float):
            v = float(t)
        elif isinstance(cur, str) or cur is None:
            v = t[1:-1] if len(t) >= 2 and t[0] == t[-1] == '"' else t
        else:
            raise ValueError('Only true/false, numbers and text can be edited here.')
        self.state[key] = v

    def render(self, dark=False):
        if self.tree is None:
            self.frame = None
            return None
        r = Renderer(self.root, dark)
        pres = None
        if self.presentation is not None:
            pres = self.presentation[:3]
        back = None
        if self.stack:
            back = 'Back' if len(self.stack) == 1 else (self.stack[-2][0] or 'Back')
            if len(self.stack) == 1 and self._root_title:
                back = self._root_title
        self.frame = r.render(self.tree, presentation=pres, selected=self.selected, back=back)
        return self.frame

    # ------------------------------------------------------------ queries
    def hit(self, x, y):
        if not self.frame:
            return None
        found, best = None, None
        layer_start = getattr(self.frame, 'overlay_from', None)
        for i, (hx, hy, hw, hh, node) in enumerate(self.frame.hits):
            if hx <= x <= hx + hw and hy <= y <= hy + hh:
                area = hw * hh
                # presentations sit above the screen: their hits always win
                rank = (0 if layer_start is not None and i >= layer_start else 1, area)
                if best is None or rank <= best:
                    found, best = node, rank
        return found

    def presentations(self):
        """All alerts / sheets / menus attached to nodes on the current screen."""
        out = []
        if not self.tree:
            return out
        for n in self.tree.walk():
            if n.props.get('repeat'):
                continue                     # sample list rows repeat the first row's menus
            for i, pres in enumerate(n.presentations):
                title = pres[1] or ''
                target = '' if title else self._presented_view(pres)
                label = f'{pres[0]}' + (f' “{title}”' if title else '') + (f' → {target}' if target else '') + \
                    f'   ·  {n.component or n.name}'
                out.append((label, n, i))
        return out

    def _presented_view(self, pres):
        """Name of the first view type a sheet/menu closure builds, for listing."""
        mod = pres[3]
        if mod is None or not self.project:
            return ''
        sf = self.project.files.get(Path(mod.path))
        closures = [c for _, c in mod.trailing] + [a.expr for a in mod.args if a.expr is not None and a.expr.kind == 'closure']
        if not sf or not closures:
            return ''
        m = re.search(r'\b([A-Z]\w*)\s*[({]', sf.text[closures[0].start:closures[0].end])
        return m.group(1) if m else ''

    def show_presentation(self, node, index):
        pres = node.presentations[index]
        nodes = pres[2]() if callable(pres[2]) else []
        self.presentation = (pres[0], pres[1], nodes, pres[5])

    def describe(self, node):
        if node is None:
            return ''
        lines = [f'{node.kind}' + (f' “{node.text}”' if node.text else '') + (f'  [{node.system_image}]' if node.system_image else '')]
        if node.component:
            lines.append(f'Custom view: {node.component}')
        if node.path:
            lines.append(f'Source: {Path(node.path).name}:{self.line_of(node.path, node.start)}')
        if node.via:
            chain = ' → '.join(v[0] for v in node.via)
            lines.append(f'Inside: {chain} (edits here change every instance)')
        if node.conditional:
            lines.append(f'Shown because: {node.conditional} (not evaluated: right-click to switch branch)')
        if node.sample:
            lines.append('Sample row: list data is not known until the app runs')
        mods = [m.name for m in node.modifiers]
        if mods:
            lines.append('Modifiers: ' + ', '.join('.' + m for m in mods))
        if node.presentations:
            lines.append('Presents: ' + ', '.join(p[0] for p in node.presentations))
        if node.action is not None:
            closure, env = node.action
            lines.append('Action: ' + ' '.join(env.text(closure).split())[:120])
        return '\n'.join(lines)

    def line_of(self, path, offset):
        sf = self.project.files.get(Path(path)) if self.project else None
        return sf.text.count('\n', 0, offset) + 1 if sf else 0

    # ------------------------------------------------------------ interaction
    def click(self, x, y):
        target = self.hit(x, y)
        if target is None:
            return ClickResult('none')
        if isinstance(target, tuple) and target and target[0] == 'back':
            self.back()
            return ClickResult('back')
        if isinstance(target, tuple) and target and target[0] == 'tab':
            _, index, page = target
            for n in self.tree.walk():
                if n.kind == 'TabView':
                    self.tab_sel[(n.path, n.start)] = index
                    if n.binding is not None and page.props.get('tag') is not None:
                        self.state[n.binding.key] = page.props['tag']
                    break
            if not self.run:
                self.selected = page
                return ClickResult('select', page)
            return ClickResult('changed', page)
        node = target
        if not self.run:
            self.selected = node
            return ClickResult('select', node)
        return self.activate(node, x)

    def activate(self, node, x=None):
        k = node.kind
        in_presentation = self.presentation is not None and any(node is n for n in _walk_all(self.presentation[2]))
        if k == 'Toggle' and node.binding is not None:
            cur = self.state.get(node.binding.key, node.value)
            self.state[node.binding.key] = not (cur is True)
            return ClickResult('changed', node)
        if k in ('TextField', 'SecureField', 'TextEditor') and node.binding is not None:
            cur = self.state.get(node.binding.key, node.value)
            return ClickResult('input', node, prompt=node.text or node.detail or 'Value',
                               initial='' if cur is None or is_unknown(cur) else show(cur))
        if k == 'Stepper' and node.binding is not None:
            cur = self.state.get(node.binding.key, node.value)
            if isinstance(cur, (int, float)) and not isinstance(cur, bool):
                frame_x = self._node_x(node)
                plus = x is None or frame_x is None or x > frame_x[0] + frame_x[1] - 47
                self.state[node.binding.key] = cur + (1 if plus else -1)
                return ClickResult('changed', node)
        if k == 'Slider' and node.binding is not None:
            fx = self._node_x(node)
            lo, hi = node.props.get('range', (0, 1))
            if fx and x is not None:
                frac = max(0, min(1, (x - fx[0]) / max(1, fx[1])))
                v = lo + (hi - lo) * frac
                self.state[node.binding.key] = round(v) if isinstance(lo, int) and isinstance(hi, int) else v
                return ClickResult('changed', node)
        if k == 'Picker' and node.binding is not None:
            opts = [o for o in _walk_all(node.props.get('options') or []) if o.props.get('tag') is not None]
            if opts:
                cur = self.state.get(node.binding.key, node.value)
                tags = [o.props['tag'] for o in opts]
                idx = next((i for i, t in enumerate(tags) if show(t) == show(cur)), -1)
                self.state[node.binding.key] = tags[(idx + 1) % len(tags)]
                return ClickResult('changed', node)
        if k == 'NavigationLink':
            return self.push(node)
        if k in ('Button', 'Menu', 'Link', 'ShareLink', 'EditButton') or node.action is not None:
            menu = next((p for p in node.presentations if p[0] == 'menu'), None)
            if menu is not None and node.action is None:
                self.presentation = (menu[0], menu[1], menu[2](), None)
                return ClickResult('changed', node)
            if node.action is None:
                if in_presentation:
                    self.dismiss()
                    return ClickResult('changed', node)
                return ClickResult('info', node, message=f'{k} has no action the preview can follow.')
            if self.inspect_only:
                trace = self.run_node(node, dry_run=True)
                self._record(trace)
                self.selected = node
                return ClickResult('info', node, message='Inspect only: nothing was run (see What ran).')
            self._tap_trace = trace = self.run_node(node)
            try:
                events = list(trace.events)
                changed = bool(trace.state_changes) or bool(events)
                unsupported = [e.text or e.title for e in trace.skipped]
                result = self._after_action(node, events, changed, in_presentation, unsupported)
                if result.kind in ('changed', 'push') or changed:
                    self.build()            # lifecycle of anything the tap opened joins this trace
            finally:
                self._tap_trace = None
            self._record(trace)
            return result
        if in_presentation:
            return ClickResult('none')
        if self.presentation is not None:
            self.dismiss()           # tap outside closes menus/sheets in the preview
            return ClickResult('changed')
        return ClickResult('info', node, message='Nothing to simulate for ' + k)

    def _after_action(self, node, events, changed, in_presentation, unsupported):
        if True:
            if 'dismiss' in events:
                if self.presentation is not None:
                    self.dismiss()
                elif self.stack:
                    self.stack.pop()
                changed = True
            if in_presentation and self.presentation is not None and self.presentation[0] in ('alert', 'confirmationDialog', 'contextMenu', 'menu', 'swipeActions'):
                self.dismiss()
                changed = True
            msg = ''
            if unsupported:
                msg = 'Not simulated: ' + '; '.join(' '.join(u.split())[:60] for u in unsupported[:3])
            return ClickResult('changed' if changed else 'info', node, message=msg)

    def set_input(self, node, value):
        if node.binding is not None:
            self.state[node.binding.key] = value

    def dismiss(self):
        if self.presentation is not None:
            ref = self.presentation[3]
            if ref is not None:
                cur = self.state.get(ref.key)
                self.state[ref.key] = False if isinstance(cur, bool) else None
            self.presentation = None

    def push(self, node):
        if node.destination is not None:
            expr, env = node.destination
            resolver = self.resolver
            thunk = lambda: resolver.view(expr, env)
            nodes = thunk()
            title = node.text or (nodes[0].component if nodes and nodes[0].component else '')
            if not self.stack:
                self._root_title = self._current_title()
                self.stack_keys = []
            self.stack.append((title, thunk))
            self.stack_keys = getattr(self, 'stack_keys', [])[:len(self.stack) - 1] + [
                self._stack_key('link', env.path, expr.start, expr.end)]
            self.presentation = None
            return ClickResult('push', node)
        # NavigationLink(value:) -> nearest .navigationDestination(for:)
        for n in self.tree.walk():
            for pres in n.presentations:
                if pres[0] == 'navigationDestination' and pres[3] is not None and any(a.label == 'for' for a in pres[3].args):
                    thunk = pres[2] if callable(pres[2]) else (lambda: [])
                    keys = getattr(self, 'stack_keys', [])[:len(self.stack)]
                    self.stack.append((node.text or '', thunk))
                    self.stack_keys = keys + [self._stack_key('dest', pres[3].path, pres[3].start, pres[3].end)]
                    self.presentation = None
                    return ClickResult('push', node)
        return ClickResult('info', node, message='Destination is decided at runtime (value-based navigation without a matching navigationDestination).')

    _root_title = ''

    def _current_title(self):
        if not self.tree:
            return ''
        for n in self.tree.walk():
            if n.chrome.get('title'):
                t = n.chrome['title']
                return t if len(t) <= 12 and '‹' not in t else 'Back'
        return ''

    def back(self):
        if self.presentation is not None:
            self.dismiss()
            return True
        if self.stack:
            self.stack.pop()
            return True
        return False

    def set_mode(self, run):
        self.run = run
        self.stack = []
        self.presentation = None
        self.selected = None
        self._appeared = set()
        if not run:
            self.state.clear()

    def flip_branch(self, node):
        """Switch an unevaluated `if` to its other branch (design + run)."""
        if not self.resolver:
            return False
        key = node.props.get('branch')
        for path, start, cond, chosen in self.resolver.branch_points:
            if (key is not None and (path, start) == key) or (key is None and node.conditional and cond in node.conditional):
                self.branches[(path, start)] = 'else' if chosen == 'then' else 'then'
                return True
        return False

    def branch_label(self, node):
        key = node.props.get('branch')
        if not self.resolver or key is None:
            return ''
        for path, start, cond, chosen in self.resolver.branch_points:
            if (path, start) == key:
                return f'Showing {"if" if chosen == "then" else "else"} branch of “if {cond}”'
        return ''

    def _node_x(self, node):
        if not self.frame:
            return None
        for hx, hy, hw, hh, n in self.frame.hits:
            if n is node:
                return hx, hw
        return None

    # ------------------------------------------------------------ edits
    def removal(self, node, texts):
        """Return (path, old_text, new_text, warning) removing `node`'s statement.

        `texts` maps paths to the current (possibly unsaved) text.
        Refuses edits the parser says would break the file.
        """
        path = Path(node.stmt_path or node.path)
        if path is None or node.stmt_end <= node.stmt_start:
            raise ValueError('This element has no removable source statement (it may be generated).')
        old = texts.get(path)
        if old is None:
            old = path.read_text(encoding='utf-8')
        start, end = _expand_to_lines(old, node.stmt_start, node.stmt_end)
        new = old[:start] + old[end:]
        before = len(parse(old).errors)
        after = len(parse(new).errors)
        if after > before:
            raise ValueError('Removing this element would leave the Swift source unparseable; edit it manually.')
        warning = ''
        if node.via:
            warning = f'This element is defined inside {node.via[-1][0]}; removing it changes every place that view is used.'
        if _sole_child_of_result_builder(new, start):
            warning = (warning + ' ' if warning else '') + 'The enclosing block becomes empty.'
        return path, old, new, warning

    def remove_modifier(self, node, modifier, texts):
        path = Path(modifier.path)
        old = texts.get(path)
        if old is None:
            old = path.read_text(encoding='utf-8')
        start, end = modifier.start, modifier.end
        # include leading whitespace/newline before the dot
        s = start
        while s > 0 and old[s - 1] in ' \t':
            s -= 1
        if s > 0 and old[s - 1] == '\n' and old[start:start + 1] == '.':
            s -= 1
        else:
            s = start
        new = old[:s] + old[end:]
        if len(parse(new).errors) > len(parse(old).errors):
            raise ValueError('Removing this modifier would break the source.')
        return path, old, new


def _expand_to_lines(text, start, end):
    ls = text.rfind('\n', 0, start) + 1
    le = text.find('\n', end)
    le = len(text) if le < 0 else le
    if text[ls:start].strip() == '' and text[end:le].strip() == '':
        return ls, min(len(text), le + 1)
    return start, end


def _sole_child_of_result_builder(text, pos):
    a = text.rfind('{', 0, pos)
    b = text.find('}', pos)
    return a >= 0 and b >= 0 and text[a + 1:b].strip() == ''


def _walk_all(nodes):
    for n in nodes:
        yield from n.walk()


def _group(nodes):
    if len(nodes) == 1:
        return nodes[0]
    g = UINode('VStack', 'Group')
    g.children = list(nodes)
    return g


def _env(ctrl):
    from view_tree import Env
    return Env(ctrl.project, state=ctrl.state)
