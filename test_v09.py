import unittest
from pathlib import Path
from studio import elements,mask,end_group
from edit_engine import edit
from navigation_engine import screen_links
from analysis_engine import index_project
class VisualTests(unittest.TestCase):
 def test_move(self):
  s='VStack {\n Text("A")\n Text("B")\n }';n=elements(s);out=edit(s,n,1,'down',mask,end_group);self.assertLess(out.index('"B"'),out.index('"A"'))
 def test_duplicate(self):
  s='VStack {\n Text("A")\n }';self.assertEqual(edit(s,elements(s),1,'duplicate',mask,end_group).count('Text'),2)
 def test_conditional(self):
  s='VStack { if flag { Text("A") } Text("B") }';self.assertRaises(ValueError,edit,s,elements(s),1,'duplicate',mask,end_group)
 def test_map(self):
  f,s=index_project(Path('Demo'),mask);_,edges=screen_links(f,s,end_group);self.assertTrue(any(e[:2]==('ContentView','DisassemblyView') for e in edges))
