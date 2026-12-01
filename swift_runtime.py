"""Swift runtime for the iOS preview: runs button actions, view-model methods,
closures passed between views and lifecycle code (.onAppear / .task) against
the preview's state, and records a trace of everything that ran.

The interpreter works on the parser's AST and the preview's flat state dict:

* view `@State` / `@AppStorage` slots live at ``instance + (name,)`` (as before);
* reference types (`class` view models, `@Observable`) are ``ObjectRef`` values
  whose stored properties live at ``obj.key + (name,)``;
* value types (`struct`) are immutable ``StructValue`` values, replaced on write;
* enums are ``EnumCase`` values (with associated values when constructed).

Anything the preview cannot run (network, files, unknown APIs) is skipped and
reported in the trace instead of guessed.
"""
from dataclasses import dataclass, field
import copy
import itertools
import re

from swift_parser import parse

NO = object()                     # "not handled here" sentinel for eval_extra
MAX_STEPS = 40000
MAX_LOOP = 5000

DEVICE_ROOTS = {
    'URLSession': 'network', 'URLRequest': 'network', 'FileManager': 'files', 'NotificationCenter': 'notifications',
    'UIApplication': 'system', 'UIPasteboard': 'clipboard', 'CLLocationManager': 'location', 'AVAudioPlayer': 'audio',
    'AVPlayer': 'media', 'UNUserNotificationCenter': 'notifications', 'HKHealthStore': 'health',
    'PHPhotoLibrary': 'photos', 'UIImpactFeedbackGenerator': 'haptics', 'UINotificationFeedbackGenerator': 'haptics',
    'UISelectionFeedbackGenerator': 'haptics', 'Bundle': 'app bundle', 'ProcessInfo': 'system', 'JSONDecoder': 'decoding',
    'JSONEncoder': 'encoding', 'Data': 'data', 'modelContext': 'database', 'context': 'database',
    'viewContext': 'database', 'SKStoreReviewController': 'system', 'Keychain': 'keychain', 'WKWebView': 'web',
    'LAContext': 'biometrics', 'EKEventStore': 'calendar', 'CNContactStore': 'contacts', 'AVCaptureSession': 'camera',
    'openURL': 'system', 'UIDevice': 'system', 'Timer': 'timer', 'CloudKit': 'iCloud', 'CKContainer': 'iCloud',
}


# ------------------------------------------------------------------ values
@dataclass(frozen=True)
class ObjectRef:
    """A reference-type instance; its stored properties live in the state dict."""
    key: tuple
    type_name: str

    def __str__(self):
        return f'{self.type_name}()'


@dataclass(frozen=True)
class StructValue:
    type_name: str
    fields: tuple                 # ((name, value), ...) in declaration order

    def get(self, name, default=NO):
        for k, v in self.fields:
            if k == name:
                return v
        return default

    def has(self, name):
        return any(k == name for k, _ in self.fields)

    def with_(self, name, value):
        return StructValue(self.type_name, tuple((k, value if k == name else v) for k, v in self.fields))

    def __str__(self):
        from view_tree import show
        return self.type_name + '(' + ', '.join(f'{k}: {show(v)}' for k, v in self.fields) + ')'


@dataclass(frozen=True)
class Closure:
    node: object                  # closure Node
    env: object                   # captured Env

    def __str__(self):
        return '{ … }'


@dataclass(frozen=True)
class KeyPath:
    names: tuple

    def __str__(self):
        return '\\.' + '.'.join(self.names)


# ------------------------------------------------------------------ control flow
class _Return(Exception):
    def __init__(self, value=None):
        self.value = value


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Throw(Exception):
    def __init__(self, value):
        self.value = value


class _Limit(Exception):
    pass


# ------------------------------------------------------------------ trace
@dataclass
class TraceEntry:
    kind: str                     # block, state, print, device, skip, event, note
    depth: int
    title: str
    text: str = ''
    path: object = None
    start: int = 0
    end: int = 0


@dataclass
class Trace:
    title: str = ''
    entries: list = field(default_factory=list)
    events: list = field(default_factory=list)          # dismiss, ...
    dry_run: bool = False

    def add(self, *a, **kw):
        self.entries.append(TraceEntry(*a, **kw))

    @property
    def state_changes(self):
        return [e for e in self.entries if e.kind == 'state']

    @property
    def skipped(self):
        return [e for e in self.entries if e.kind in ('skip', 'device')]

    @property
    def prints(self):
        return [e.text for e in self.entries if e.kind == 'print']

    def blocks(self):
        return [e for e in self.entries if e.kind == 'block']


_ACTIVE = []                      # stack of active Interpreter objects (for state-write tracing)
_SEQ = itertools.count(1)


def key_label(key):
    """Human name for a state slot key."""
    if not isinstance(key, tuple):
        return str(key)
    if key and key[0] == '#obj':
        return f'{key[2]}' + ''.join('.' + str(k) for k in key[3:] if not isinstance(k, int))
    if key and key[0] == '#defaults':
        return f'UserDefaults[{key[1]!r}]'
    if key and key[0] == '#env':
        return f'environment {key[1]}'
    parts = [str(k) for k in key if isinstance(k, str) and k not in ('row',)]
    return '.'.join(parts)


def fmt(v):
    """show() with strings quoted, for state displays."""
    from view_tree import show
    if isinstance(v, str):
        return '"' + v + '"'
    return show(v)


def visible_state(state):
    """(label, value, key) for every user-visible state slot, sorted."""
    from view_tree import show
    out = []
    for k, v in state.items():
        if not isinstance(k, tuple) or not k or k[0] in ('#seq', '#env', '#run'):
            continue
        if isinstance(v, ObjectRef):
            continue
        out.append((key_label(k), fmt(v), k))
    out.sort(key=lambda t: t[0].lower())
    return out


# ------------------------------------------------------------------ helpers
def _ev(e, env):
    from view_tree import evaluate
    return evaluate(e, env)


def _unknown(text):
    from view_tree import Unknown
    return Unknown(text)


def _is_unknown(v):
    from view_tree import Unknown
    return isinstance(v, Unknown)


def _contains_unknown(v):
    if _is_unknown(v):
        return True
    return False


def _root_name(e):
    while e is not None:
        if e.kind == 'name':
            return e.name
        if e.kind in ('member', 'subscript'):
            e = e.base
        elif e.kind == 'call':
            e = e.callee
        elif e.kind in ('postfix', 'try', 'await', 'paren'):
            e = e.expr
        else:
            return ''
    return ''


def _split_top(text, sep=','):
    out, depth, cur, q = [], 0, [], False
    for ch in text:
        if ch == '"':
            q = not q
        if not q:
            if ch in '([{':
                depth += 1
            elif ch in ')]}':
                depth -= 1
            elif ch == sep and depth == 0:
                out.append(''.join(cur)); cur = []
                continue
        cur.append(ch)
    if ''.join(cur).strip():
        out.append(''.join(cur))
    return [s.strip() for s in out]


_EXPR_CACHE = {}


def _parse_expr(text):
    hit = _EXPR_CACHE.get(text)
    if hit is None:
        sf = parse(text)
        hit = sf.items[0].expr if (not sf.errors and len(sf.items) == 1 and sf.items[0].kind == 'expr_stmt') else False
        _EXPR_CACHE[text] = hit
    return hit or None


class _TextEnv:
    """Wraps an env so env.text() works for nodes parsed from a pattern string."""


def _type_of(project, name):
    if project is None or not name:
        return None
    info = project.types.get(name.split('<')[0].strip())
    if info is None or not info.decls or info.decls[0][1].keyword == 'extension':
        return None
    return info


def _kw(info):
    return info.decls[0][1].keyword


# ------------------------------------------------------------------ environments for instances
def object_env(project, obj, state):
    from view_tree import Env
    info = project.types.get(obj.type_name)
    path = info.decls[0][0] if info else None
    env = Env(project, info, path, {}, state, obj.key)
    env.self_value = obj
    return env


