from run_preview import action
from source_tools import mask
import unittest
class NavigationSafety(unittest.TestCase):
    def target(self,s,names=None):return action('NavigationLink','',s,mask(s),names or ['A','B'])
    def test_static(self):
        for s in ['NavigationLink("Go") { A() }','NavigationLink("Go", destination: A())','NavigationLink("Go") { A() }.onAppear { B() }']:
            self.assertEqual(self.target(s),('screen','A'))
    def test_dynamic_not_misidentified(self):
        for s in ['NavigationLink(value: x) { A() }','NavigationLink("Go") { if flag { A() } }','NavigationLink("Go") { A(id: 1) }','NavigationLink("Go") { Text("A()") }']:
            self.assertEqual(self.target(s)[0],'unsupported')
    def test_duplicate(self):self.assertEqual(self.target('NavigationLink("Go") { A() }',['A','A'])[0],'unsupported')
