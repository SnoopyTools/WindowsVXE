"""The preview's Swift runtime: actions, view models, structs, enums, closures and traces."""
import unittest
from pathlib import Path

import swift_runtime as rt
from preview_controller import PreviewController

FIXTURE = Path(__file__).resolve().parent / 'tests_fixtures' / 'RuntimeApp'


def controller(file, screen):
    c = PreviewController()
    p = FIXTURE / file
    c.set_source(FIXTURE, p, p.read_text(encoding='utf-8'))
    c.set_mode(True)
    c.screen = screen
    c.build()
    return c


def texts(c):
    return [n.text for n in c.tree.walk() if n.kind in ('Text', 'Button')]


def button(c, label):
    return next(n for n in c.tree.walk() if n.kind == 'Button' and n.text.startswith(label))


class RuntimeTests(unittest.TestCase):
    def test_view_model_renders_real_data(self):
        c = controller('TodoApp.swift', 'ContentView')
        t = texts(c)
        self.assertIn('Left: 1', t)                 # computed property on an ObservableObject
        self.assertIn('Everything', t)              # enum computed property via switch self
        self.assertIn('Milk', t)
        self.assertIn('Eggs ✓', t)                  # struct fields in a ForEach row

    def test_tap_runs_methods_and_traces_them(self):
        c = controller('TodoApp.swift', 'ContentView')
        c.activate(button(c, 'Add'))
        c.build()
        self.assertIn('Bread', texts(c))
        self.assertIn('Left: 2', texts(c))
        tr = c.traces[-1]
        titles = [e.title for e in tr.blocks()]
        self.assertEqual(titles[:3], ['Tap: Button “Add”', 'TodoStore.add(_:)', 'TodoStore.log(_:)'])
        self.assertEqual([e.depth for e in tr.blocks()][:3], [0, 1, 2])
        changes = {e.title: e.text for e in tr.state_changes}
        self.assertEqual(changes['ContentView.count'], '0 → 1')
        self.assertEqual(changes['TodoStore.message'], '"" → "added Bread"')
        self.assertIn('log: added Bread', tr.prints)
        self.assertTrue(any(k == 'print' and t == 'log: added Bread' and line == 55 for k, t, p, line in c.console))

    def test_closure_passed_from_parent_and_struct_mutation_in_array(self):
        c = controller('TodoApp.swift', 'ContentView')
        c.activate(button(c, 'Milk'))
        c.build()
        self.assertIn('Milk ✓', texts(c))
        self.assertIn('Left: 0', texts(c))
        self.assertIn('Closure passed in from ContentView', [e.title for e in c.traces[-1].blocks()])

    def test_removeAll_where_filter_and_ternary_enum(self):
        c = controller('TodoApp.swift', 'ContentView')
        c.activate(button(c, 'Clear'))
        c.build()
        self.assertNotIn('Eggs ✓', texts(c))
        self.assertIn('left: Milk', c.traces[-1].prints)        # for … where … with hasPrefix
        c.activate(button(c, 'Filter'))
        c.build()
        self.assertIn('To do', texts(c))

    def test_switch_with_ranges_and_default(self):
        c = controller('TodoApp.swift', 'ContentView')
        key = ('ContentView', 'count')
        c.activate(button(c, 'Switch')); self.assertEqual(c.state[key], 10)
        c.activate(button(c, 'Switch')); self.assertEqual(c.state[key], 0)
        c.state[key] = 3
        c.activate(button(c, 'Switch')); self.assertEqual(c.state[key], 20)

    def test_device_only_code_is_reported_not_guessed(self):
        c = controller('TodoApp.swift', 'ContentView')
        c.activate(button(c, 'Sync'))
        tr = c.traces[-1]
        self.assertTrue(any(e.kind == 'device' and 'network' in e.title for e in tr.entries), tr.entries)
        self.assertTrue(any(e.kind == 'note' and e.title.startswith('Task') for e in tr.entries))

    def test_inspect_only_changes_nothing(self):
        c = controller('TodoApp.swift', 'ContentView')
        before = dict(c.state)
        c.inspect_only = True
        r = c.activate(button(c, 'Add'))
        self.assertEqual(r.kind, 'info')
        self.assertEqual(c.state, before)
        tr = c.traces[-1]
        self.assertTrue(tr.dry_run)
        self.assertTrue(tr.title.startswith('Would run'))
        self.assertTrue(tr.state_changes)           # it still shows what would change

    def test_on_appear_runs_once_when_screen_appears(self):
        c = controller('TodoApp.swift', 'ContentView')
        self.assertEqual(c.traces[0].title, 'Screen appeared: ContentView')
        self.assertIn('appeared 2', c.traces[0].prints)
        c.build()
        self.assertEqual(len(c.traces), 1)

    def test_environment_object_struct_method_defaults_and_loops(self):
        c = controller('Detail.swift', 'DetailView')
        self.assertIn('loaded detail', c.traces[0].prints)    # .task
        self.assertIn('Volume 5', texts(c))
        c.activate(button(c, 'Bump')); c.build()
        self.assertIn('Value 2', texts(c))                     # mutating struct method with default arg
        c.activate(button(c, 'Louder')); c.build()
        self.assertIn('Volume 8', texts(c))
        c.activate(button(c, 'Louder')); c.build()
        self.assertIn('Volume 10', texts(c))                   # min()
        hist = [v for k, v in c.state.items() if k[-1:] == ('history',)]
        self.assertEqual(hist, [{'louder': 2}])                # dict[key, default:] +=
        c.activate(button(c, 'Loop'))
        self.assertEqual(c.state[('DetailView', 'launches')], 6)
        self.assertEqual(c.state[('DetailView', 'log')], ['total 6'])
        r = c.activate(button(c, 'Close'))
        self.assertIn('dismiss', c.traces[-1].events)

    def test_state_panel_rows_and_editing(self):
        c = controller('TodoApp.swift', 'ContentView')
        rows = {label: value for label, value, key in c.state_rows()}
        self.assertEqual(rows['ContentView.draft'], '"Bread"')
        self.assertEqual(rows['TodoStore.filter'], '.all')
        key = next(k for l, v, k in c.state_rows() if l == 'ContentView.draft')
        c.set_state_value(key, '"Jam"')
        c.activate(button(c, 'Add')); c.build()
        self.assertIn('Jam', texts(c))
        key = next(k for l, v, k in c.state_rows() if l == 'ContentView.count')
        c.set_state_value(key, '41')
        self.assertEqual(c.state[key], 41)

    def test_runaway_loops_and_recursion_stop(self):
        from swift_parser import parse
        from view_tree import Project, Resolver
        src = '''import SwiftUI
struct V: View {
    @State var n = 0
    func f() { f() }
    var body: some View {
        Button("Spin") { while true { n += 1 } }
        Button("Rec") { f() }
    }
}'''
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'V.swift'
            p.write_text(src)
            c = PreviewController(); c.set_source(d, p, src); c.set_mode(True); c.screen = 'V'; c.build()
            c.activate(button(c, 'Spin'))
            self.assertTrue(any('Loop stopped' in e.title or 'too many' in e.title for e in c.traces[-1].entries))
            c.activate(button(c, 'Rec'))
            self.assertTrue(any('too many' in e.title for e in c.traces[-1].entries))

    def test_original_fixture_untouched(self):
        before = (FIXTURE / 'TodoApp.swift').read_bytes()
        c = controller('TodoApp.swift', 'ContentView')
        for label in ('Add', 'Clear', 'Filter'):
            c.activate(button(c, label)); c.build()
        self.assertEqual((FIXTURE / 'TodoApp.swift').read_bytes(), before)