def struct_env(project, sv, state, extra=None):
    from view_tree import Env
    info = project.types.get(sv.type_name)
    path = info.decls[0][0] if info else None
    vals = dict(sv.fields)
    env = Env(project, info, path, vals, state, ('#struct', sv.type_name))
    env.self_value = sv
    env.struct_fields = [k for k, _ in sv.fields]
    return env


def enum_env(project, info, case, state):
    from view_tree import Env
    env = Env(project, info, info.decls[0][0], {}, state, ('#enum', info.name))
    env.self_value = case
    return env


_ENUM_CACHE = {}


def _enum_for_case(project, case_name, member):
    """Find the enum type that declares `case case_name` and member `member` (cached per project)."""
    cache = _ENUM_CACHE.get(id(project))
    if cache is None or cache[0] is not project:
        _ENUM_CACHE.clear()
        cache = _ENUM_CACHE[id(project)] = (project, {})
    key = (case_name, member)
    if key not in cache[1]:
        cache[1][key] = _enum_for_case_scan(project, case_name, member)
    return cache[1][key]


def _enum_for_case_scan(project, case_name, member):
    for info in project.types.values():
        if not info.decls or info.keyword != 'enum':
            continue
        has_case = False
        for _, m in info.members():
            if m.kind == 'enum_case' and any(_case_name(n) == case_name for n in m.names):
                has_case = True
                break
        if has_case and (member is None or info.property(member) or info.function(member)):
            return info
    return None


def _case_name(n):
    if isinstance(n, str):
        return re.split(r'[\s(=]', n.strip(), maxsplit=1)[0]
    return getattr(n, 'name', '')


def _enum_raw(project, info, case_name):
    for path, m in info.members():
        if m.kind == 'enum_case' and case_name in [_case_name(n) for n in m.names]:
            sf = project.files.get(path)
            text = sf.text[m.start:m.end] if sf else ''
            text = re.sub(r'^\s*(indirect\s+)?case\s+', '', text)
            for part in _split_top(text):
                if _case_name(part) == case_name and '=' in part:
                    e = _parse_expr(part.split('=', 1)[1].strip())
                    if e is not None:
                        from view_tree import Env
                        return _ev(e, Env(project))
    if 'String' in info.inherits:
        return case_name
    if 'Int' in info.inherits:
        cases = [_case_name(n) for _, m in info.members() if m.kind == 'enum_case' for n in m.names]
        if case_name in cases:
            return cases.index(case_name)
    return NO


