import unittest
from navigation_edit import retarget
from studio import mask,end_group
class NavigationEditTests(unittest.TestCase):
 def change(self,s,d='B',names=None):return retarget(s,d,names or ['A','B'],mask,end_group)
 def test_closure(self):self.assertEqual(self.change('NavigationLink("A") { A() }.padding(2)'), 'NavigationLink("A") { B() }.padding(2)')
 def test_argument(self):self.assertEqual(self.change('NavigationLink("A", destination: A())'),'NavigationLink("A", destination: B())')
 def test_complex(self):
  for s in ['NavigationLink("A") { A(id: 2) }','NavigationLink(value: x) { A() }','NavigationLink("A") { A(); B() }']:
   with self.assertRaises(ValueError):self.change(s)
 def test_ambiguous(self):
  with self.assertRaises(ValueError):self.change('NavigationLink("A") { A() }',names=['A','B','B'])
