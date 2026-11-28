"""Error-tolerant recursive-descent parser for Swift source.

Covers the language as it appears in SwiftUI / UIKit app code: declarations
(types, extensions, properties with accessors, functions, initialisers),
statements (if/guard/switch/for/while/do, #if) and expressions (calls with
labelled and trailing closures, modifier chains, closures, operators with
Swift's whitespace rules, generics, key paths, string interpolation).

Every node records exact start/end offsets into the original source, so the
editor can select, highlight and remove precisely what the user clicks.

Parsing never raises for bad input: a failed declaration or statement is
recorded in `SourceFile.errors` and the parser resumes on the next line.
It does not type-check; that remains the compiler's job.
"""
import sys
from swift_lexer import tokenize, Token, LexError

sys.setrecursionlimit(max(sys.getrecursionlimit(), 6000))


class Node:
    def __init__(self, kind, start, end, **kw):
        self.kind = kind
        self.start = start
        self.end = end
        self.__dict__.update(kw)

    def __repr__(self):
        extra = ', '.join(f'{k}={v!r}' for k, v in self.__dict__.items()
                          if k not in ('kind', 'start', 'end') and not isinstance(v, (list, Node)))
        return f'<{self.kind} {self.start}-{self.end} {extra}>'

    def children(self):
        for v in self.__dict__.values():
            if isinstance(v, Node):
                yield v
            elif isinstance(v, list):
                for x in v:
                    if isinstance(x, Node):
                        yield x
                    elif isinstance(x, tuple):
                        for y in x:
                            if isinstance(y, Node):
                                yield y

    def walk(self):
        stack = [self]
        while stack:
            n = stack.pop()
            yield n
            stack.extend(reversed(list(n.children())))


class ParseError(Exception):
    def __init__(self, msg, pos):
        super().__init__(msg)
        self.pos = pos


class SourceFile:
    def __init__(self, text, items, errors, path=None):
        self.text = text
        self.items = items
        self.errors = errors
        self.path = path

    def line_of(self, offset):
        return self.text.count('\n', 0, offset) + 1


DECL_KEYWORDS = {'struct', 'class', 'enum', 'protocol', 'extension', 'func', 'var', 'let', 'init',
                 'deinit', 'subscript', 'typealias', 'import', 'operator', 'precedencegroup',
                 'associatedtype'}
CONTEXT_DECL = {'actor', 'macro'}
MODIFIERS = {'private', 'fileprivate', 'internal', 'public', 'open', 'static', 'class', 'final',
             'override', 'mutating', 'nonmutating', 'lazy', 'weak', 'unowned', 'convenience',
             'required', 'optional', 'dynamic', 'indirect', 'nonisolated', 'isolated', 'async',
             'prefix', 'postfix', 'infix', 'package', 'consuming', 'borrowing', 'distributed',
             'unsafe', 'nonisolated(unsafe)'}
ACCESSOR_NAMES = {'get', 'set', 'willSet', 'didSet', '_read', '_modify', 'init', 'unsafeAddress',
                  'unsafeMutableAddress'}
ASSIGN_OPS = {'=', '+=', '-=', '*=', '/=', '%=', '&=', '|=', '^=', '<<=', '>>=', '&+=', '&-=', '&*='}

PRECEDENCE = {}
for prec, ops in enumerate([
        ASSIGN_OPS,
        {'?'},                                     # ternary (handled specially)
        {'||'},
        {'&&'},
        {'==', '!=', '<', '>', '<=', '>=', '~=', '===', '!=='},
        {'??'},
        {'as', 'is', 'as?', 'as!'},
        {'...', '..<'},
        {'+', '-', '|', '^', '&+', '&-', '&|'},
        {'*', '/', '%', '&', '&*'},
        {'<<', '>>', '&<<', '&>>'}], start=1):
    for op in ops:
        PRECEDENCE[op] = prec
PRECEDENCE['->'] = 0.5
DEFAULT_PREC = 4.5        # custom operators
RIGHT_ASSOC = ASSIGN_OPS | {'??'}

GENERIC_FOLLOW = {'(', ')', ']', '}', ',', ';', ':', '.', '?', '!', '==', '!=', '>', 'eof', '{', '='}


