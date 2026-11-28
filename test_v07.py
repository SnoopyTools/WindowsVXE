import unittest
from studio import mask,end_group,elements
from style_engine import properties
from preview_engine import layout
class Styles(unittest.TestCase):
    def test_nested(self):
        s='VStack { Text("Hi").foregroundColor(.red) }.background(.blue)'
        self.assertEqual(properties(s,mask,end_group),{'background':'#0a84ff'})
    def test_leaf(self):
        s='Button("Go") { run() }.font(.system(size: 24)).padding(20).foregroundStyle(.cyan)'
        p=properties(s,mask,end_group);self.assertEqual(p['font'],24);self.assertEqual(p['padding'],20);self.assertEqual(p['foregroundStyle'],'#64d2ff');self.assertGreater(layout(elements(s),300,{0:p})[0][0][-1],60)
    def test_dynamic(self):
        self.assertEqual(properties('Text("Hi").background(theme.color)',mask,end_group),{})