# ------------------------------------------------------------------ the interpreter
class Interpreter:
    def __init__(self, project, state, trace=None):
        self.project = project
        self.state = state
        self.trace = trace
        self.depth = 0
        self.nesting = 0
        self.steps = 0

    # ---- tracing
    def _note(self, kind, title, text='', node=None, env=None):
        if self.trace is None:
            return
        path = getattr(env, 'path', None) if env is not None else None
        self.trace.add(kind, self.depth, title, text, path, node.start if node is not None else 0,
                       node.end if node is not None else 0)

    def write_state(self, key, value):
        old = self.state.get(key, NO)
        if old is not NO and type(old) is type(value) and old == value:
            return
        self.state[key] = value
        if self.trace is not None and not (isinstance(key, tuple) and key and key[0] in ('#seq', '#env')):
            self.trace.add('state', self.depth, key_label(key),
                           ('(unset)' if old is NO else fmt(old)) + ' → ' + fmt(value))

    def _step(self):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise _Limit()

    # ---- entry points
    def run_closure(self, closure, env, title='Action', args=()):
        """Run a closure Node (button action etc.) in env."""
        _ACTIVE.append(self)
        try:
            if closure.kind != 'closure':
                return self.call_value(_ev_value_for_action(closure, env, self), list(args), env, closure)
            self._note('block', title, env.text(closure), closure, env)
            self.depth += 1
            try:
                return self.invoke_closure(Closure(closure, env), list(args))
            finally:
                self.depth -= 1
        except _Limit:
            self._note('skip', 'Stopped: too many steps (endless loop?)')
        except _Throw as t:
            from view_tree import show
            self._note('note', 'Error thrown: ' + show(t.value))
        finally:
            _ACTIVE.pop()
        return None

    # ---- statements
    def block(self, stmts, env):
        for st in stmts:
            self.stmt(st, env)

    def stmt(self, st, env):
        self._step()
        k = st.kind
        if k == 'expr_stmt':
            self.expr_stmt(st.expr, env, st)
        elif k == 'var':
            for b in st.bindings:
                v = self.eval(b.init, env) if b.init is not None else None
                if _is_unknown(v) and b.init is not None:
                    inner = b.init
                    while inner.kind in ('try', 'await', 'postfix', 'paren'):
                        inner = inner.expr
                    kind = DEVICE_ROOTS.get(_root_name(inner))
                    if kind:
                        self._note('device', f'Runs on a real device only ({kind})', ' '.join(env.text(st).split()), st, env)
                name = b.name
                if isinstance(name, str) and name.startswith('(') and isinstance(v, tuple):
                    for n, x in zip(_split_top(name[1:-1]), v):
                        env.values[n.replace('let ', '').replace('var ', '').strip()] = x
                elif isinstance(name, str):
                    env.values[name] = v
        elif k == 'if':
            self.if_stmt(st, env)
        elif k == 'guard':
            ok = self.conditions(st.conds, env)
            if ok is False:
                self.block(st.body.body, env)
                self._note('skip', 'guard else did not exit', env.text(st), st, env)
            elif ok is None:
                self._note('skip', 'guard condition unknown — assumed true', env.text(st).split('{')[0].strip(), st, env)
        elif k == 'return':
            raise _Return(self.eval(st.expr, env) if st.expr is not None else None)
        elif k == 'throw':
            raise _Throw(self.eval(st.expr, env))
        elif k == 'break':
            raise _Break()
        elif k == 'continue':
            raise _Continue()
        elif k == 'fallthrough':
            raise _Continue()
        elif k == 'for':
            self.for_stmt(st, env)
        elif k == 'while':
            n = 0
            while True:
                c = self.conditions(st.conds, env)
                if c is not True:
                    if c is None:
                        self._note('skip', 'while condition unknown', env.text(st).split('{')[0].strip(), st, env)
                    break
                n += 1
                if n > MAX_LOOP:
                    self._note('skip', 'Loop stopped after %d iterations' % MAX_LOOP, '', st, env)
                    break
                try:
                    self.block(st.body.body, env)
                except _Break:
                    break
                except _Continue:
                    continue
        elif k == 'repeat':
            n = 0
            while True:
                n += 1
                try:
                    self.block(st.body.body, env)
                except _Break:
                    break
                except _Continue:
                    pass
                c = self.eval(st.cond, env)
                if c is not True or n > MAX_LOOP:
                    break
        elif k == 'switch':
            self.switch_stmt(st, env)
        elif k == 'do':
            try:
                self.block(st.body.body if st.body.kind == 'block' else st.body, env)
            except _Throw as t:
                if st.catches:
                    c = st.catches[0]
                    body = c.body.body if hasattr(c, 'body') and hasattr(c.body, 'body') else getattr(c, 'body', [])
                    env.values['error'] = t.value
                    self.block(body if isinstance(body, list) else [], env)
                else:
                    raise
        elif k == 'block':
            self.block(st.body, env)
        elif k == 'defer':
            pass
        elif k in ('func', 'type', 'typealias', 'import'):
            if k == 'func':
                env.values[st.name] = Closure(st, env)
        elif k == 'ifconfig':
            from view_tree import _choose_clause
            self.block(_choose_clause(st.clauses), env)
        else:
            self._note('skip', 'Not simulated', env.text(st), st, env)

    def expr_stmt(self, e, env, st):
        if e.kind == 'binary' and e.op in ('=', '+=', '-=', '*=', '/=', '%=', '&&=', '||='):
            v = self.eval(e.rhs, env)
            if e.op != '=':
                cur = self.eval(e.lhs, env)
                v = _arith(e.op[:-1], cur, v)
                if v is NO:
                    self._note('skip', 'Value unknown', env.text(st), st, env)
                    return
            if _is_unknown(v):
                self._note('skip', 'Value unknown — not assigned', ' '.join(env.text(st).split()), st, env)
                return
            if e.lhs.kind == 'name' and e.lhs.name == '_':
                return
            if not self.assign(e.lhs, v, env):
                self._note('skip', 'Cannot assign', ' '.join(env.text(st).split()), st, env)
            return
        v = self.eval(e, env, statement=True)
        if _is_unknown(v) and e.kind in ('call', 'member', 'name', 'try', 'await'):
            text = ' '.join(env.text(st).split())
            kind = DEVICE_ROOTS.get(_root_name(e if e.kind != 'try' else e.expr))
            if kind:
                self._note('device', f'Runs on a real device only ({kind})', text, st, env)
            elif not getattr(v, '_reported', False):
                self._note('skip', 'Not simulated', text, st, env)

    def if_stmt(self, st, env):
        c = self.conditions(st.conds, env)
        if c is True:
            self.block(st.then.body, env)
        elif c is False:
            if st.orelse is not None:
                if st.orelse.kind == 'if':
                    self.if_stmt(st.orelse, env)
                else:
                    self.block(st.orelse.body, env)
        else:
            self._note('skip', 'Condition unknown — skipped', 'if ' + env.text(st).split('{')[0][2:].strip(), st, env)

    def conditions(self, conds, env):
        """True / False / None (unknown). Binds `if let` names into env.values."""
        for c in conds:
            if c.kind == 'expr_cond':
                v = self.eval(c.expr, env)
                if v is False:
                    return False
                if v is not True:
                    return None
            elif c.kind == 'bind_cond':
                pattern = c.pattern.strip()
                v = self.eval(c.expr, env) if c.expr is not None else env.lookup(pattern)
                if v is None:
                    return False
                if _is_unknown(v):
                    return None
                if pattern.startswith('('):
                    if isinstance(v, tuple):
                        for n, x in zip(_split_top(pattern[1:-1]), v):
                            env.values[n.strip()] = x
                else:
                    env.values[pattern] = v
            elif c.kind == 'case_cond':
                v = self.eval(c.expr, env)
                r = self.match(c.pattern, v, env)
                if r is not True:
                    return r
            elif c.kind == 'available':
                continue
        return True

    def for_stmt(self, st, env):
        seq = self.eval(st.seq, env)
        if isinstance(seq, dict):
            seq = list(seq.items())
        elif isinstance(seq, str):
            seq = list(seq)
        elif isinstance(seq, (set, frozenset)):
            seq = list(seq)
        if not isinstance(seq, (list, tuple)):
            self._note('skip', 'Loop over unknown values — skipped', 'for ' + st.pattern + ' in ' + env.text(st.seq), st, env)
            return
        pattern = st.pattern.strip()
        for i, item in enumerate(seq):
            if i >= MAX_LOOP:
                break
            self._bind_pattern(pattern, item, env)
            if st.where is not None and self.eval(st.where, env) is not True:
                continue
            try:
                self.block(st.body.body, env)
            except _Break:
                break
            except _Continue:
                continue

    def _bind_pattern(self, pattern, item, env):
        pattern = re.sub(r'^(case\s+)?(let|var)\s+', '', pattern)
        if pattern.startswith('(') and isinstance(item, tuple):
            for n, x in zip(_split_top(pattern[1:-1]), item):
                n = re.sub(r'^(let|var)\s+', '', n)
                if n != '_':
                    env.values[n] = x
        elif pattern != '_':
            env.values[pattern] = item

    def switch_stmt(self, st, env):
        v = self.eval(st.subject, env)
        cases = []
        for c in st.cases:
            if c.kind == 'ifconfig':
                from view_tree import _choose_clause
                cases.extend(_choose_clause(c.clauses))
            else:
                cases.append(c)
        unknown_seen = False
        for i, c in enumerate(cases):
            if c.patterns is None:
                hit = True
            else:
                hit = None if _is_unknown(v) else False
                for p in _split_top(c.patterns):
                    r = self.match(p, v, env)
                    if r is True:
                        hit = True
                        break
                    if r is None:
                        hit = None
            if hit is None:
                unknown_seen = True
                continue
            if hit and not (c.patterns is None and unknown_seen):
                j = i
                while True:
                    try:
                        self.block(cases[j].body, env)
                    except _Break:
                        pass
                    except _Continue:
                        if j + 1 < len(cases) and _ends_with_fallthrough(cases[j]):
                            j += 1
                            continue
                        raise
                    break
                return
        if unknown_seen:
            self._note('skip', 'switch value unknown — skipped', 'switch ' + env.text(st.subject), st, env)

    def match(self, pattern, v, env):
        """Match a case pattern (text) against v. Binds names. True / False / None."""
        pattern = pattern.strip()
        where = None
        m = re.search(r'\swhere\s', pattern)
        if m:
            pattern, where = pattern[:m.start()].strip(), pattern[m.end():].strip()
        r = self._match(pattern, v, env)
        if r is True and where:
            e = _parse_expr(where)
            w = self.eval(e, env) if e is not None else None
            return True if w is True else (False if w is False else None)
        return r

    def _match(self, pattern, v, env):
        if pattern == '_':
            return True
        if re.match(r'^(let|var)\s', pattern):
            inner = pattern.split(None, 1)[1].strip()
            if re.fullmatch(r'\w+', inner):
                env.values[inner] = v
                return True
            pattern = re.sub(r'(?<=[(,])\s*(\w+)\s*(?=[,)])', r' let \1', inner)
        if pattern.endswith('?') and re.fullmatch(r'(let|var)?\s*\w+\?', pattern):
            if v is None:
                return False
            env.values[pattern.rstrip('?').split()[-1]] = v
            return True
        em = re.fullmatch(r'(?:[\w.]*)\.(\w+)\s*(\((.*)\))?', pattern, re.S)
        if em and not pattern[0].isdigit():
            from view_tree import EnumCase
            if _is_unknown(v):
                return None
            name = em.group(1)
            if isinstance(v, EnumCase):
                if v.name != name:
                    return False
                if em.group(2):
                    subs = _split_top(em.group(3))
                    vals = list(getattr(v, 'args', ()) or ())
                    for i, sp in enumerate(subs):
                        sp = re.sub(r'^\w+\s*:\s*', '', sp)
                        x = vals[i] if i < len(vals) else _unknown(sp)
                        bm = re.fullmatch(r'(?:let|var)\s+(\w+)', sp)
                        if bm:
                            env.values[bm.group(1)] = x
                        elif sp != '_':
                            r = self._match(sp, x, env)
                            if r is not True:
                                return r
                return True
            if v is None:
                return name == 'none'
            if isinstance(v, str) and pattern.startswith('.'):
                return v == name
            if name == 'some' and v is not None:
                if em.group(3):
                    bm = re.fullmatch(r'(?:let|var)\s+(\w+)', em.group(3).strip())
                    if bm:
                        env.values[bm.group(1)] = v
                return True
            return False
        e = _parse_expr(pattern)
        if e is None:
            return None
        pv = self.eval(e, env)
        if _is_unknown(pv) or _is_unknown(v):
            return None
        if e.kind == 'binary' and e.op in ('...', '..<') and isinstance(pv, list):
            lo = self.eval(e.lhs, env)
            hi = self.eval(e.rhs, env)
            try:
                return lo <= v <= hi if e.op == '...' else lo <= v < hi
            except TypeError:
                return False
        from view_tree import _eq
        return _eq(pv, v)

    # ---- assignment
    def assign(self, target, value, env):
        k = target.kind
        if k == 'name':
            return self.assign_name(target.name, value, env)
        if k in ('postfix', 'paren', 'try', 'await'):
            return self.assign(target.expr, value, env)
        if k == 'member':
            base = target.base
            if base.kind == 'name' and base.name == 'self':
                return self.assign_self(target.name, value, env)
            b = self.eval(base, env)
            if isinstance(b, ObjectRef):
                self.write_state(b.key + (target.name,), value)
                return True
            if isinstance(b, StructValue):
                return self.assign(base, b.with_(target.name, value), env)
            if isinstance(b, tuple) and target.name.isdigit():
                lst = list(b)
                i = int(target.name)
                if i < len(lst):
                    lst[i] = value
                    return self.assign(base, tuple(lst), env)
            return False
        if k == 'subscript':
            b = self.eval(target.base, env)
            if not target.args:
                return False
            idx = self.eval(target.args[0].expr, env)
            if isinstance(b, list) and isinstance(idx, int) and not isinstance(idx, bool) and -len(b) <= idx < len(b):
                nb = list(b)
                nb[idx] = value
                return self.assign(target.base, nb, env)
            if isinstance(b, dict) and not _is_unknown(idx):
                nb = dict(b)
                if value is None:
                    nb.pop(idx, None)
                else:
                    nb[idx] = value
                return self.assign(target.base, nb, env)
            return False
        return False

    def assign_self(self, name, value, env):
        """`self.name = value`: always the property, never a same-named local/parameter."""
        from view_tree import Ref
        if getattr(env, 'struct_fields', None) is not None:
            env.values[name] = value
            return True
        cur = env.values.get(name)
        if isinstance(cur, Ref):
            self.write_state(cur.key, value)
            return True
        if env.instance:
            self.write_state(env.instance + (name,), value)
            return True
        return False

    def assign_name(self, name, value, env):
        from view_tree import Ref
        if name in env.values:
            cur = env.values[name]
            if isinstance(cur, Ref):
                self.write_state(cur.key, value)
            else:
                env.values[name] = value
            return True
        holder = getattr(env, 'struct_fields', None)
        if holder is not None:
            env.values[name] = value
            return True
        if env.type is not None or env.instance:
            self.write_state(env.instance + (name,), value)
            return True
        return False

    # ---- expressions
    def eval(self, e, env, statement=False):
        if e is None:
            return None
        k = e.kind
        if k == 'call':
            r = self.call(e, env, statement)
            if r is not NO:
                return r
        elif k in ('try', 'await'):
            inner = e.expr
            v = self.eval(inner, env, statement)
            return v
        elif k == 'closure':
            return Closure(e, env)
        return _ev(e, env)

    def call(self, e, env, statement=False):
        """Calls with side effects. Returns NO to fall back to pure evaluation."""
        from view_tree import _callee_name, ViewValue
        callee = e.callee
        name = _callee_name(e)
        trailing = [c for _, c in e.trailing]
        # wrappers that just run their closure
        if callee.kind == 'name' and name in ('withAnimation', 'withTransaction', 'Task', 'MainActor.run') and trailing:
            if name == 'Task':
                self._note('note', 'Task { … } (run immediately)', '', e, env)
            return self.invoke_closure(Closure(trailing[-1], env), [])
        if callee.kind == 'member' and name in ('async', 'asyncAfter', 'run', 'sync') and trailing:
            root = _root_name(callee)
            if root in ('DispatchQueue', 'MainActor', 'Task'):
                if name == 'asyncAfter':
                    self._note('note', 'Delayed code (run immediately in the preview)', '', e, env)
                return self.invoke_closure(Closure(trailing[-1], env), [])
        if callee.kind == 'member' and name == 'scheduledTimer':
            self._note('device', 'Timer (not started in the preview)', ' '.join(env.text(e).split())[:120], e, env)
            r = _unknown('Timer'); r_reported(r)
            return r
        if callee.kind == 'name' and name == 'print':
            from view_tree import show
            parts = [self.eval(a.expr, env) for a in e.args if a.label not in ('separator', 'terminator')]
            text = ' '.join(show(p) if not isinstance(p, str) else p for p in parts)
            self._note('print', 'print', text, e, env)
            return None
        if callee.kind == 'name' and name in ('dismiss',) and not e.args:
            v = env.lookup('dismiss')
            if not isinstance(v, Closure):
                if self.trace is not None:
                    self.trace.events.append('dismiss')
                self._note('event', 'dismiss()', '', e, env)
                return None
        if callee.kind == 'member' and name == 'callAsFunction' or (callee.kind == 'name' and name == 'dismiss'):
            pass
        if callee.kind == 'name' and name in ('fatalError', 'preconditionFailure'):
            self._note('skip', 'fatalError reached', env.text(e), e, env)
            raise _Return(None)
        if callee.kind == 'name' and name in ('assert', 'precondition', 'assertionFailure'):
            return None
        # UserDefaults (simulated in memory)
        if callee.kind == 'member' and _root_name(callee) == 'UserDefaults':
            return self.user_defaults(e, env, name)
        # self.method(...) / method(...)
        if callee.kind == 'name' or (callee.kind == 'member' and callee.base.kind == 'name' and callee.base.name == 'self'):
            local = env.values.get(name, NO) if callee.kind == 'name' else NO
            if local is not NO and isinstance(local, (Closure, ViewValue, KeyPath)):
                return self.call_value(local, self.args(e, env), env, e)
            if env.type is not None:
                f = _find_func(env.type, name, e)
                if f is not None:
                    return self.call_function(f, env, e, self_value=getattr(env, 'self_value', None), caller=env)
            g = _global_func(self.project, name, e)
            if g is not None:
                from view_tree import Env
                return self.call_function(g, Env(self.project, None, g[0], {}, self.state), e, caller=env)
            info = _type_of(self.project, name) if callee.kind == 'name' else None
            if info is not None and not info.is_view:
                return self.construct(info, e, env)
            if local is not NO and not _is_unknown(local):
                return self.call_value(local, self.args(e, env), env, e)
            return NO
        if callee.kind == 'member':
            base_e = callee.base
            # static calls: Type.make()
            if base_e.kind == 'name' and base_e.name[:1].isupper():
                info = _type_of(self.project, base_e.name)
                if info is not None:
                    f = _find_func(info, name, e)
                    if f is not None:
                        from view_tree import Env
                        return self.call_function(f, Env(self.project, info, f[0], {}, self.state, ('#static', info.name)), e, caller=env)
                    if name == 'init':
                        return self.construct(info, e, env)
                if base_e.name in DEVICE_ROOTS:
                    return NO
            base = self.eval(base_e, env)
            if isinstance(base, ObjectRef):
                info = self.project.types.get(base.type_name)
                f = _find_func(info, name, e) if info else None
                if f is not None:
                    return self.call_function(f, object_env(self.project, base, self.state), e, self_value=base, caller=env)
                v = self.state.get(base.key + (name,), NO)
                if isinstance(v, (Closure, ViewValue)):
                    return self.call_value(v, self.args(e, env), env, e)
                return NO
            if isinstance(base, StructValue):
                info = self.project.types.get(base.type_name)
                f = _find_func(info, name, e) if info else None
                if f is not None:
                    senv = struct_env(self.project, base, self.state)
                    r = self.call_function(f, senv, e, self_value=base, caller=env)
                    if 'mutating' in f[1].mods:
                        nv = StructValue(base.type_name, tuple((k, senv.values.get(k, v)) for k, v in base.fields))
                        if nv != base:
                            self.assign(base_e, nv, env)
                    return r
                v = base.get(name)
                if isinstance(v, (Closure, ViewValue)):
                    return self.call_value(v, self.args(e, env), env, e)
                return NO
            from view_tree import EnumCase
            if isinstance(base, EnumCase):
                info = _enum_for_case(self.project, base.name, name)
                f = _find_func(info, name, e) if info else None
                if f is not None:
                    return self.call_function(f, enum_env(self.project, info, base, self.state), e, self_value=base, caller=env)
            if isinstance(base, (Closure, ViewValue)) and name == 'callAsFunction':
                return self.call_value(base, self.args(e, env), env, e)
            r = self.builtin_method(base, name, e, env, base_e)
            if r is not NO:
                return r
        if callee.kind == 'implicit_member':
            from view_tree import EnumCase
            return EnumCase(callee.name, tuple(self.eval(a.expr, env) for a in e.args))
        if callee.kind in ('closure', 'paren'):
            fn = self.eval(callee, env)
            if isinstance(fn, Closure):
                return self.call_value(fn, self.args(e, env), env, e)
        return NO

    def args(self, e, env):
        out = []
        for a in e.args:
            if a.expr is None:
                continue
            x = a.expr
            if x.kind == 'prefix' and x.op == '&':
                x = x.expr
            out.append(self.eval(x, env))
        out.extend(Closure(c, env) for _, c in e.trailing)
        return out

    def user_defaults(self, e, env, name):
        args = {a.label: a.expr for a in e.args}
        pos = [a.expr for a in e.args if not a.label]
        key = self.eval(args.get('forKey'), env) if 'forKey' in args else None
        if name == 'set' and pos and key is not None:
            self.write_state(('#defaults', key), self.eval(pos[0], env))
            return None
        if name == 'removeObject' and key is not None:
            self.state.pop(('#defaults', key), None)
            return None
        defaults = {'integer': 0, 'double': 0.0, 'bool': False, 'string': None, 'object': None, 'array': None,
                    'dictionary': None, 'float': 0.0, 'data': None}
        if name in defaults and key is not None:
            return self.state.get(('#defaults', key), defaults[name])
        return NO

    # ---- functions & closures
    def call_function(self, f, env, call, self_value=None, caller=None):
        path, fn = f
        if self.nesting > 48:
            raise _Limit()
        self.nesting += 1
        try:
            return self._call_function(path, fn, env, call, self_value, caller)
        finally:
            self.nesting -= 1

    def _call_function(self, path, fn, env, call, self_value, caller):
        from view_tree import Env
        params = fn.params
        values = dict(env.values) if getattr(env, 'struct_fields', None) is None else env.values
        fenv = env.child(path=path, values=values) if getattr(env, 'struct_fields', None) is None else env
        fenv.path = path
        if self_value is not None:
            fenv.self_value = self_value
        bound = self._bind_args(params, call, caller if caller is not None else env, fenv)
        owner = fenv.type.name if fenv.type is not None else ''
        title = (owner + '.' if owner else '') + fn.name + '(' + ''.join(
            (p.label if p.label and p.label != '_' else '_') + ':' for p in params) + ')'
        sf = self.project.files.get(path)
        self._note('block', title, sf.text[fn.start:fn.end] if sf else '', fn, fenv)
        self.depth += 1
        try:
            r = self._run_body(fn.body.body if fn.body is not None else [], fenv, implicit=fn.ret is not None)
        finally:
            self.depth -= 1
        # inout write-back
        if call is not None:
            for p, a in bound:
                if p.type and 'inout' in p.type and a is not None and a.kind == 'prefix' and a.op == '&':
                    self.assign(a.expr, fenv.values.get(p.name), caller if caller is not None else env)
        return r

    def _bind_args(self, params, call, caller_env, fenv):
        bound = []
        if call is None:
            return bound
        args = [a for a in call.args if a.expr is not None]
        trailing = [c for _, c in call.trailing]
        j = 0
        used = set()
        for p in params:
            plabel = p.label if p.label is not None else p.name
            plabel = None if plabel == '_' else plabel
            a = None
            if j < len(args) and (args[j].label == plabel or (args[j].label is None and plabel is None)):
                a = args[j]; j += 1
            elif j < len(args) and args[j].label is None and plabel is not None and p.label is None:
                a = args[j]; j += 1
            if a is not None:
                x = a.expr
                v = self.eval(x.expr if x.kind == 'prefix' and x.op == '&' else x, caller_env)
                fenv.values[p.name] = v
                bound.append((p, x))
            elif trailing and (p.type and ('->' in p.type) or p.default is None):
                fenv.values[p.name] = Closure(trailing.pop(0), caller_env)
                bound.append((p, None))
            elif p.default is not None:
                fenv.values[p.name] = self.eval(p.default, fenv)
                bound.append((p, None))
            else:
                fenv.values[p.name] = _unknown(p.name)
        return bound

    def _run_body(self, body, env, implicit=False):
        try:
            if implicit and len(body) == 1 and body[0].kind == 'expr_stmt':
                e = body[0].expr
                if not (e.kind == 'binary' and e.op in ('=', '+=', '-=', '*=', '/=')):
                    return self.eval(e, env, statement=True)
            if implicit and len(body) == 1 and body[0].kind in ('if', 'switch'):
                return self._expr_body(body[0], env)
            self.block(body, env)
        except _Return as r:
            return r.value
        return None

    def _expr_body(self, st, env):
        """Swift 5.9 if/switch expressions used as an implicit return."""
        self.stmt(st, env)
        return None

    def invoke_closure(self, c, args):
        node, cenv = c.node, c.env
        self.nesting += 1
        try:
            if self.nesting > 64:
                raise _Limit()
            return self._invoke_closure(node, cenv, args)
        finally:
            self.nesting -= 1

    def _invoke_closure(self, node, cenv, args):
        env = cenv.child(values=dict(cenv.values))
        for attr in ('self_value', 'struct_fields'):
            if hasattr(cenv, attr):
                setattr(env, attr, getattr(cenv, attr))
        params = list(node.params) if node.params else []
        if params:
            if len(params) > 1 and len(args) == 1 and isinstance(args[0], tuple):
                args = list(args[0])
            for p, v in zip(params, args):
                if p != '_':
                    env.values[p] = v
        else:
            for i, v in enumerate(args):
                env.values['$' + str(i)] = v
        return self._run_body(node.body, env, implicit=True)

    def call_value(self, fn, args, env, node=None):
        from view_tree import ViewValue
        if isinstance(fn, KeyPath):
            v = args[0] if args else None
            for n in fn.names:
                v = self.member(v, n)
            return v
        if isinstance(fn, ViewValue) and fn.closure:
            fn = Closure(fn.expr, fn.env)
        if isinstance(fn, Closure):
            if fn.node.kind == 'func':
                c = fn.node
                fenv = fn.env.child(values=dict(fn.env.values))
                for p, v in zip(c.params, args):
                    fenv.values[p.name] = v
                return self._run_body(c.body.body, fenv, implicit=c.ret is not None)
            where = fn.env.type.name if fn.env.type is not None else ''
            if node is not None and self.trace is not None and fn.env is not env:
                self._note('block', 'Closure passed in' + (f' from {where}' if where else ''), fn.env.text(fn.node),
                           fn.node, fn.env)
                self.depth += 1
                try:
                    return self.invoke_closure(fn, args)
                finally:
                    self.depth -= 1
            return self.invoke_closure(fn, args)
        return _unknown('call')

    def member(self, v, name):
        if isinstance(v, ObjectRef):
            return object_env(self.project, v, self.state).lookup(name)
        if isinstance(v, StructValue):
            x = v.get(name)
            if x is not NO:
                return x
            return struct_env(self.project, v, self.state).lookup(name)
        if isinstance(v, dict):
            return v.get(name)
        return _member_builtin(v, name)

    # ---- construction
    def construct(self, info, e, env):
        kw = _kw(info)
        if kw == 'enum':
            return NO
        if kw == 'class' or kw == 'actor':
            key = ('#obj', next(_SEQ), info.name)
            obj = ObjectRef(key, info.name)
            oenv = object_env(self.project, obj, self.state)
            for n, b, v, p in info.stored_properties():
                if b.init is not None:
                    self.state[key + (n,)] = self.eval(b.init, oenv)
                elif b.type and b.type.strip().endswith('?'):
                    self.state[key + (n,)] = None
            self._run_init(info, e, env, oenv)
            return obj
        # struct
        props = info.stored_properties()
        fields = {}
        senv = struct_env(self.project, StructValue(info.name, ()), self.state)
        senv.values = {}
        senv.struct_fields = [n for n, b, v, p in props]
        for n, b, v, p in props:
            if b.init is not None:
                fields[n] = self.eval(b.init, senv)
            elif b.type and b.type.strip().endswith('?'):
                fields[n] = None
            else:
                fields[n] = _unknown(n)
            senv.values[n] = fields[n]
        if not self._run_init(info, e, env, senv):
            # memberwise init
            names = [n for n, b, v, p in props if not (v.keyword == 'let' and b.init is not None)]
            args = [a for a in e.args if a.expr is not None] if e is not None else []
            i = 0
            for a in args:
                if a.label in names:
                    senv.values[a.label] = self.eval(a.expr, env)
                elif a.label is None and i < len(names):
                    senv.values[names[i]] = self.eval(a.expr, env)
                i += 1
            if e is not None:
                for (label, c) in e.trailing:
                    target = label if label in names else next((n for n in names if isinstance(senv.values.get(n), type(_unknown('')))), None)
                    if target:
                        senv.values[target] = Closure(c, env)
        return StructValue(info.name, tuple((n, senv.values.get(n)) for n, b, v, p in props))

    def _run_init(self, info, e, caller_env, ienv):
        inits = info.inits()
        if not inits:
            return False
        nargs = len([a for a in e.args if a.expr is not None]) + len(e.trailing) if e is not None else 0
        labels = [a.label for a in e.args] if e is not None else []
        best = None
        for ipath, init in inits:
            plabels = [(p.label if p.label is not None else p.name) for p in init.params]
            plabels = [None if l == '_' else l for l in plabels]
            required = [p for p in init.params if p.default is None]
            if len(required) <= nargs <= len(init.params) and all(l in plabels for l in labels if l):
                best = (ipath, init)
                if [l for l in plabels[:len(labels)]] == labels:
                    break
        if best is None:
            return False
        ipath, init = best
        saved = ienv.path
        ienv.path = ipath
        self._bind_args(init.params, e, caller_env, ienv)
        self.depth += 1
        try:
            self._run_body(init.body.body, ienv)
        finally:
            self.depth -= 1
            ienv.path = saved
        # parameters shadow fields while running; restore field values assigned via self.x
        return True

    # ---- builtin methods on Swift values
    def builtin_method(self, base, name, e, env, base_e):
        from view_tree import show, _eq
        args = self.args(e, env)
        labels = [a.label for a in e.args] + [None] * len(e.trailing)
        fn = args[-1] if args and isinstance(args[-1], (Closure, KeyPath)) else None
        call = lambda f, *xs: self.call_value(f, list(xs), env)

        def mutate(nv):
            if not self.assign(base_e, nv, env):
                self._note('skip', 'Cannot change', env.text(e), e, env)

        if _is_unknown(base):
            return NO
        if isinstance(base, bool) and name == 'toggle':
            mutate(not base)
            return None
        if isinstance(base, list):
            if name == 'append':
                if labels and labels[0] == 'contentsOf' and isinstance(args[0], list):
                    mutate(base + args[0])
                else:
                    mutate(base + [args[0]] if args else base)
                return None
            if name == 'insert' and len(args) >= 2 and isinstance(args[1], int):
                nb = list(base); nb.insert(args[1], args[0]); mutate(nb); return None
            if name == 'remove' and args and isinstance(args[0], int) and 0 <= args[0] < len(base):
                nb = list(base); x = nb.pop(args[0]); mutate(nb); return x
            if name == 'remove' and args and isinstance(args[0], (set, list)) and labels[0] == 'atOffsets':
                idx = set(args[0]); mutate([x for i, x in enumerate(base) if i not in idx]); return None
            if name == 'removeAll':
                if fn is not None:
                    mutate([x for x in base if call(fn, x) is not True])
                else:
                    mutate([])
                return None
            if name in ('removeLast', 'popLast') and base:
                n = args[0] if args and isinstance(args[0], int) else 1
                mutate(base[:-n]); return base[-1]
            if name in ('removeFirst',) and base:
                n = args[0] if args and isinstance(args[0], int) else 1
                mutate(base[n:]); return base[0]
            if name == 'move' and len(args) >= 2:
                src = sorted(args[0]) if isinstance(args[0], (list, set)) else []
                dst = args[1]
                if isinstance(dst, int):
                    moving = [base[i] for i in src if i < len(base)]
                    rest = [x for i, x in enumerate(base) if i not in set(src)]
                    before = len([i for i in src if i < dst])
                    k = dst - before
                    mutate(rest[:k] + moving + rest[k:])
                return None
            if name == 'swapAt' and len(args) == 2:
                nb = list(base); i, j = args; nb[i], nb[j] = nb[j], nb[i]; mutate(nb); return None
            if name == 'sort':
                mutate(self._sorted(base, fn, env)); return None
            if name == 'reverse':
                mutate(base[::-1]); return None
            if name == 'shuffle':
                return None
            if name == 'filter' and fn is not None:
                return [x for x in base if call(fn, x) is True]
            if name in ('map', 'compactMap', 'flatMap') and fn is not None:
                out = [call(fn, x) for x in base]
                if name == 'compactMap':
                    out = [x for x in out if x is not None]
                if name == 'flatMap':
                    out = [y for x in out for y in (x if isinstance(x, list) else [x])]
                return out
            if name == 'forEach' and fn is not None:
                for x in base:
                    call(fn, x)
                return None
            if name == 'contains':
                if fn is not None and labels and labels[0] == 'where' or (fn is not None and not labels[0]):
                    return any(call(fn, x) is True for x in base)
                if args:
                    return any(_eq(x, args[0]) for x in base)
            if name == 'allSatisfy' and fn is not None:
                return all(call(fn, x) is True for x in base)
            if name == 'first' and fn is not None:
                return next((x for x in base if call(fn, x) is True), None)
            if name == 'last' and fn is not None:
                return next((x for x in reversed(base) if call(fn, x) is True), None)
            if name in ('firstIndex', 'lastIndex'):
                rng = range(len(base)) if name == 'firstIndex' else range(len(base) - 1, -1, -1)
                for i in rng:
                    if (fn is not None and call(fn, base[i]) is True) or (fn is None and args and _eq(base[i], args[0])):
                        return i
                return None
            if name in ('sorted',):
                return self._sorted(base, fn, env)
            if name == 'reversed':
                return base[::-1]
            if name == 'reduce' and len(args) >= 2:
                acc = args[0]
                for x in base:
                    acc = call(args[-1], acc, x)
                return acc
            if name == 'enumerated':
                return [(i, x) for i, x in enumerate(base)]
            if name == 'joined':
                sep = args[0] if args else ''
                if all(isinstance(x, str) for x in base) and isinstance(sep, str):
                    return sep.join(base)
            if name == 'prefix' and args and isinstance(args[0], int):
                return base[:args[0]]
            if name == 'suffix' and args and isinstance(args[0], int):
                return base[-args[0]:] if args[0] else []
            if name == 'dropFirst':
                return base[(args[0] if args else 1):]
            if name == 'dropLast':
                n = args[0] if args else 1
                return base[:-n] if n else list(base)
            if name in ('min', 'max') and base and not fn:
                try:
                    return min(base) if name == 'min' else max(base)
                except TypeError:
                    return NO
            if name == 'count' and fn is not None:
                return len([x for x in base if call(fn, x) is True])
            if name == 'index' and args:
                return args[0] + (args[1] if len(args) > 1 and isinstance(args[1], int) else 0)
        if isinstance(base, dict):
            if name == 'removeValue' and args:
                nb = dict(base); x = nb.pop(args[0], None); mutate(nb); return x
            if name == 'removeAll':
                mutate({}); return None
            if name == 'updateValue' and len(args) >= 2:
                nb = dict(base); nb[args[1]] = args[0]; mutate(nb); return None
            if name == 'filter' and fn is not None:
                return {k: v for k, v in base.items() if call(fn, (k, v)) is True}
            if name == 'mapValues' and fn is not None:
                return {k: call(fn, v) for k, v in base.items()}
            if name == 'map' and fn is not None:
                return [call(fn, (k, v)) for k, v in base.items()]
            if name == 'sorted':
                return self._sorted(list(base.items()), fn, env)
        if isinstance(base, (set, frozenset)):
            if name == 'insert' and args:
                mutate(set(base) | {args[0]}); return None
            if name == 'remove' and args:
                mutate(set(base) - {args[0]}); return None
            if name == 'contains' and args:
                return args[0] in base
            if name == 'formUnion' and args:
                mutate(set(base) | set(args[0])); return None
        if isinstance(base, str):
            if name == 'append' and args and isinstance(args[0], str):
                mutate(base + args[0]); return None
            if name == 'removeAll':
                mutate(''); return None
            if name == 'contains' and args and isinstance(args[0], str):
                return args[0] in base
            if name == 'hasPrefix' and args and isinstance(args[0], str):
                return base.startswith(args[0])
            if name == 'hasSuffix' and args and isinstance(args[0], str):
                return base.endswith(args[0])
            if name in ('uppercased', 'lowercased', 'capitalized'):
                return base.upper() if name == 'uppercased' else base.lower() if name == 'lowercased' else base.title()
            if name == 'trimmingCharacters':
                return base.strip()
            if name in ('components', 'split') and args:
                sep = args[0] if isinstance(args[0], str) else ' '
                parts = base.split(sep)
                return [p for p in parts if p] if name == 'split' else parts
            if name == 'replacingOccurrences' and len(args) >= 2 and isinstance(args[0], str) and isinstance(args[1], str):
                return base.replace(args[0], args[1])
            if name == 'localizedCaseInsensitiveContains' and args and isinstance(args[0], str):
                return args[0].lower() in base.lower()
            if name == 'prefix' and args and isinstance(args[0], int):
                return base[:args[0]]
            if name == 'reversed':
                return base[::-1]
            if name == 'filter' and fn is not None:
                return ''.join(c for c in base if call(fn, c) is True)
        if isinstance(base, (int, float)) and not isinstance(base, bool):
            if name == 'formatted':
                return show(base)
            if name in ('rounded',):
                return float(round(base))
            if name == 'clamped':
                return NO
        if isinstance(base, (Closure,)) and name in ('callAsFunction',):
            return call(base, *args)
        return NO

    def _sorted(self, base, fn, env):
        import functools
        if fn is None:
            try:
                return sorted(base)
            except TypeError:
                return list(base)
        if isinstance(fn, KeyPath):
            try:
                return sorted(base, key=lambda x: self.call_value(fn, [x], env))
            except TypeError:
                return list(base)

        def cmp(a, b):
            if self.call_value(fn, [a, b], env) is True:
                return -1
            if self.call_value(fn, [b, a], env) is True:
                return 1
            return 0
        return sorted(base, key=functools.cmp_to_key(cmp))


