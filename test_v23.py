import unittest
from button_state import simulate
from studio import end_group
class ButtonStateTests(unittest.TestCase):
    def sim(self,body,values=None):
        return simulate('Button("Change") { '+body+' }','@State private var enabled = false\n@State var count = 0\n@State var title = "Old"\n', (values or {}).get,end_group)
    def test_toggle(self):self.assertEqual(self.sim('enabled.toggle()'),{'enabled':True})
    def test_assignment(self):self.assertEqual(self.sim('enabled = true; title = "New; title"'),{'enabled':True,'title':'New; title'})
    def test_arithmetic(self):self.assertEqual(self.sim('count += 2; count -= 1',{'count':4.0}),{'count':5.0})
    def test_atomic(self):self.assertIsNone(self.sim('enabled = true; unknown()'))
    def test_type(self):self.assertIsNone(self.sim('enabled = 1'))
    def test_unknown(self):self.assertIsNone(self.sim('missing = true'))
    def test_comments(self):self.assertEqual(self.sim('/* ignored */ enabled.toggle()'),{'enabled':True})
