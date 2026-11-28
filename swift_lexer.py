"""Swift tokenizer with exact source offsets.

Produces tokens that keep the information the parser needs to apply Swift's
whitespace rules for operators (prefix / postfix / binary) and to decide
where statements end (newline before a token).

String literals keep their interpolation segments so callers can show
"Delete \\(count) items" as text with placeholders, or parse the
interpolated expressions separately.
"""
from dataclasses import dataclass, field

KEYWORDS = set("""
associatedtype class deinit enum extension fileprivate func import init inout internal let
operator private precedencegroup protocol public rethrows static struct subscript typealias var
break case catch continue default defer do else fallthrough for guard if in repeat return throw
switch where while as false is nil self Self super throws true try
""".split())

OP_CHARS = set('/=-+!*%<>&|^~?')
_OP_RANGES = [(0xA1, 0xA7), (0xA9, 0xA9), (0xAB, 0xAC), (0xAE, 0xAE), (0xB0, 0xB1), (0xB6, 0xB6), (0xBB, 0xBB),
              (0xBF, 0xBF), (0xD7, 0xD7), (0xF7, 0xF7), (0x2016, 0x2017), (0x2020, 0x2027), (0x2030, 0x203E),
              (0x2041, 0x2053), (0x2055, 0x205E), (0x2190, 0x23FF), (0x2500, 0x2775), (0x2794, 0x2BFF),
              (0x2E00, 0x2E7F), (0x3001, 0x3003), (0x3008, 0x3020), (0x3030, 0x3030)]


def is_op_char(c):
    if c in OP_CHARS:
        return True
    o = ord(c)
    return o > 127 and any(a <= o <= b for a, b in _OP_RANGES)
PUNCT = set('(){}[],:;@#`\\')


@dataclass
class Token:
    kind: str            # ident, keyword, number, string, op, punct, dot, attr, pound, eof
    text: str
    start: int
    end: int
    nl_before: bool = False
    space_before: bool = False
    space_after: bool = False
    parts: list = field(default_factory=list)   # strings: [('lit', text) | ('expr', src, offset)]

    def __repr__(self):
        return f'{self.kind}:{self.text!r}@{self.start}'


class LexError(ValueError):
    pass


def _is_ident_start(c):
    return c.isalpha() or c == '_' or (ord(c) > 127 and not is_op_char(c))


def _is_ident_char(c):
    return c.isalnum() or c == '_' or ord(c) > 127