def r_reported(v):
    try:
        v._reported = True
    except AttributeError:
        pass


def _ends_with_fallthrough(case):
    return bool(case.body) and case.body[-1].kind == 'fallthrough'


def _arith(op, a, b):
    if _is_unknown(a) or _is_unknown(b):
        return NO
    try:
        if op == '+':
            if isinstance(a, list) and isinstance(b, list):
                return a + b
            if isinstance(a, str) and isinstance(b, str):
                return a + b
            if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
                return a + b
            return NO
        if op == '-':
            return a - b
        if op == '*':
            return a * b
        if op == '/':
            return a / b if isinstance(a, float) or isinstance(b, float) else a // b
        if op == '%':
            return a % b
        if op == '&&':
            return a and b
        if op == '||':
            return a or b
    except Exception:
        return NO
    return NO


def _find_func(info, name, call):
    if info is None:
        return None
    nargs = len([a for a in call.args if a.expr is not None]) + len(call.trailing) if call is not None else 0
    labels = [a.label for a in call.args] if call is not None else []
    best = None
    for path, m in info.functions(name):
        if True:
            required = len([p for p in m.params if p.default is None])
            if required <= nargs <= len(m.params):
                plabels = [None if (p.label if p.label is not None else p.name) == '_' else (p.label if p.label is not None else p.name) for p in m.params]
                if all(l in plabels for l in labels if l):
                    return path, m
                best = best or (path, m)
    return best


