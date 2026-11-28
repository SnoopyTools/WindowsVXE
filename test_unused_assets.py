import json
import tempfile
import unittest
from pathlib import Path

import unused_assets as ua


def make_set(catalog, name, kind='imageset'):
    d = catalog / f'{name}.{kind}'
    d.mkdir(parents=True)
    (d / 'Contents.json').write_text('{"images":[],"info":{"version":1,"author":"xcode"}}')
    (d / 'pic.png').write_bytes(b'\x89PNG' + b'0' * 100)
    return d


class UnusedAssets(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / 'project'
        cat = self.root / 'App' / 'Assets.xcassets'
        for n in ('Used', 'Unused', 'Dyn-bg', 'Generated-Icon', 'InStoryboard', 'Commented', 'EnumCase'):
            make_set(cat, n)
        make_set(cat, 'Brand', 'colorset')
        make_set(cat, 'AccentColor', 'colorset')
        make_set(cat, 'AppIcon', 'appiconset')
        ns = cat / 'dough'
        ns.mkdir()
        (ns / 'Contents.json').write_text('{"properties":{"provides-namespace":true}}')
        make_set(ns, 'blue-full')
        (self.root / 'App' / 'V.swift').write_text('''
import SwiftUI
enum Art: String { case EnumCase }
struct V: View {
  let kind = "x"
  var body: some View {
    VStack {
      Image("Used")
      Color("\\(kind)-bg")
      Image(.generatedIcon)
      Image("\\(prefix)/\\(name)-full")
      Color(.brand)
      // Image("Commented")
      Text("\\(count)")
    }
  }
}
''')
        (self.root / 'App' / 'Main.storyboard').write_text('<image name="InStoryboard" width="1" height="1"/>')

    def tearDown(self):
        self.tmp.cleanup()

    def test_detection_is_conservative(self):
        unused, kept, notes = ua.find_unused(self.root)
        self.assertEqual(sorted(u['name'] for u in unused), ['Commented', 'Unused'])

    def test_remove_and_restore(self):
        unused, _, _ = ua.find_unused(self.root)
        manifest = ua.remove(self.root, unused)
        self.assertFalse((self.root / 'App/Assets.xcassets/Unused.imageset').exists())
        self.assertFalse(manifest.is_relative_to(self.root))           # not exported with the project
        self.assertEqual(len(ua.removals(self.root)), 1)
        self.assertEqual(ua.restore(self.root, manifest), 2)
        self.assertTrue((self.root / 'App/Assets.xcassets/Unused.imageset/pic.png').exists())
        self.assertEqual(ua.removals(self.root), [])

    def test_refuses_outside_catalog(self):
        with self.assertRaises(ValueError):
            ua.remove(self.root, [{'folder': self.root / 'App'}])


if __name__ == '__main__':
    unittest.main()
