import tempfile
import unittest
from pathlib import Path

from view_tree import Project, Resolver, run_action
from ios_render import Renderer
from preview_controller import PreviewController
from swift_parser import parse
from render_backends import TkBackend

FIXTURE = Path(__file__).resolve().parent / 'tests_fixtures' / 'InteractiveApp'

FILE_BROWSER = '''
import SwiftUI

struct Browser: View {
    @AppStorage("grid") private var gridMode = false
    @State private var loadError: String?
    @State private var showNew = false
    @State private var newName = ""

    var body: some View {
        Group {
            if gridMode { gridBody } else { listBody }
        }
        .navigationTitle("Files")
        .toolbar { Button { showNew = true } label: { Image(systemName: "plus") } }
        .alert("New Folder", isPresented: $showNew) {
            TextField("Name", text: $newName)
            Button("Create") { create() }
        }
    }

    private var listBody: some View {
        List {
            if let loadError {
                Label(loadError, systemImage: "lock")
            } else {
                Card(title: "Documents") { Text("12 files") }
                Row(name: "Photos")
            }
        }
    }

    private var gridBody: some View { Text("grid") }
    private func create() {}
}

struct Row: View {
    let name: String
    var body: some View {
        HStack { Image(systemName: "folder"); Text(name); Spacer() }
            .contextMenu { Button("Delete", role: .destructive) {} }
    }
}

struct Card<Content: View>: View {
    let title: String
    @ViewBuilder let content: Content
    var body: some View {
        VStack(alignment: .leading) {
            Text(title).font(.headline)
            content
        }
    }
}
'''


def project_with(src, name='Browser.swift'):
    d = tempfile.TemporaryDirectory()
    p = Path(d.name) / name
    p.write_text(src, encoding='utf-8')
    return d, p, Project(Path(d.name))


def texts(tree):
    return [n.text for n in tree.walk() if n.kind == 'Text']


class Resolve(unittest.TestCase):
    def setUp(self):
        self.tmp, self.path, self.project = project_with(FILE_BROWSER)

    def tearDown(self):
        self.tmp.cleanup()

    def test_computed_property_followed_and_state_evaluated(self):
        tree = Resolver(self.project).screen('Browser')
        kinds = [n.kind for n in tree.walk()]
        self.assertIn('List', kinds)                       # listBody, because gridMode is false
        self.assertNotIn('grid', texts(tree))

    def test_optional_state_defaults_to_nil(self):
        tree = Resolver(self.project).screen('Browser')
        self.assertFalse(any(n.kind == 'Label' and n.system_image == 'lock' for n in tree.walk()))

    def test_custom_views_expand_with_arguments_and_content(self):
        tree = Resolver(self.project).screen('Browser')
        t = texts(tree)
        self.assertIn('Documents', t)
        self.assertIn('12 files', t)                       # @ViewBuilder content closure
        self.assertIn('Photos', t)                         # memberwise init argument

    def test_presentations_and_chrome_not_inline(self):
        tree = Resolver(self.project).screen('Browser')
        self.assertNotIn('Create', [n.text for n in tree.walk()])
        self.assertEqual(tree.chrome.get('title'), 'Files')
        self.assertEqual([p[0] for p in tree.presentations], ['alert'])
        rows = [n for n in tree.walk() if n.component == 'Row']
        self.assertEqual([p[0] for p in rows[0].presentations], ['contextMenu'])

    def test_branch_override(self):
        r = Resolver(self.project, branches={})
        r.screen('Browser')
        point = next(bp for bp in r.branch_points if 'loadError' in bp[2])
        r2 = Resolver(self.project, branches={(point[0], point[1]): 'then'})
        tree = r2.screen('Browser')
        self.assertTrue(any(n.kind == 'Label' and n.system_image == 'lock' for n in tree.walk()))

    def test_source_spans_are_exact(self):
        tree = Resolver(self.project).screen('Browser')
        row = next(n for n in tree.walk() if n.component == 'Row')
        src = self.path.read_text()
        self.assertEqual(src[row.stmt_start:row.stmt_end], 'Row(name: "Photos")')

    def test_localised_strings(self):
        d = tempfile.TemporaryDirectory()
        root = Path(d.name)
        (root / 'V.swift').write_text('import SwiftUI\nstruct V: View { var body: some View { Text("greeting.key") } }')
        (root / 'Localizable.xcstrings').write_text('{"sourceLanguage":"en","strings":{"greeting.key":{"localizations":{"en":{"stringUnit":{"state":"translated","value":"Hello there"}}}}}}')
        tree = Resolver(Project(root)).screen('V')
        self.assertEqual(tree.text, 'Hello there')
        d.cleanup()