_GLOBAL_FUNCS = {}


def _global_func(project, name, call):
    if project is None:
        return None
    cache = _GLOBAL_FUNCS.get(id(project))
    if cache is None or cache[0] is not project:
        idx = {}
        for path, sf in project.files.items():
            for it in sf.items:
                if it.kind == 'func' and it.body is not None:
                    idx.setdefault(it.name, []).append((path, it))
        cache = (project, idx)
        _GLOBAL_FUNCS.clear()
        _GLOBAL_FUNCS[id(project)] = cache
    for path, f in cache[1].get(name, ()):
        return path, f
    return None


def _member_builtin(v, name):
    if isinstance(v, (list, str, dict, set, frozenset)):
        if name == 'count':
            return len(v)
        if name == 'isEmpty':
            return len(v) == 0
    if isinstance(v, list):
        if name in ('first', 'last'):
            return (v[0] if name == 'first' else v[-1]) if v else None
        if name == 'indices':
            return list(range(len(v)))
        if name == 'startIndex':
            return 0
        if name == 'endIndex':
            return len(v)
    if isinstance(v, dict):
        if name == 'keys':
            return list(v.keys())
        if name == 'values':
            return list(v.values())
    if isinstance(v, tuple) and name.isdigit() and int(name) < len(v):
        return v[int(name)]
    if isinstance(v, str):
        if name in ('first', 'last'):
            return (v[0] if name == 'first' else v[-1]) if v else None
    if isinstance(v, (int, float)) and not isinstance(v, bool) and name == 'description':
        from view_tree import show
        return show(v)
    if isinstance(v, bool) and name == 'description':
        return 'true' if v else 'false'
    return NO