class EditKeepsState(unittest.TestCase):
    SRC = '''import SwiftUI
struct Home: View {
    @State private var taps = 0
    var body: some View {
        NavigationStack {
            VStack {
                Button("Tap \\(taps)") { taps += 1 }
                NavigationLink("Open") { Info(count: taps) }
            }
        }
    }
}
struct Info: View {
    let count: Int
    var body: some View { Text("Count is \\(count)") }
}
'''

    def test_edit_rerenders_pushed_screen_and_keeps_state(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'Home.swift'
            p.write_text(self.SRC)
            c = PreviewController(); c.set_source(d, p, self.SRC); c.set_mode(True); c.screen = 'Home'; c.build()
            c.activate(button(c, 'Tap')); c.build()
            c.activate(button(c, 'Tap')); c.build()
            self.assertIn('Tap 2', texts(c))
            link = next(n for n in c.tree.walk() if n.kind == 'NavigationLink')
            self.assertEqual(c.activate(link).kind, 'push')
            c.build()
            self.assertIn('Count is 2', texts(c))
            # edit the pushed screen's code (as typing in the editor does)
            edited = self.SRC.replace('Text("Count is', 'Text("Total:')
            c.set_source(d, p, edited); c.build()
            self.assertIn('Total: 2', texts(c))      # new code, same state, same screen
            c.back(); c.build()
            self.assertIn('Tap 2', texts(c))
            # edit the action and keep clicking
            c.set_source(d, p, edited.replace('taps += 1', 'taps += 10')); c.build()
            c.activate(button(c, 'Tap')); c.build()
            self.assertIn('Tap 12', texts(c))


if __name__ == '__main__':
    unittest.main()