class Render(unittest.TestCase):
    def test_nav_list_and_hits(self):
        tmp, path, project = project_with(FILE_BROWSER)
        tree = Resolver(project).screen('Browser')
        frame = Renderer(path.parent).render(tree)
        words = [i.text for i in frame.items if i.op == 'text']
        self.assertIn('Files', words)
        self.assertIn('Photos', words)
        self.assertIn('12 files', words)
        self.assertTrue(any(i.op == 'symbol' and i.text == 'plus' for i in frame.items))
        self.assertTrue(all(len(h) == 5 for h in frame.hits))
        tmp.cleanup()

    def test_every_fixture_view_renders(self):
        project = Project(FIXTURE)
        for _, _, name in project.view_types():
            Renderer(FIXTURE).render(Resolver(project).screen(name))

    def test_tk_backend_draws_all_ops(self):
        class Canvas:
            def __init__(self):
                self.calls = []

            def __getattr__(self, name):
                def rec(*a, **k):
                    self.calls.append(name)
                    return len(self.calls)
                return rec
        project = Project(FIXTURE)
        c = PreviewController()
        c.set_source(FIXTURE, FIXTURE / 'App.swift', (FIXTURE / 'App.swift').read_text())
        c.screen = 'RootTabs'
        c.build()
        frame = c.render()
        canvas = Canvas()
        TkBackend(canvas).draw(frame, 10, 10, 0.9)
        self.assertIn('create_text', canvas.calls)
        self.assertIn('create_polygon', canvas.calls)       # rounded rects
        self.assertIn('create_line', canvas.calls)          # symbols / separators


class Interaction(unittest.TestCase):
    def setUp(self):
        self.c = PreviewController()
        self.c.set_source(FIXTURE, FIXTURE / 'App.swift', (FIXTURE / 'App.swift').read_text())
        self.c.screen = 'RootTabs'
        self.c.set_mode(True)
        self.refresh()

    def refresh(self):
        self.c.build()
        self.c.render()

    def tap(self, text=None, tab=None, right=False):
        for hx, hy, hw, hh, n in reversed(self.c.frame.hits):
            if tab is not None and isinstance(n, tuple) and n[0] == 'tab' and n[1] == tab:
                r = self.c.click(hx + hw / 2, hy + hh / 2)
                self.refresh()
                return r
            if text is not None and not isinstance(n, tuple) and n.text == text:
                r = self.c.click(hx + (hw - 5 if right else hw / 2), hy + hh / 2)
                self.refresh()
                return r
        self.fail(f'{text or tab} not on screen')

    def words(self):
        return [i.text for i in self.c.frame.items if i.op == 'text']

    def test_button_state_sheet_alert_push_tabs(self):
        self.tap('Tapped 0 times')
        self.assertIn('Tapped 1 times', self.words())
        self.tap('Show sheet')
        self.assertIn('Hello from the sheet', self.words())
        self.tap('Close')
        self.assertNotIn('Hello from the sheet', self.words())
        self.tap('Delete everything')
        self.assertIn('Delete everything?', self.words())
        self.tap('Delete')
        self.assertIn('Tapped 0 times', self.words())
        self.assertNotIn('Delete everything?', self.words())
        r = self.tap('Banana')
        self.assertEqual(r.kind, 'push')
        self.assertIn('Details for Banana', self.words())
        self.assertIn('Home', self.words())                  # back button label
        self.c.back(); self.refresh()
        self.tap(tab=1)
        self.assertIn('You will be notified', self.words())
        self.tap('Notifications')
        self.assertNotIn('You will be notified', self.words())
        self.tap('Volume 5', right=True)
        self.assertIn('Volume 6', self.words())
        self.tap('Theme')
        self.assertIn('Light', self.words())

    def test_text_input(self):
        self.tap(tab=1)
        r = self.tap('Your name')
        self.assertEqual(r.kind, 'input')
        self.c.set_input(r.node, 'Ada')
        self.refresh()
        self.assertIn('Ada', self.words())

    def test_design_mode_selects(self):
        self.c.set_mode(False)
        self.refresh()
        r = self.tap('Show sheet')
        self.assertEqual(r.kind, 'select')
        self.assertEqual(r.node.text, 'Show sheet')
        self.assertIn('Action: showSheet = true', self.c.describe(r.node).replace('{ ', '').replace(' }', ''))


class Removal(unittest.TestCase):
    def test_remove_statement_and_undo_text(self):
        tmp, path, project = project_with(FILE_BROWSER)
        c = PreviewController()
        c.set_source(path.parent, path, path.read_text())
        c.screen = 'Browser'
        c.build()
        row = next(n for n in c.tree.walk() if n.component == 'Row')
        p, old, new, warning = c.removal(row, {path: path.read_text()})
        self.assertNotIn('Row(name: "Photos")', new)
        self.assertIn('struct Row', new)                     # declaration preserved
        self.assertEqual(parse(new).errors, [])
        self.assertEqual(warning, '')
        tmp.cleanup()

    def test_inside_component_warns(self):
        tmp, path, project = project_with(FILE_BROWSER)
        c = PreviewController()
        c.set_source(path.parent, path, path.read_text())
        c.screen = 'Browser'
        c.build()
        folder = next(n for n in c.tree.walk() if n.system_image == 'folder')
        _, _, new, warning = c.removal(folder, {})
        self.assertIn('Row', warning)
        self.assertIn('Text(name)', new)
        tmp.cleanup()

    def test_remove_modifier(self):
        tmp, path, project = project_with(FILE_BROWSER)
        c = PreviewController()
        c.set_source(path.parent, path, path.read_text())
        c.screen = 'Browser'
        c.build()
        title = next(n for n in c.tree.walk() if n.text == 'Documents')
        mod = title.modifier('font')
        _, old, new = c.remove_modifier(title, mod, {})
        self.assertIn('Text(title)\n', new)
        self.assertEqual(parse(new).errors, [])
        tmp.cleanup()


if __name__ == '__main__':
    unittest.main()