def _ev_value_for_action(closure, env, interp):
    """`action: save` / `action: vm.save` -> callable value."""
    if closure.kind == 'name':
        v = env.values.get(closure.name, NO)
        if v is not NO and not _is_unknown(v):
            return v
        if env.type is not None:
            f = _find_func(env.type, closure.name, None)
            if f is not None:
                return Closure(f[1], env.child(path=f[0], values=dict(env.values)))
    if closure.kind == 'member':
        base = interp.eval(closure.base, env)
        if isinstance(base, ObjectRef):
            info = interp.project.types.get(base.type_name)
            f = _find_func(info, closure.name, None) if info else None
            if f is not None:
                return Closure(f[1], object_env(interp.project, base, interp.state).child(path=f[0]))
    return _unknown(env.text(closure))


# ------------------------------------------------------------------ hooks used by view_tree.evaluate
def eval_extra(e, env):
    """Extended evaluation for objects, structs, enums, collections and calls.
    Returns NO when view_tree's basic evaluation should handle `e`."""
    k = e.kind
    project = env.project
    if k == 'name':
        if e.name == 'self':
            v = getattr(env, 'self_value', None)
            return v if v is not None else NO
        return NO
    if k == 'member':
        base_e = e.base
        if base_e.kind == 'name' and base_e.name == 'self':
            return NO
        if base_e.kind == 'name' and base_e.name[:1].isupper() and base_e.name not in env.values:
            info = _type_of(project, base_e.name)
            if info is not None and e.name == 'allCases' and info.keyword == 'enum' and not info.property('allCases'):
                from view_tree import EnumCase
                return [EnumCase(_case_name(n)) for _, m in info.members() if m.kind == 'enum_case' for n in m.names]
            if info is not None:
                prop = info.property(e.name)
                if prop is not None and 'static' in prop[1].mods:
                    from view_tree import Env
                    senv = Env(project, info, prop[0], {}, env.state, ('#static', info.name))
                    if prop[2].init is not None:
                        key = ('#static', info.name, e.name)
                        if key not in env.state:
                            env.state[key] = _unknown(e.name)       # recursion guard
                            env.state[key] = _ev(prop[2].init, senv)
                        return env.state[key]
                    return senv.lookup(e.name)
            return NO
        if base_e.kind == 'implicit_member':
            return NO
        base = _ev(base_e, env)
        if isinstance(base, ObjectRef):
            return object_env(project, base, env.state).lookup(e.name)
        if isinstance(base, StructValue):
            x = base.get(e.name)
            if x is not NO:
                return x
            return struct_env(project, base, env.state).lookup(e.name)
        from view_tree import EnumCase
        if isinstance(base, EnumCase):
            if e.name == 'rawValue':
                info = _enum_for_case(project, base.name, None)
                if info is not None:
                    r = _enum_raw(project, info, base.name)
                    if r is not NO:
                        return r
                return base.name
            info = _enum_for_case(project, base.name, e.name)
            if info is not None:
                return enum_env(project, info, base, env.state).lookup(e.name)
            return NO
        r = _member_builtin(base, e.name)
        if r is not NO:
            return r
        if e.name == 'description' and not _is_unknown(base):
            from view_tree import show
            return show(base)
        return _unknown(env.text(e))       # base already evaluated: don't let the basic path redo it
    if k == 'subscript':
        base = _ev(e.base, env)
        if not e.args:
            return NO
        idx = _ev(e.args[0].expr, env)
        if isinstance(base, (list, str)) and isinstance(idx, int) and not isinstance(idx, bool):
            if -len(base) <= idx < len(base):
                return base[idx]
            return _unknown(env.text(e))
        if isinstance(base, list) and isinstance(idx, list):
            return [base[i] for i in idx if isinstance(i, int) and 0 <= i < len(base)]
        if isinstance(base, dict) and not _is_unknown(idx):
            r = base.get(idx, NO)
            if r is NO:
                d = [a for a in e.args if a.label == 'default']
                return _ev(d[0].expr, env) if d else None
            return r
        return NO
    if k == 'dict':
        out = {}
        for a, b in e.pairs:
            ka = _ev(a, env)
            if _is_unknown(ka):
                return _unknown(env.text(e))
            try:
                out[ka] = _ev(b, env)
            except TypeError:
                return _unknown(env.text(e))
        return out
    if k == 'tuple':
        return tuple(_ev(a.expr, env) for a in e.elements)
    if k == 'closure':
        return Closure(e, env)
    if k == 'keypath':
        names = tuple(x for x in e.text.lstrip('\\').split('.') if x)
        return KeyPath(names)
    if k == 'cast':
        v = _ev(e.expr, env)
        return v
    if k == 'call':
        return _eval_call(e, env)
    return NO


