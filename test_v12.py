import unittest
from studio import elements
from tab_engine import visible_nodes,tab_label
class V12(unittest.TestCase):
    def test_tabs(self):
        nodes=elements('TabView { VStack { Text("First") }.tabItem { Text("One") } VStack { Text("Second") }.tabItem { Text("Two") } }')
        # Tab labels are lexical descendants; selected branch must exclude the other branch.
        visible,tabs=visible_nodes(nodes,list(range(len(nodes))),{})
        self.assertIn('First',[nodes[i][3] for i in visible]);self.assertNotIn('Second',[nodes[i][3] for i in visible])
        visible,tabs=visible_nodes(nodes,list(range(len(nodes))),{nodes[0][0]:1})
        self.assertIn('Second',[nodes[i][3] for i in visible]);self.assertNotIn('First',[nodes[i][3] for i in visible])
    def test_label(self):self.assertEqual(tab_label('Text("A").tabItem { Label("Home", systemImage: "house") }','A'),'Home')
