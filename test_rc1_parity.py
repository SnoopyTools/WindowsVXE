"""RC1's GUI-smoke scenarios replayed on the new iOS preview engine (no Tk needed)."""
import tempfile
import unittest
from pathlib import Path

from preview_controller import PreviewController

HERE = Path(__file__).resolve().parent

DYNAMIC = '''import SwiftUI
struct DynamicSmoke: View {
 @State var count = 1
 var body: some View {
 VStack {
 Text("Total: \\(count * 2)")
 Button("Advance") { count = count + 2 }
 if count >= 5 { Text("Many") } else if count >= 3 { Text("Ready") } else { Text("Waiting") }
 ROWS
 }
 }
}
'''


class Parity(unittest.TestCase):
    def open(self, source, name='DynamicSmoke', root=None):
        if root is None:
            self.tmp = tempfile.TemporaryDirectory()
            self.addCleanup(self.tmp.cleanup)
            root = Path(self.tmp.name)
            (root / f'{name}.swift').write_text(source, encoding='utf-8')
        c = PreviewController()
        path = root / f'{name}.swift'
        c.set_source(root, path, path.read_text(encoding='utf-8'))
        c.screen = name
        c.set_mode(True)
        self.c = c
        self.refresh()
        return c

    def refresh(self):
        self.c.build()
        self.c.render()

    def labels(self):
        return [i.text for i in self.c.frame.items if i.op == 'text']

    def tap(self, text, nth=0):
        hits = [h for h in self.c.frame.hits if not isinstance(h[4], tuple) and h[4].text == text and h[4].kind == 'Button']
        hx, hy, hw, hh, n = hits[nth]
        r = self.c.click(hx + hw / 2, hy + hh / 2)
        self.refresh()
        return r

    def test_expression(self):
        self.open(DYNAMIC.replace('ROWS', ''))
        self.assertIn('Total: 2', self.labels())
        self.assertIn('Waiting', self.labels())
        self.tap('Advance')
        self.assertIn('Total: 6', self.labels())
        self.assertIn('Ready', self.labels())
        self.assertNotIn('Waiting', self.labels())

    def test_dynamic_rows(self):
        self.open(DYNAMIC.replace('ROWS', 'ForEach(0..<count) { i in Text("Row \\(i + 1)") }'))
        L = self.labels()
        self.assertIn('Row 1', L)
        self.assertNotIn('Row 2', L)
        self.tap('Advance')
        self.assertIn('Row 3', self.labels())

    def test_conditional_rows(self):
        self.open(DYNAMIC.replace('ROWS', 'ForEach(0..<count) { i in HStack { Text("Row \\(i + 1)") if i == 2 { Text("Item 2") } else { Text("Other") } } }'))
        L = self.labels()
        self.assertNotIn('Item 2', L)
        self.assertEqual(L.count('Other'), 1)
        self.tap('Advance')
        L = self.labels()
        self.assertIn('Item 2', L)
        self.assertEqual(L.count('Other'), 2)

    def test_nested_rows(self):
        self.open(DYNAMIC.replace('ROWS', 'ForEach(0..<count) { i in HStack { Text("Row \\(i + 1)") Text("Item \\(i)") } }'))
        self.tap('Advance')
        self.assertIn('Row 3', self.labels())
        self.assertIn('Item 2', self.labels())

    def test_row_button_uses_loop_variable(self):
        self.open(DYNAMIC.replace('ROWS', 'ForEach(0..<count) { i in HStack { Text("Row \\(i + 1)") Text("Item \\(i)") Button("Select") { count = i } } }'))
        self.tap('Advance')
        self.assertIn('Total: 6', self.labels())
        self.tap('Select', nth=2)                  # third row: count = 2
        self.assertIn('Total: 4', self.labels())
        self.assertNotIn('Row 3', self.labels())

    def test_demo_navigation_push_and_back(self):
        demo = HERE / 'Demo'
        self.open(None, 'ContentView', root=demo)
        links = [h for h in self.c.frame.hits if not isinstance(h[4], tuple) and h[4].kind == 'NavigationLink']
        self.assertTrue(links)
        hx, hy, hw, hh, n = links[0]
        r = self.c.click(hx + hw / 2, hy + hh / 2)
        self.assertEqual(r.kind, 'push')
        self.refresh()
        self.assertTrue(self.c.stack)
        self.assertTrue(self.c.back())
        self.refresh()
        self.assertFalse(self.c.stack)


if __name__ == '__main__':
    unittest.main()