_PURE_BUILTINS = {'min', 'max', 'abs', 'UUID', 'Array', 'Set', 'round', 'floor', 'ceil', 'sqrt', 'stride',
                  'zip', 'Bool'}


def _eval_call(e, env):
    from view_tree import _callee_name, EnumCase
    name = _callee_name(e)
    callee = e.callee
    if callee.kind == 'name' and name in _PURE_BUILTINS:
        args = [_ev(a.expr, env) for a in e.args if a.expr is not None]
        if any(_is_unknown(a) for a in args):
            return NO
        try:
            if name in ('min', 'max') and args:
                vals = args[0] if len(args) == 1 and isinstance(args[0], list) else args
                return min(vals) if name == 'min' else max(vals)
            if name == 'abs' and args:
                return abs(args[0])
            if name == 'UUID':
                return f'UUID-{next(_SEQ)}'
            if name == 'Array':
                return list(args[0]) if args and isinstance(args[0], (list, str, set, dict)) else []
            if name == 'Set':
                return set(args[0]) if args else set()
            if name == 'round' and args:
                return float(round(args[0]))
            if name in ('floor', 'ceil') and args:
                import math
                return float(math.floor(args[0]) if name == 'floor' else math.ceil(args[0]))
            if name == 'sqrt' and args:
                return args[0] ** 0.5
            if name == 'zip' and len(args) == 2:
                return list(zip(args[0], args[1]))
            if name == 'stride':
                labels = {a.label: _ev(a.expr, env) for a in e.args}
                lo, step = labels.get('from'), labels.get('by', 1)
                if 'to' in labels:
                    return list(_frange(lo, labels['to'], step, False))
                if 'through' in labels:
                    return list(_frange(lo, labels['through'], step, True))
            if name == 'Bool' and args and isinstance(args[0], str):
                return {'true': True, 'false': False}.get(args[0])
        except Exception:
            return NO
        return NO
    if callee.kind == 'name' and name in ('Int', 'Double', 'Float') and len(e.args) == 1:
        v = _ev(e.args[0].expr, env)
        if isinstance(v, str):
            try:
                return int(v) if name == 'Int' else float(v)
            except ValueError:
                return None
        return NO
    if callee.kind == 'implicit_member' and e.args:
        args = tuple(_ev(a.expr, env) for a in e.args)
        return EnumCase(callee.name, args)
    if callee.kind == 'member' and callee.base.kind == 'name' and callee.base.name[:1].isupper() \
            and callee.base.name not in env.values and not _type_of(env.project, callee.base.name) \
            and callee.base.name not in ('UserDefaults', 'DispatchQueue', 'MainActor', 'Task'):
        return NO
    if callee.kind == 'member' and callee.base.kind == 'name' and callee.base.name[:1].isupper():
        info = _type_of(env.project, callee.base.name)
        if info is not None and info.keyword == 'enum' and not _find_func(info, callee.name, e):
            return EnumCase(callee.name, tuple(_ev(a.expr, env) for a in e.args))
    # calls that need the interpreter (user types, methods, closures, collection methods)
    interp = _ACTIVE[-1] if _ACTIVE else Interpreter(env.project, env.state)
    if callee.kind == 'name' and name in ('print', 'withAnimation', 'Task', 'dismiss'):
        if not _ACTIVE:
            return NO
    try:
        r = interp.call(e, env)
    except (_Return, _Break, _Continue, _Throw, _Limit):
        return _unknown(env.text(e))
    return r