class Parser:
    def __init__(self, text):
        self.text = text
        self.toks = tokenize(text)
        self.i = 0
        self.errors = []
        self.no_trailing = False

    # ------------------------------------------------------------------ helpers
    @property
    def tok(self):
        return self.toks[self.i]

    def peek(self, k=1):
        j = min(self.i + k, len(self.toks) - 1)
        return self.toks[j]

    @property
    def last_end(self):
        return self.toks[self.i - 1].end if self.i else 0

    def advance(self):
        t = self.toks[self.i]
        if t.kind != 'eof':
            self.i += 1
        return t

    def at(self, text, kind=None):
        t = self.tok
        return t.text == text and (kind is None or t.kind == kind) and t.kind not in ('string', 'eof')

    def at_punct(self, c):
        t = self.tok
        return t.kind == 'punct' and t.text == c

    def accept(self, text):
        if self.at(text):
            return self.advance()
        return None

    def split_token(self, n):
        """Split the current operator token after n characters."""
        t = self.tok
        head = Token('op', t.text[:n], t.start, t.start + n, t.nl_before, t.space_before, False)
        rest = Token('op', t.text[n:], t.start + n, t.end, False, False, t.space_after)
        self.toks[self.i] = head
        self.toks.insert(self.i + 1, rest)

    def expect(self, text):
        if self.at(text):
            return self.advance()
        if self.tok.kind == 'op' and len(self.tok.text) > len(text) and self.tok.text.startswith(text) and text in ('>', '?', '!', '<'):
            self.split_token(len(text))
            return self.advance()
        # split '>>' style tokens when closing generic lists
        if text == '>' and self.tok.kind == 'op' and self.tok.text.startswith('>'):
            t = self.tok
            rest = Token('op', t.text[1:], t.start + 1, t.end, False, False, t.space_after)
            self.toks[self.i] = Token('op', '>', t.start, t.start + 1, t.nl_before, t.space_before, False)
            self.toks.insert(self.i + 1, rest)
            return self.advance()
        raise ParseError(f'Expected {text!r}, found {self.tok.text or self.tok.kind!r}', self.tok.start)

    def is_ident(self, t=None):
        t = t or self.tok
        return t.kind == 'ident'

    def ident_like(self, t=None):
        t = t or self.tok
        return t.kind in ('ident', 'keyword')

    def skip_balanced(self):
        """Skip one token, or a whole bracketed group if at an opener."""
        pairs = {'(': ')', '[': ']', '{': '}'}
        t = self.tok
        if t.kind == 'punct' and t.text in pairs:
            stack = [pairs[t.text]]
            self.advance()
            while stack and self.tok.kind != 'eof':
                t = self.tok
                if t.kind == 'punct' and t.text in pairs:
                    stack.append(pairs[t.text])
                elif t.kind == 'punct' and t.text in ')]}':
                    if t.text == stack[-1]:
                        stack.pop()
                    else:
                        raise ParseError('Unbalanced brackets', t.start)
                self.advance()
            if stack:
                raise ParseError('Unterminated bracket', self.tok.start)
        else:
            self.advance()

    def skip_until(self, stop, stop_at_newline=False):
        """Skip balanced tokens until one satisfying stop(token) at depth 0."""
        first = True
        while self.tok.kind != 'eof' and not stop(self.tok):
            if stop_at_newline and self.tok.nl_before and not first:
                break
            if self.tok.kind == 'punct' and self.tok.text in ')]}':
                break
            self.skip_balanced()
            first = False

    def text_between(self, a, b):
        return self.text[a:b]

    # -------------------------------------------------------------- recovery
    def recover(self, err, closing='}'):
        self.errors.append((err.pos, str(err)))
        start_i = self.i
        depth = 0
        pairs = {'(': 1, '[': 1, '{': 1, ')': -1, ']': -1, '}': -1}
        while self.tok.kind != 'eof':
            t = self.tok
            if depth == 0 and self.i > start_i and t.nl_before:
                return
            if t.kind == 'punct' and t.text in pairs:
                d = pairs[t.text]
                if d < 0 and depth == 0:
                    return
                depth += d
            self.advance()

    # -------------------------------------------------------------- top level
    def parse_file(self):
        items = self.parse_statements(top=True)
        while self.tok.kind != 'eof':
            self.errors.append((self.tok.start, f'Unexpected {self.tok.text!r}'))
            self.advance()
            items += self.parse_statements(top=True)
        return items

    def parse_statements(self, top=False):
        items = []
        while True:
            t = self.tok
            if t.kind == 'eof' or (t.kind == 'punct' and t.text == '}'):
                return items
            if t.kind == 'punct' and t.text == ';':
                self.advance(); continue
            if t.kind == 'pound' and t.text in ('#elseif', '#else', '#endif'):
                return items
            if t.kind == 'pound' and t.text == '#if' and not top and self._ifconfig_wraps_cases():
                return items
            if t.kind == 'keyword' and t.text in ('case', 'default') and not top:
                return items
            if t.kind == 'attr' and t.text == '@unknown':
                return items
            start_i = self.i
            try:
                st = self.parse_statement()
                if st is not None:
                    items.append(st)
                nt = self.tok
                if not (nt.kind == 'eof' or nt.nl_before or (nt.kind == 'punct' and nt.text in ';}')
                        or (nt.kind == 'pound' and nt.text in ('#elseif', '#else', '#endif'))):
                    # Swift rejects this; record it, but keep parsing so a half-typed line still previews
                    self.errors.append((nt.start, "Consecutive statements on a line must be separated by ';'"))
            except ParseError as e:
                self.recover(e)
                if self.i == start_i:
                    self.advance()

    def parse_statement(self):
        t = self.tok
        if t.kind == 'pound' and t.text == '#if':
            return self.parse_ifconfig(self.parse_statements)
        if self.starts_decl():
            return self.parse_decl()
        if t.kind == 'keyword':
            k = t.text
            if k == 'if':
                return self.parse_if()
            if k == 'guard':
                return self.parse_guard()
            if k == 'switch':
                return self.parse_switch()
            if k == 'for':
                return self.parse_for()
            if k == 'while':
                return self.parse_while()
            if k == 'repeat':
                return self.parse_repeat()
            if k == 'do':
                return self.parse_do()
            if k == 'defer':
                s = self.advance().start
                body = self.parse_block()
                return Node('defer', s, self.last_end, body=body)
            if k == 'return':
                s = self.advance().start
                expr = None
                if not self.ends_statement():
                    expr = self.parse_expr()
                return Node('return', s, self.last_end, expr=expr)
            if k == 'throw':
                s = self.advance().start
                expr = self.parse_expr()
                return Node('throw', s, self.last_end, expr=expr)
            if k in ('break', 'continue', 'fallthrough') and False:
                pass
            if k in ('break', 'continue', 'fallthrough'):
                s = self.advance().start
                label = None
                if k != 'fallthrough' and self.is_ident() and not self.tok.nl_before:
                    label = self.advance().text
                return Node(k, s, self.last_end, label=label)
        if t.kind == 'ident' and t.text == 'yield' and not self.peek().nl_before and self.peek().kind not in ('punct',) or (
                t.text == 'yield' and self.peek().text in ('(',) and self.peek().space_before):
            s = self.advance().start
            expr = self.parse_expr()
            return Node('yield', s, self.last_end, expr=expr)
        # labelled statement: name: for/while/repeat/if/switch/do
        if t.kind == 'ident' and self.peek().text == ':' and self.peek(2).text in ('for', 'while', 'repeat', 'if', 'switch', 'do'):
            self.advance(); self.advance()
            return self.parse_statement()
        e = self.parse_expr()
        return Node('expr_stmt', e.start, e.end, expr=e)

    def ends_statement(self):
        t = self.tok
        return t.kind == 'eof' or t.nl_before or (t.kind == 'punct' and t.text in ';}')

    # ------------------------------------------------------------- #if blocks
    def parse_ifconfig(self, item_parser):
        s = self.tok.start
        clauses = []
        while True:
            t = self.advance()               # #if / #elseif / #else
            cond = ''
            if t.text in ('#if', '#elseif'):
                cs = self.tok.start
                while self.tok.kind != 'eof' and not (self.tok.nl_before and self.i and self.toks[self.i - 1].start >= cs):
                    self.skip_balanced()
                cond = self.text[cs:self.last_end]
            items = item_parser()
            clauses.append((t.text, cond, items))
            if self.at('#endif'):
                self.advance(); break
            if not (self.at('#elseif') or self.at('#else')):
                raise ParseError('Unterminated #if', s)
        return Node('ifconfig', s, self.last_end, clauses=clauses)

    # ----------------------------------------------------------- declarations
    def starts_decl(self):
        j = self.i
        toks = self.toks
        while True:
            t = toks[j]
            if t.kind == 'attr':
                j += 1
                while True:
                    if toks[j].kind == 'op' and toks[j].text == '<' and not toks[j].space_before:
                        depth = 0
                        while toks[j].kind != 'eof':
                            if toks[j].text == '<':
                                depth += 1
                            elif toks[j].text.startswith('>'):
                                depth -= len(toks[j].text)
                            j += 1
                            if depth <= 0:
                                break
                        continue
                    if toks[j].kind == 'dot' and not toks[j].space_before:
                        j += 2; continue
                    break
                if toks[j].kind == 'punct' and toks[j].text == '(' and not toks[j].space_before:
                    j = self._skip_group_index(j)
                continue
            if t.kind in ('keyword', 'ident') and t.text in MODIFIERS:
                nxt = toks[j + 1]
                if nxt.kind == 'punct' and nxt.text == '(' and not nxt.space_before:     # private(set)
                    if toks[j + 2].text not in ('set', 'unsafe', 'safe') or toks[j + 3].text != ')':
                        return False
                    j = self._skip_group_index(j + 1)
                    continue
                if nxt.kind in ('keyword', 'ident', 'attr'):
                    if t.text == 'class' and nxt.kind == 'ident' and nxt.text not in MODIFIERS and nxt.text not in CONTEXT_DECL:
                        return True              # `class Foo`
                    j += 1
                    continue
                return t.kind == 'keyword' and t.text in DECL_KEYWORDS
            if t.kind == 'keyword' and t.text in DECL_KEYWORDS:
                return True
            if t.kind == 'keyword' and t.text == 'case':
                return j > self.i
            if t.kind == 'ident' and t.text in CONTEXT_DECL and toks[j + 1].kind == 'ident':
                return True
            if t.kind == 'ident' and t.text == 'indirect' and toks[j + 1].text in ('case', 'enum'):
                return True
            return False

    def _skip_group_index(self, j):
        depth = 0
        while j < len(self.toks) - 1:
            t = self.toks[j]
            if t.kind == 'punct' and t.text in '([{':
                depth += 1
            elif t.kind == 'punct' and t.text in ')]}':
                depth -= 1
                if depth == 0:
                    return j + 1
            j += 1
        return j

    def parse_attributes(self):
        attrs = []
        while self.tok.kind == 'attr':
            t = self.advance()
            name = t.text
            args = ''
            while True:
                if self.at('<') and not self.tok.space_before:
                    a = self.tok.start
                    self._generic_args()
                    name += self.text[a:self.last_end]; continue
                if self.tok.kind == 'dot' and not self.tok.space_before:
                    self.advance(); name += '.' + self.advance().text; continue
                break
            if self.at_punct('(') and not self.tok.space_before:
                a = self.tok.start
                self.skip_balanced()
                args = self.text[a:self.last_end]
            attrs.append(name + args)
        return attrs

    def parse_modifiers(self):
        mods = []
        while True:
            t = self.tok
            if t.kind == 'attr':
                mods += self.parse_attributes(); continue
            if t.text in MODIFIERS and t.kind in ('keyword', 'ident'):
                nxt = self.peek()
                if t.text == 'class' and nxt.kind == 'ident' and nxt.text not in MODIFIERS:
                    return mods
                if nxt.kind == 'punct' and nxt.text == '(' and not nxt.space_before:
                    a = t.start
                    self.advance(); self.skip_balanced()
                    mods.append(self.text[a:self.last_end]); continue
                if nxt.kind in ('keyword', 'ident', 'attr'):
                    mods.append(self.advance().text); continue
            return mods

    def parse_decl(self):
        s = self.tok.start
        attrs_mods = self.parse_modifiers()
        attrs = [m for m in attrs_mods if m.startswith('@')]
        mods = [m for m in attrs_mods if not m.startswith('@')]
        t = self.tok
        k = t.text
        if k in ('struct', 'class', 'enum', 'protocol', 'extension', 'actor'):
            return self.parse_type_decl(s, attrs, mods)
        if k in ('var', 'let'):
            return self.parse_var(s, attrs, mods)
        if k == 'func':
            return self.parse_func(s, attrs, mods)
        if k == 'init':
            return self.parse_init(s, attrs, mods)
        if k == 'deinit':
            self.advance()
            body = self.parse_block()
            return Node('deinit', s, self.last_end, body=body, attrs=attrs, mods=mods)
        if k == 'subscript':
            self.advance()
            if self.at('<'):
                self.parse_generic_params()
            params = self.parse_params()
            ret = None
            if self.accept('->'):
                ret = self.parse_type()
            self.parse_where_clause()
            accessors, body = (self.parse_accessor_block() if self.at_punct('{') else ({}, None))
            return Node('subscript', s, self.last_end, params=params, ret=ret, accessors=accessors, body=body, attrs=attrs, mods=mods)
        if k == 'typealias':
            self.advance()
            name = self.advance().text
            if self.at('<'):
                self.parse_generic_params()
            self.expect('=')
            ty = self.parse_type()
            return Node('typealias', s, self.last_end, name=name, type=ty, attrs=attrs, mods=mods)
        if k == 'case':
            return self.parse_enum_case(s, attrs, mods)
        if k in ('import', 'associatedtype', 'operator', 'macro'):
            self.advance()
            self.skip_until(lambda t: False, stop_at_newline=True)
            return Node(k, s, self.last_end, text=self.text[s:self.last_end], attrs=attrs, mods=mods)
        if k == 'precedencegroup':
            self.advance(); self.advance()
            self.skip_balanced()
            return Node(k, s, self.last_end)
        raise ParseError(f'Unknown declaration {k!r}', t.start)

    def parse_generic_params(self):
        a = self.tok.start
        self.expect('<')
        depth = 1
        while depth and self.tok.kind != 'eof':
            if self.at('<'):
                depth += 1
            elif self.tok.kind == 'op' and self.tok.text.startswith('>'):
                if self.tok.text != '>':
                    self.expect('>')
                    depth -= 1
                    continue
                depth -= 1
            self.skip_balanced()
        return self.text[a:self.last_end]

    def parse_where_clause(self):
        if self.at('where'):
            a = self.advance().start
            self.skip_until(lambda t: t.kind == 'punct' and t.text == '{')
            return self.text[a:self.last_end]
        return ''

    def parse_type_decl(self, s, attrs, mods):
        kw = self.advance().text
        if kw == 'extension':
            name = self.parse_type()
        else:
            name = self.advance().text
        generics = self.parse_generic_params() if self.at('<') else ''
        inherits = []
        if self.accept(':'):
            while True:
                inherits.append(self.parse_type())
                if not self.accept(','):
                    break
        where = self.parse_where_clause()
        self.expect('{')
        members = self.parse_members()
        self.expect('}')
        return Node('type', s, self.last_end, keyword=kw, name=name, generics=generics, inherits=inherits,
                    where=where, members=members, attrs=attrs, mods=mods)

    def parse_members(self):
        members = []
        while True:
            t = self.tok
            if t.kind == 'eof' or self.at_punct('}'):
                return members
            if t.kind == 'pound' and t.text in ('#elseif', '#else', '#endif'):
                return members
            if self.at_punct(';'):
                self.advance(); continue
            start_i = self.i
            try:
                if t.kind == 'pound' and t.text == '#if':
                    members.append(self.parse_ifconfig(self.parse_members))
                elif self.starts_decl() or t.text == 'case' or (t.text == 'indirect' and self.peek().text == 'case'):
                    members.append(self.parse_decl())
                elif t.kind == 'pound':
                    e = self.parse_expr()
                    members.append(Node('expr_stmt', e.start, e.end, expr=e))
                else:
                    raise ParseError(f'Unexpected {t.text!r} in type body', t.start)
            except ParseError as e:
                self.recover(e)
                if self.i == start_i:
                    self.advance()

    def parse_enum_case(self, s, attrs, mods):
        self.advance()
        names = []
        while True:
            if not self.ident_like():
                raise ParseError('Expected case name', self.tok.start)
            names.append(self.advance().text)
            if self.at_punct('(') :
                self.skip_balanced()
            if self.accept('='):
                self.parse_expr()
            if not self.accept(','):
                break
        return Node('enum_case', s, self.last_end, names=names, attrs=attrs, mods=mods)

    def parse_var(self, s, attrs, mods):
        kw = self.advance().text
        bindings = []
        while True:
            ps = self.tok.start
            if self.at_punct('('):
                self.skip_balanced()
                name = self.text[ps:self.last_end]
            else:
                if not self.ident_like():
                    raise ParseError('Expected variable name', self.tok.start)
                name = self.advance().text
            ty = None
            init = None
            accessors = {}
            getter = None
            if self.accept(':'):
                ty = self.parse_type()
            if self.at('=') and self.tok.kind == 'op':
                self.advance()
                init = self.parse_expr()
            if self.at_punct('{'):
                accessors, getter = self.parse_accessor_block()
            bindings.append(Node('binding', ps, self.last_end, name=name, type=ty, init=init,
                                 accessors=accessors, getter=getter))
            if not self.accept(','):
                break
        return Node('var', s, self.last_end, keyword=kw, bindings=bindings, attrs=attrs, mods=mods)

    def parse_accessor_block(self):
        """Return (accessors{name: body or None}, getter_body) for `{ ... }`."""
        self.expect('{')
        j = self.i
        # look past modifiers/attributes for an accessor keyword
        while self.toks[j].kind == 'attr' or self.toks[j].text in ('mutating', 'nonmutating', '__consuming'):
            j += 1
        if self.toks[j].text in ACCESSOR_NAMES and self.toks[j].kind in ('ident', 'keyword') and (
                self.toks[j + 1].text in ('{', '}', '(', 'async', 'throws', 'get', 'set') or self.toks[j + 1].nl_before
                or self.toks[j + 1].kind == 'attr'):
            accessors = {}
            while not self.at_punct('}') and self.tok.kind != 'eof':
                self.parse_modifiers()
                name = self.advance().text
                if self.at_punct('('):
                    self.skip_balanced()
                while self.tok.text in ('async', 'throws') or (self.at_punct('(') and False):
                    self.advance()
                    if self.at_punct('('):
                        self.skip_balanced()
                accessors[name] = self.parse_block() if self.at_punct('{') else None
                while self.at_punct(';'):
                    self.advance()
            self.expect('}')
            return accessors, accessors.get('get')
        body_start = self.tok.start
        body = self.parse_statements()
        self.expect('}')
        return {'get': body}, body

    def parse_params(self):
        params = []
        self.expect('(')
        while not self.at_punct(')'):
            ps = self.tok.start
            self.parse_attributes()
            names = []
            while self.ident_like() and not self.at(':'):
                names.append(self.advance().text)
            self.expect(':')
            self.parse_attributes()
            while self.tok.text in ('inout', '__owned', '__shared', 'borrowing', 'consuming', 'sending'):
                self.advance()
            ty = self.parse_type()
            self.accept('...')
            default = None
            if self.at('=') and self.tok.kind == 'op':
                self.advance()
                default = self.parse_expr()
            label = names[0] if names else None
            name = names[-1] if names else None
            params.append(Node('param', ps, self.last_end, label=label, name=name, type=ty, default=default))
            if not self.accept(','):
                break
        self.expect(')')
        return params

    def parse_effects(self):
        while self.tok.text in ('async', 'throws', 'rethrows', 'reasync'):
            self.advance()
            if self.at_punct('(') and not self.tok.space_before:   # typed throws
                self.skip_balanced()

    def parse_func(self, s, attrs, mods):
        self.advance()
        t = self.advance()
        name = t.text
        generics = self.parse_generic_params() if self.at('<') else ''
        params = self.parse_params()
        self.parse_effects()
        ret = None
        if self.accept('->'):
            ret = self.parse_type()
        self.parse_where_clause()
        body = self.parse_block() if self.at_punct('{') else None
        return Node('func', s, self.last_end, name=name, generics=generics, params=params, ret=ret,
                    body=body, attrs=attrs, mods=mods)

    def parse_init(self, s, attrs, mods):
        self.advance()
        if self.tok.kind == 'op' and self.tok.text in ('?', '!') and not self.tok.space_before:
            self.advance()
        if self.at('<'):
            self.parse_generic_params()
        params = self.parse_params()
        self.parse_effects()
        self.parse_where_clause()
        body = self.parse_block() if self.at_punct('{') else None
        return Node('init', s, self.last_end, params=params, body=body, attrs=attrs, mods=mods)

    # ------------------------------------------------------------------ types
    def parse_type(self):
        """Parse a type and return its source text."""
        a = self.tok.start
        self._type()
        return self.text[a:self.last_end]

    def _type(self):
        self.parse_attributes()
        while self.tok.text in ('some', 'any', 'inout', 'borrowing', 'consuming', 'sending', 'each', 'repeat') and self.peek().kind in ('ident', 'keyword', 'punct') and not self.peek().nl_before:
            self.advance()
        self._type_primary()
        while True:
            t = self.tok
            if t.kind == 'op' and t.text[0] in '?!' and not t.space_before:
                if len(t.text) > 1:
                    self.split_token(1)
                self.advance(); continue
            if t.kind == 'dot' and (not t.space_before or (t.nl_before and not t.space_after)):
                self.advance(); self.advance()
                if self.at('<') and not self.tok.space_before:
                    self._generic_args()
                continue
            if t.kind == 'op' and t.text == '&':
                self.advance(); self._type(); continue
            if t.kind == 'op' and t.text == '...' and not t.space_before:
                self.advance(); continue
            if t.text in ('async', 'throws', 'rethrows') and self._looks_function_tail():
                self.parse_effects()
                continue
            if t.kind == 'op' and t.text == '->':
                self.advance(); self._type(); continue
            break

    def _looks_function_tail(self):
        j = self.i
        while self.toks[j].text in ('async', 'throws', 'rethrows'):
            j += 1
            if self.toks[j].text == '(' and not self.toks[j].space_before:
                j = self._skip_group_index(j)
        return self.toks[j].text == '->'

    def _type_primary(self):
        t = self.tok
        if self.at_punct('(') or self.at_punct('['):
            self.skip_balanced(); return
        if t.kind in ('ident', 'keyword'):
            self.advance()
            if self.at('<') and not self.tok.space_before:
                self._generic_args()
            return
        raise ParseError(f'Expected type, found {t.text!r}', t.start)

    def _generic_args(self):
        self.expect('<')
        while not (self.tok.kind == 'op' and self.tok.text.startswith('>')):
            if self.tok.kind == 'eof':
                raise ParseError('Unterminated generic arguments', self.tok.start)
            if self.tok.kind == 'number' or (self.tok.kind == 'op' and self.tok.text == '-'):
                self.advance()        # value generics
            else:
                self._type()
            if not self.accept(','):
                break
        self.expect('>')

    # ------------------------------------------------------------- statements
    def parse_block(self):
        s = self.expect('{').start
        saved = self.no_trailing
        self.no_trailing = False
        body = self.parse_statements()
        self.no_trailing = saved
        self.expect('}')
        return Node('block', s, self.last_end, body=body)

    def parse_conditions(self):
        conds = []
        saved = self.no_trailing
        self.no_trailing = True
        try:
            while True:
                cs = self.tok.start
                if self.tok.text in ('let', 'var') and self.tok.kind == 'keyword':
                    kw = self.advance().text
                    while True:
                        ps = self.tok.start
                        if self.at_punct('('):
                            self.skip_balanced()
                        else:
                            self.advance()
                        pattern = self.text[ps:self.last_end]
                        if self.accept(':'):
                            self.parse_type()
                        expr = None
                        if self.at('=') and self.tok.kind == 'op':
                            self.advance()
                            expr = self.parse_expr()
                        conds.append(Node('bind_cond', cs, self.last_end, keyword=kw, pattern=pattern, expr=expr))
                        if self.at_punct(',') and self.peek().kind == 'ident' and self.peek(2).text == '=' and self.peek(2).kind == 'op':
                            self.advance(); cs = self.tok.start
                            continue
                        break
                elif self.at('case'):
                    self.advance()
                    ps = self.tok.start
                    self.skip_until(lambda t: t.kind == 'op' and t.text == '=')
                    pattern = self.text[ps:self.last_end]
                    self.expect('=')
                    expr = self.parse_expr()
                    conds.append(Node('case_cond', cs, self.last_end, pattern=pattern, expr=expr))
                elif self.tok.kind == 'pound' and self.tok.text in ('#available', '#unavailable'):
                    self.advance(); self.skip_balanced()
                    conds.append(Node('available', cs, self.last_end, text=self.text[cs:self.last_end]))
                else:
                    e = self.parse_expr()
                    conds.append(Node('expr_cond', e.start, e.end, expr=e))
                if not self.accept(','):
                    break
        finally:
            self.no_trailing = saved
        return conds

    def parse_if(self):
        s = self.expect('if').start
        conds = self.parse_conditions()
        then = self.parse_block()
        orelse = None
        if self.at('else'):
            self.advance()
            orelse = self.parse_if() if self.at('if') else self.parse_block()
        return Node('if', s, self.last_end, conds=conds, then=then, orelse=orelse)

    def parse_guard(self):
        s = self.expect('guard').start
        conds = self.parse_conditions()
        self.expect('else')
        body = self.parse_block()
        return Node('guard', s, self.last_end, conds=conds, body=body)

    def parse_switch(self):
        s = self.expect('switch').start
        saved = self.no_trailing
        self.no_trailing = True
        try:
            subject = self.parse_expr()
        finally:
            self.no_trailing = saved
        self.expect('{')
        cases = self.parse_cases()
        self.expect('}')
        return Node('switch', s, self.last_end, subject=subject, cases=cases)

    def parse_cases(self):
        cases = []
        while not self.at_punct('}') and self.tok.kind != 'eof':
            if self.tok.kind == 'pound' and self.tok.text in ('#elseif', '#else', '#endif'):
                return cases
            if self.at('#if'):
                cases.append(self.parse_ifconfig(self.parse_cases)); continue
            cs = self.tok.start
            self.parse_attributes()                 # @unknown
            if self.accept('default'):
                patterns = None
            elif self.accept('case'):
                ps = self.tok.start
                self.skip_until(lambda t: t.kind == 'punct' and t.text == ':')
                patterns = self.text[ps:self.last_end]
            else:
                raise ParseError(f'Expected case, found {self.tok.text!r}', self.tok.start)
            self.expect(':')
            body = self.parse_statements()
            cases.append(Node('case', cs, self.last_end, patterns=patterns, body=body))
        return cases

    def parse_for(self):
        s = self.expect('for').start
        self.accept('try'); self.accept('await')
        ps = self.tok.start
        self.skip_until(lambda t: t.kind == 'keyword' and t.text == 'in')
        pattern = self.text[ps:self.last_end]
        self.expect('in')
        saved = self.no_trailing
        self.no_trailing = True
        try:
            seq = self.parse_expr()
            where = self.parse_expr() if self.accept('where') else None
        finally:
            self.no_trailing = saved
        body = self.parse_block()
        return Node('for', s, self.last_end, pattern=pattern, seq=seq, where=where, body=body)

    def parse_while(self):
        s = self.expect('while').start
        conds = self.parse_conditions()
        body = self.parse_block()
        return Node('while', s, self.last_end, conds=conds, body=body)

    def parse_repeat(self):
        s = self.expect('repeat').start
        body = self.parse_block()
        self.expect('while')
        cond = self.parse_expr()
        return Node('repeat', s, self.last_end, body=body, cond=cond)

    def parse_do(self):
        s = self.expect('do').start
        if self.at('throws'):
            self.parse_effects()
        body = self.parse_block()
        catches = []
        while self.at('catch'):
            cs = self.advance().start
            self.skip_until(lambda t: t.kind == 'punct' and t.text == '{')
            catches.append(self.parse_block())
        return Node('do', s, self.last_end, body=body, catches=catches)

    # ------------------------------------------------------------ expressions
    def parse_expr(self):
        return self.parse_binary(0)

    def binary_op(self):
        """Return the binary operator text at the current token, or None."""
        t = self.tok
        if t.kind == 'keyword' and t.text in ('as', 'is'):
            return t.text
        if t.kind == 'op':
            if t.text == '->':
                return '->'
            if t.text == '?' and t.space_before:
                return '?'
            if t.space_before == t.space_after or (t.nl_before and t.space_after):
                return t.text
        return None

    def parse_binary(self, min_prec):
        lhs = self.parse_unary()
        while True:
            op = self.binary_op()
            if op is None:
                return lhs
            prec = PRECEDENCE.get(op, DEFAULT_PREC)
            if prec < min_prec:
                return lhs
            optok = self.advance()
            if op == '->':
                ty = self.parse_type()
                lhs = Node('functype', lhs.start, self.last_end, params=lhs, ret=ty)
                continue
            if op in ('...', '..<') and (self.tok.kind == 'punct' and self.tok.text in ')]},' or self.tok.nl_before):
                lhs = Node('postfix', lhs.start, self.last_end, op=op, expr=lhs)
                continue
            if op == '?':
                a = self.parse_binary(0)
                self.expect(':')
                b = self.parse_binary(PRECEDENCE['?'])
                lhs = Node('ternary', lhs.start, self.last_end, cond=lhs, a=a, b=b)
                continue
            if op in ('as', 'is'):
                if self.tok.kind == 'op' and self.tok.text in ('?', '!') and not self.tok.space_before:
                    op += self.advance().text
                ty = self.parse_type()
                lhs = Node('cast', lhs.start, self.last_end, op=op, expr=lhs, type=ty)
                continue
            next_min = prec if op in RIGHT_ASSOC else prec + 0.01
            rhs = self.parse_binary(next_min)
            lhs = Node('binary', lhs.start, rhs.end, op=op, lhs=lhs, rhs=rhs)

    def parse_unary(self):
        t = self.tok
        if t.kind == 'keyword' and t.text == 'try':
            self.advance()
            if self.tok.kind == 'op' and self.tok.text in ('?', '!') and not self.tok.space_before:
                self.advance()
            e = self.parse_unary()
            return Node('try', t.start, e.end, expr=e)
        nx = self.peek()
        if t.kind == 'ident' and t.text in ('consume', 'copy', 'unsafe') and nx.kind != 'ident':
            pass
        elif t.kind == 'ident' and t.text in ('await', 'consume', 'copy', 'unsafe') and not nx.nl_before and nx.space_before and \
                nx.kind != 'eof' and not (nx.kind == 'punct' and nx.text in ')]},:;') and \
                not (nx.kind == 'op' and nx.space_after) and not (nx.kind == 'dot' and nx.space_after):
            self.advance()
            e = self.parse_unary()
            return Node('await', t.start, e.end, expr=e)
        if t.kind == 'op' and not t.space_after and t.text not in ('->',):
            self.advance()
            e = self.parse_unary()
            return Node('prefix', t.start, e.end, op=t.text, expr=e)
        if t.kind == 'punct' and t.text == '&':
            self.advance()
            e = self.parse_unary()
            return Node('prefix', t.start, e.end, op='&', expr=e)
        e = self.parse_primary()
        return self.parse_postfix(e)

    def parse_primary(self):
        t = self.tok
        k = t.kind
        if k == 'string':
            self.advance()
            return Node('string', t.start, t.end, value=t.text, parts=t.parts)
        if k == 'number':
            self.advance()
            return Node('number', t.start, t.end, value=t.text)
        if k == 'keyword':
            if t.text in ('true', 'false'):
                self.advance(); return Node('bool', t.start, t.end, value=t.text == 'true')
            if t.text == 'nil':
                self.advance(); return Node('nil', t.start, t.end)
            if t.text in ('self', 'Self', 'super', 'init'):
                self.advance(); return Node('name', t.start, t.end, name=t.text)
            if t.text == 'if':
                return self.parse_if()
            if t.text == 'switch':
                return self.parse_switch()
            if t.text in ('let', 'var'):       # patterns inside case/catch handled by skip; this is `let x` in tuple pattern
                self.advance()
                e = self.parse_primary()
                return Node('binding_pattern', t.start, e.end, expr=e)
            if t.text in ('throws', 'in', 'is', 'as'):
                raise ParseError(f'Unexpected {t.text!r}', t.start)
            if t.text == 'repeat':          # parameter pack expansion
                self.advance(); e = self.parse_unary(); return e
        if k == 'ident' and t.text in ('any', 'some') and self.peek().kind == 'ident' and not self.peek().nl_before:
            ty = self.parse_type()
            return Node('type', t.start, self.last_end, text=ty)
        if k == 'ident' or (k == 'keyword' and t.text in ('Any', 'Type', 'Protocol')):
            self.advance()
            node = Node('name', t.start, t.end, name=t.text)
            if self.at('<') and not self.tok.space_before:
                save = self.i
                try:
                    a = self.tok.start
                    self._generic_args()
                    nt = self.tok
                    if nt.text in GENERIC_FOLLOW or nt.nl_before or nt.kind == 'eof':
                        node = Node('generic', t.start, self.last_end, name=t.text,
                                    args=self.text[a + 1:self.last_end - 1])
                    else:
                        self.i = save
                except ParseError:
                    self.i = save
            return node
        if k == 'dot':
            self.advance()
            nt = self.advance()
            if nt.kind not in ('ident', 'keyword', 'number'):
                raise ParseError('Expected member name', nt.start)
            return Node('implicit_member', t.start, nt.end, name=nt.text)
        if k == 'punct':
            c = t.text
            if c == '(':
                return self.parse_tuple()
            if c == '[':
                return self.parse_collection()
            if c == '{':
                return self.parse_closure()
            if c == '\\':
                return self.parse_keypath()
        if k == 'pound':
            self.advance()
            if t.text in ('#available', '#unavailable') and self.at_punct('('):
                self.skip_balanced()
            if self.at('<') and not self.tok.space_before:
                self._generic_args()
            return Node('pound', t.start, self.last_end, name=t.text)
        if k == 'attr':          # attribute on closure expression: @MainActor { }
            self.parse_attributes()
            return self.parse_primary()
        if k == 'op' and t.text in ('...', '..<'):
            self.advance(); return Node('name', t.start, t.end, name=t.text)
        if k == 'op' and t.text in ('<', '>', '==', '+', '-', '*', '/', '<=', '>=', '!=', '&&', '||'):
            # operator reference such as `sorted(by: <)`
            self.advance(); return Node('name', t.start, t.end, name=t.text)
        raise ParseError(f'Unexpected {t.text or t.kind!r}', t.start)

    def parse_args(self, close):
        """Parse a comma separated list of (label, expr) up to `close`."""
        args = []
        if close == ')' and self._compound_name_ahead():
            a = self.tok.start
            while not self.at_punct(')'):
                self.advance()
            self.advance()
            return [Node('arg', a, self.last_end - 1, label=None, expr=Node('compound', a, self.last_end - 1, text=self.text[a:self.last_end - 1]))]
        saved = self.no_trailing
        self.no_trailing = False
        try:
            while not self.at_punct(close):
                a = self.tok.start
                label = None
                if (self.ident_like() and self.peek().text == ':' and self.peek().kind == 'punct'
                        and not (self.peek().space_before and self.peek().space_after and close == ']')):
                    label = self.advance().text
                    self.advance()
                    if self.at_punct(',') or self.at_punct(close):      # #selector(foo(_:)) style
                        args.append(Node('arg', a, self.last_end, label=label, expr=None))
                        if not self.accept(','):
                            break
                        continue
                if self.tok.kind == 'op' and self.peek().text in (',', close) and self.peek().kind == 'punct':
                    t = self.advance()
                    expr = Node('name', t.start, t.end, name=t.text)
                else:
                    expr = self.parse_expr()
                args.append(Node('arg', a, self.last_end, label=label, expr=expr))
                if not self.accept(','):
                    break
            self.expect(close)
        finally:
            self.no_trailing = saved
        return args

    def _compound_name_ahead(self):
        j = self.i
        seen = False
        while True:
            t, c = self.toks[j], self.toks[j + 1]
            if t.kind in ('ident', 'keyword') and c.kind == 'punct' and c.text == ':' and not c.space_before and not c.space_after:
                seen = True; j += 2; continue
            if t.kind in ('ident', 'keyword') and c.kind == 'punct' and c.text == ':' and not c.space_before and self.toks[j + 2].text == ')':
                return True
            return seen and t.kind == 'punct' and t.text == ')'

    def parse_tuple(self):
        s = self.expect('(').start
        args = self.parse_args(')')
        if len(args) == 1 and args[0].label is None:
            return Node('paren', s, self.last_end, expr=args[0].expr)
        return Node('tuple', s, self.last_end, elements=args)

    def parse_collection(self):
        s = self.expect('[').start
        saved = self.no_trailing
        self.no_trailing = False
        try:
            if self.at_punct(':'):
                self.advance(); self.expect(']')
                return Node('dict', s, self.last_end, pairs=[])
            items = []
            pairs = []
            while not self.at_punct(']'):
                e = self.parse_expr()
                if self.at_punct(':'):
                    self.advance()
                    v = self.parse_expr()
                    pairs.append((e, v))
                else:
                    items.append(e)
                if not self.accept(','):
                    break
            self.expect(']')
        finally:
            self.no_trailing = saved
        if pairs:
            return Node('dict', s, self.last_end, pairs=pairs)
        return Node('array', s, self.last_end, elements=items)

    def parse_keypath(self):
        s = self.advance().start
        while True:
            t = self.tok
            if t.space_before and self.i and self.toks[self.i - 1].start != s:
                break
            if t.kind in ('ident', 'keyword') and (self.toks[self.i - 1].text in ('\\', '.')):
                self.advance(); continue
            if t.kind == 'dot':
                self.advance(); continue
            if t.kind == 'op' and t.text in ('?', '!', '?.') and not t.space_before:
                self.advance(); continue
            if t.kind == 'punct' and t.text == '[' and not t.space_before:
                self.skip_balanced(); continue
            if t.kind == 'number' and self.toks[self.i - 1].kind == 'dot':
                self.advance(); continue
            break
        return Node('keypath', s, self.last_end, text=self.text[s:self.last_end])

    def closure_header(self):
        """If the closure body starts with a signature ending in `in`, consume it."""
        save = self.i
        try:
            self.parse_attributes()
            if self.at_punct('['):
                self.skip_balanced()
            params = []
            if self.at_punct('('):
                a = self.i
                self.skip_balanced()
                inner = [t for t in self.toks[a + 1:self.i - 1]]
                params = _param_names(inner)
            else:
                while self.ident_like() and self.tok.text not in ('in',) and self.tok.kind == 'ident':
                    params.append(self.advance().text)
                    if not self.accept(','):
                        break
            while self.tok.text in ('async', 'throws', 'rethrows'):
                self.parse_effects()
            if self.accept('->'):
                self._type()
            if self.at('in') and self.tok.kind == 'keyword':
                self.advance()
                return params, True
        except ParseError:
            pass
        self.i = save
        return [], False

    def parse_closure(self):
        s = self.expect('{').start
        saved = self.no_trailing
        self.no_trailing = False
        try:
            params, has_header = self.closure_header()
            body = self.parse_statements()
            self.expect('}')
        finally:
            self.no_trailing = saved
        return Node('closure', s, self.last_end, params=params, has_header=has_header, body=body)

    def trailing_closure_ok(self):
        t = self.tok
        if not (t.kind == 'punct' and t.text == '{') or self.no_trailing:
            return False
        nxt = self.peek()
        if nxt.text in ('didSet', 'willSet', 'get', 'set') and (self.peek(2).text == '{' or self.peek(2).nl_before):
            return False
        return True

    def parse_postfix(self, e):
        while True:
            t = self.tok
            k = t.kind
            if k == 'punct' and t.text == '(' and not t.nl_before:
                self.advance()
                args = self.parse_args(')')
                e = Node('call', e.start, self.last_end, callee=e, args=args, trailing=[])
                e = self.parse_trailing(e)
                continue
            if self.trailing_closure_ok():
                e = Node('call', e.start, e.end, callee=e, args=[], trailing=[])
                e = self.parse_trailing(e)
                continue
            if k == 'punct' and t.text == '[' and not t.nl_before and not t.space_before:
                self.advance()
                args = self.parse_args(']')
                e = Node('subscript', e.start, self.last_end, base=e, args=args)
                continue
            if k == 'dot' and (not t.space_before or t.nl_before or not t.space_after):
                if not t.space_before or t.nl_before:
                    self.advance()
                    nt = self.advance()
                    if nt.kind not in ('ident', 'keyword', 'number'):
                        raise ParseError('Expected member name', nt.start)
                    e = Node('member', e.start, nt.end, base=e, name=nt.text, name_start=nt.start)
                    if self.at('<') and not self.tok.space_before:
                        save = self.i
                        try:
                            a = self.tok.start
                            self._generic_args()
                            if not (self.tok.text in GENERIC_FOLLOW or self.tok.nl_before):
                                self.i = save
                        except ParseError:
                            self.i = save
                    continue
            if k == 'op' and t.text in ('?', '!') and not t.space_before:
                self.advance()
                e = Node('postfix', e.start, self.last_end, op=t.text, expr=e)
                continue
            if k == 'op' and not t.space_before and t.text not in ('=', '->', '<') and (
                    self.peek().nl_before or (self.peek().kind == 'punct' and self.peek().text in ')]},;')):
                self.advance()
                e = Node('postfix', e.start, self.last_end, op=t.text, expr=e)
                continue
            if k == 'pound' and t.text == '#if' and self._postfix_ifconfig_ahead():
                e = self.parse_postfix_ifconfig(e)
                continue
            return e

    def _ifconfig_wraps_cases(self):
        j = self.i + 1
        while self.toks[j].kind != 'eof' and not self.toks[j].nl_before:
            j += 1
        t = self.toks[j]
        return (t.kind == 'keyword' and t.text in ('case', 'default')) or t.text == '@unknown'

    def _postfix_ifconfig_ahead(self):
        j = self.i + 1
        while self.toks[j].kind != 'eof' and not self.toks[j].nl_before:
            j += 1
        return self.toks[j].kind == 'dot'

    def parse_postfix_ifconfig(self, base):
        """`#if os(iOS) .modifier() #endif` inside a modifier chain: keep the first clause."""
        self.advance()
        while not self.tok.nl_before:
            self.skip_balanced()
        e = self.parse_postfix(base)
        while not self.at('#endif'):
            if self.tok.kind == 'eof':
                raise ParseError('Unterminated #if', base.start)
            self.skip_balanced()
        self.advance()
        return Node(e.kind, e.start, self.last_end, **{k: v for k, v in e.__dict__.items() if k not in ('kind', 'start', 'end')})

    def parse_trailing(self, call):
        if not self.trailing_closure_ok():
            return call
        c = self.parse_closure()
        call.trailing.append((None, c))
        while self.ident_like() and self.peek().text == ':' and self.peek(2).text == '{' and self.peek(2).kind == 'punct':
            label = self.advance().text
            self.advance()
            c = self.parse_closure()
            call.trailing.append((label, c))
        call.end = self.last_end
        return call


def _param_names(tokens):
    names = []
    depth = 0
    current = []
    for t in tokens + [Token('punct', ',', 0, 0)]:
        if t.kind == 'punct' and t.text in '([{':
            depth += 1
        elif t.kind == 'punct' and t.text in ')]}':
            depth -= 1
        if depth == 0 and t.kind == 'punct' and t.text == ',':
            head = []
            for x in current:
                if x.text == ':':
                    break
                if x.kind in ('ident', 'keyword'):
                    head.append(x.text)
            if head:
                names.append(head[-1])
            current = []
        else:
            current.append(t)
    return names


def parse(text, path=None):
    try:
        p = Parser(text)
    except LexError as e:
        return SourceFile(text, [], [(0, str(e))], path)
    items = p.parse_file()
    return SourceFile(text, items, p.errors, path)
