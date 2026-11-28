import os
import unittest
from pathlib import Path
from swift_parser import parse
from swift_lexer import tokenize


def only(sf):
    assert not sf.errors, sf.errors
    return sf.items


def body_of(src, name='body'):
    sf = parse(src)
    assert not sf.errors, sf.errors
    for n in sf.items[0].walk():
        if n.kind == 'binding' and n.name == name:
            return n.getter
    raise AssertionError('no ' + name)


def chain(expr):
    """Return (base, [modifier names]) for a modifier chain."""
    mods = []
    while True:
        if expr.kind == 'call' and expr.callee.kind == 'member':
            mods.append(expr.callee.name); expr = expr.callee.base
        elif expr.kind == 'member':
            mods.append(expr.name); expr = expr.base
        else:
            return expr, mods[::-1]


class Lexer(unittest.TestCase):
    def test_strings(self):
        t = tokenize('"a \\(b + "c") d" #"x"y"# """\n  multi\n  """')
        self.assertEqual([x.kind for x in t[:3]], ['string'] * 3)
        self.assertEqual(t[0].parts[1][0], 'expr')
        self.assertEqual(t[0].parts[1][1], 'b + "c"')
        self.assertEqual(t[1].text, 'x"y')
        self.assertIn('multi', t[2].text)

    def test_raw_quote_is_not_multiline(self):
        t = tokenize('f(#"""#)')
        self.assertEqual(t[2].kind, 'string')
        self.assertEqual(t[2].text, '"')

    def test_comments_nested(self):
        t = tokenize('a /* x /* y */ z */ b // c\nd')
        self.assertEqual([x.text for x in t if x.kind != 'eof'], ['a', 'b', 'd'])
        self.assertTrue(t[2].nl_before)


class Parser(unittest.TestCase):
    def test_modifier_chain_across_lines(self):
        body = body_of('struct A: View { var body: some View {\n Text("Hi")\n  .font(.title)\n  .padding()\n} }')
        self.assertEqual(len(body), 1)
        base, mods = chain(body[0].expr)
        self.assertEqual(base.callee.name, 'Text')
        self.assertEqual(mods, ['font', 'padding'])

    def test_separate_statements(self):
        body = body_of('struct A: View { var body: some View { VStack {\n Text("a")\n Text("b")\n} } }')
        vstack = body[0].expr
        self.assertEqual(len(vstack.trailing[0][1].body), 2)

    def test_labelled_trailing_closures(self):
        body = body_of('struct A: View { var body: some View {\n Button { open(x) } label: { Image(systemName: "a") }\n} }')
        call = body[0].expr
        self.assertEqual([lab for lab, _ in call.trailing], [None, 'label'])

    def test_if_condition_has_no_trailing_closure(self):
        body = body_of('struct A: View { var body: some View {\n if show && !items.isEmpty { List {} } else { EmptyView() }\n} }')
        self.assertEqual(body[0].kind, 'if')
        self.assertEqual(body[0].conds[0].expr.kind, 'binary')
        self.assertIsNotNone(body[0].orelse)

    def test_closure_params(self):
        body = body_of('struct A: View { var body: some View {\n ForEach(items, id: \\.id) { item in Row(item: item) }\n} }')
        closure = body[0].expr.trailing[0][1]
        self.assertEqual(closure.params, ['item'])
        self.assertEqual(body[0].expr.args[1].expr.kind, 'keypath')

    def test_property_wrappers_and_observers(self):
        sf = parse('struct A { @State private var x = 0\n @Published var y = 1 { didSet { save() } }\n @FocusState.Binding var f: Bool\n private(set) var z: Int }')
        members = only(sf)[0].members
        self.assertEqual(members[0].attrs, ['@State'])
        self.assertEqual(members[0].mods, ['private'])
        self.assertIn('didSet', members[1].bindings[0].accessors)
        self.assertEqual(members[1].bindings[0].init.kind, 'number')
        self.assertEqual(members[2].attrs, ['@FocusState.Binding'])

    def test_generics(self):
        sf = parse('func f(_ s: Binding<Store<A, B>?>) -> some View { let x = Set<String>()\n return x }')
        f = only(sf)[0]
        self.assertEqual(f.params[0].type, 'Binding<Store<A, B>?>')
        self.assertEqual(f.body.body[0].bindings[0].init.callee.kind, 'generic')

    def test_ternary_and_casts(self):
        sf = parse('let a = b ? c : d ?? e\nlet x = y as? Int')
        items = only(sf)
        self.assertEqual(items[0].bindings[0].init.kind, 'ternary')
        self.assertEqual(items[1].bindings[0].init.kind, 'cast')

    def test_postfix_ifconfig_in_chain(self):
        body = body_of('struct A: View { var body: some View {\n Text("a")\n #if os(iOS)\n .padding()\n #endif\n .bold()\n} }')
        self.assertEqual(len(body), 1)
        self.assertEqual(chain(body[0].expr)[1], ['padding', 'bold'])

    def test_switch_with_ifconfig_cases(self):
        src = 'func f() { switch x {\n case .a: A()\n #if DEBUG\n case .b: B()\n #endif\n default: C() } }'
        f = only(parse(src))[0]
        cases = f.body.body[0].cases
        self.assertEqual(len(cases), 3)
        self.assertEqual(cases[1].kind, 'ifconfig')

    def test_compound_names_and_selectors(self):
        only(parse('let s = #selector(doc(_:shouldClose:contextInfo:))\nlet m = xs.map(Game.init(id:name:))'))

    def test_exact_offsets(self):
        src = 'struct A: View { var body: some View {\n  Text("x").padding()\n} }'
        stmt = body_of(src)[0]
        self.assertEqual(src[stmt.start:stmt.end], 'Text("x").padding()')

    def test_error_recovery_keeps_following_declarations(self):
        sf = parse('struct A { var x = ) \n var y = 2 }\nstruct B {}')
        self.assertTrue(sf.errors)
        names = [i.name for i in sf.items if i.kind == 'type']
        self.assertEqual(names, ['A', 'B'])
        self.assertEqual(sf.items[0].members[-1].bindings[0].name, 'y')

    def test_consecutive_statements_flagged_but_parsed(self):
        sf = parse('struct A: View { var body: some View { HStack { Text("a") Text("b") } } }')
        self.assertEqual(len(sf.errors), 1)
        hstack = [n for n in sf.items[0].walk() if n.kind == 'call' and getattr(n.callee, 'name', '') == 'HStack'][0]
        self.assertEqual(len(hstack.trailing[0][1].body), 2)

    def test_custom_operators(self):
        only(parse('let a = b <*> c\nlet d = e >=> f\nlet r = s[i...]\nlet t = u[..<3]'))


@unittest.skipUnless(os.environ.get('VXS_CORPUS'), 'set VXS_CORPUS to a folder of Swift projects')
class Corpus(unittest.TestCase):
    def test_no_errors(self):
        failures = []
        for p in Path(os.environ['VXS_CORPUS']).rglob('*.swift'):
            sf = parse(p.read_text(errors='replace'))
            if sf.errors:
                failures.append((str(p), sf.errors[:2]))
        self.assertEqual(failures, [])


if __name__ == '__main__':
    unittest.main()