def _frange(lo, hi, step, inclusive):
    x = lo
    n = 0
    while (x <= hi if inclusive else x < hi) if step > 0 else (x >= hi if inclusive else x > hi):
        yield x
        x += step
        n += 1
        if n > 10000:
            break


def computed_property(env, prop):
    """Run a multi-statement getter (used by Env.lookup)."""
    path, var, binding = prop
    interp = _ACTIVE[-1] if _ACTIVE else Interpreter(env.project, env.state)
    genv = env.child(path=path, values=dict(env.values))
    for attr in ('self_value', 'struct_fields'):
        if hasattr(env, attr):
            setattr(genv, attr, getattr(env, attr))
    saved = interp.trace
    interp.trace = None
    try:
        from view_tree import _getter_body
        return interp._run_body(_getter_body(binding) or [], genv, implicit=True)
    except (_Break, _Continue, _Throw, _Limit):
        return _unknown(binding.name)
    finally:
        interp.trace = saved


# ------------------------------------------------------------------ high level API
def run_action(action, state, project=None, title='Action', dry_run=False):
    """Run a (closure, env) action. Returns a Trace.

    With dry_run the state is restored afterwards: the trace shows what the
    tap would do without changing the app.
    """
    closure, env = action
    trace = Trace(title=title, dry_run=dry_run)
    saved = dict(state) if dry_run else None
    interp = Interpreter(project or env.project, state, trace)
    interp.run_closure(closure, env, title)
    if dry_run:
        state.clear()
        state.update(saved)
    return trace


def run_lifecycle(nodes, state, project, trace, kinds=('onAppear', 'task')):
    """Run .onAppear / .task closures on a freshly shown screen into `trace`."""
    interp = Interpreter(project, state, trace)
    for n in nodes:
        for kind, closure, env in n.props.get('lifecycle', ()):
            if kind in kinds and not n.sample and not n.props.get('repeat'):
                interp.run_closure(closure, env, f'.{kind} of {n.component or n.name}')
    return trace