def tokenize(src):
    toks = []
    i, n = 0, len(src)
    nl = False
    space = True

    def skip_block_comment(i):
        depth = 0
        while i < n:
            if src.startswith('/*', i):
                depth += 1; i += 2
            elif src.startswith('*/', i):
                depth -= 1; i += 2
                if depth == 0:
                    return i
            else:
                i += 1
        return n

    while i < n:
        c = src[i]
        if c == '\n' or c == '\r':
            nl = True; space = True; i += 1; continue
        if c in ' \t\f\v﻿':
            space = True; i += 1; continue
        if src.startswith('//', i):
            j = src.find('\n', i)
            i = n if j < 0 else j
            space = True
            continue
        if src.startswith('/*', i):
            j = skip_block_comment(i)
            if '\n' in src[i:j]:
                nl = True
            i = j; space = True
            continue
        start = i
        tok = None
        # raw / normal / multiline strings
        if c == '#' and i + 1 < n and src[i + 1] in '#"':
            k = i
            while k < n and src[k] == '#':
                k += 1
            if k < n and src[k] == '"':
                tok, i = _string(src, i, k - i)
        if tok is None and c == '"':
            tok, i = _string(src, i, 0)
        if tok is None:
            if _is_ident_start(c) or (c == '$' and i + 1 < n and (_is_ident_char(src[i + 1]))):
                j = i + 1
                while j < n and _is_ident_char(src[j]):
                    j += 1
                text = src[i:j]
                kind = 'keyword' if text in KEYWORDS else 'ident'
                tok = Token(kind, text, i, j); i = j
            elif c == '`':
                j = src.find('`', i + 1)
                if j < 0:
                    raise LexError(f'Unterminated backtick at {i}')
                tok = Token('ident', src[i + 1:j], i, j + 1); i = j + 1
            elif c.isdigit():
                j = i + 1
                if src.startswith(('0x', '0X'), i):
                    j = i + 2
                    while j < n and (src[j] in '0123456789abcdefABCDEF_.pP' or (src[j] in '+-' and src[j - 1] in 'pP')):
                        j += 1
                elif src.startswith(('0b', '0o'), i):
                    j = i + 2
                    while j < n and (src[j].isalnum() or src[j] == '_'):
                        j += 1
                else:
                    while j < n and (src[j].isdigit() or src[j] == '_'):
                        j += 1
                    if j + 1 < n and src[j] == '.' and src[j + 1].isdigit():
                        j += 1
                        while j < n and (src[j].isdigit() or src[j] == '_'):
                            j += 1
                    if j < n and src[j] in 'eE':
                        k = j + 1
                        if k < n and src[k] in '+-':
                            k += 1
                        if k < n and src[k].isdigit():
                            j = k
                            while j < n and src[j].isdigit():
                                j += 1
                tok = Token('number', src[i:j], i, j); i = j
            elif c == '@':
                j = i + 1
                while j < n and _is_ident_char(src[j]):
                    j += 1
                tok = Token('attr', src[i:j], i, j); i = j
            elif c == '#':
                j = i + 1
                while j < n and _is_ident_char(src[j]):
                    j += 1
                tok = Token('pound', src[i:j], i, j); i = j
            elif c == '.':
                if src.startswith('...', i):
                    tok = Token('op', '...', i, i + 3); i += 3
                elif src.startswith('..<', i):
                    tok = Token('op', '..<', i, i + 3); i += 3
                else:
                    tok = Token('dot', '.', i, i + 1); i += 1
            elif is_op_char(c):
                j = i
                while j < n and is_op_char(src[j]):
                    if src.startswith('//', j) or src.startswith('/*', j):
                        break
                    j += 1
                # trailing dots belong to operators like ..< handled above; also allow '.' inside ops starting with '.'
                text = src[i:j]
                # split leading '?' / '!' postfix runs so `a?.b` and `x!.y` work
                if text in ('?', '!', '?.') or (len(text) > 1 and text[0] in '?!' and not space and text[1:] not in ('=',)):
                    if text[0] in '?!' and not space:
                        j = i + 1; text = src[i:j]
                if text == '->':
                    pass
                elif text.startswith('->') and len(text) > 2:
                    j = i + 2; text = '->'
                tok = Token('op', text, i, j); i = j
            elif c in PUNCT:
                tok = Token('punct', c, i, i + 1); i += 1
            else:
                tok = Token('op', c, i, i + 1); i += 1
        tok.nl_before = nl
        tok.space_before = space
        if toks:
            toks[-1].space_after = space
        toks.append(tok)
        nl = False; space = False
    if toks:
        toks[-1].space_after = True
    toks.append(Token('eof', '', n, n, True, True, True))
    return toks


def _string(src, i, hashes):
    """Lex a (possibly raw, possibly multiline) string starting at i."""
    n = len(src)
    q = i + hashes
    multiline = False
    if src.startswith('"""', q):
        e = src.find('\n', q + 3)
        multiline = src[q + 3:(n if e < 0 else e)].strip() == ''
    open_len = 3 if multiline else 1
    j = q + open_len
    close = ('"""' if multiline else '"') + '#' * hashes
    esc = '\\' + '#' * hashes
    parts = []
    lit = []
    while j < n:
        if src.startswith(close, j):
            if lit:
                parts.append(('lit', ''.join(lit)))
            j += len(close)
            text = ''.join(p[1] for p in parts if p[0] == 'lit')
            return Token('string', text, i, j, parts=parts), j
        if not multiline and src[j] == '\n':
            raise LexError(f'Unterminated string at {i}')
        if src.startswith(esc, j):
            k = j + len(esc)
            if k < n and src[k] == '(':
                if lit:
                    parts.append(('lit', ''.join(lit))); lit = []
                end = _match_interp(src, k)
                parts.append(('expr', src[k + 1:end - 1], k + 1))
                j = end
                continue
            if k < n:
                ch = src[k]
                lit.append({'n': '\n', 't': '\t', '0': '\0', '"': '"', "'": "'", '\\': '\\', 'r': ''}.get(ch, ch))
                if ch == 'u' and k + 1 < n and src[k + 1] == '{':
                    e = src.find('}', k)
                    try:
                        lit[-1] = chr(int(src[k + 2:e], 16))
                    except ValueError:
                        lit[-1] = '?'
                    j = e + 1
                    continue
                j = k + 1
                continue
        lit.append(src[j]); j += 1
    raise LexError(f'Unterminated string at {i}')


def _match_interp(src, k):
    """Return index after the ')' closing an interpolation that opens at k."""
    depth = 0
    j = k
    n = len(src)
    while j < n:
        c = src[j]
        if c == '"':
            hashes = 0
            tok, j = _string(src, j, 0)
            continue
        if c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    raise LexError(f'Unterminated interpolation at {k}')
