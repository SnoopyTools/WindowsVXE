import unittest
from storyboard_tools import parse,rename
S='''<document><scenes><scene><objects><viewController id="vc"><view key="view" id="v"><rect key="frame" width="390" height="844"/><subviews><label text="Old" id="l"><rect key="frame" x="10" y="20" width="100" height="40"/></label><button id="b"><state key="normal" title="Run"/><connections><action selector="run:" destination="vc"/></connections></button></subviews></view></viewController></objects></scene></scenes></document>'''
class StoryboardTests(unittest.TestCase):
    def test_parse(self):
        root=parse(S)[0][2];self.assertEqual(root.children[0].frame,(10,20,100,40));self.assertEqual(root.children[1].actions,[('run:','vc')])
    def test_edit(self):
        new=rename(S,'l','A & B');self.assertEqual(new,S.replace('text="Old"','text="A &amp; B"'));self.assertEqual(parse(new)[0][2].children[0].title,'A & B')
    def test_reject(self):
        with self.assertRaises(ValueError):rename(S,'b','Other')
        with self.assertRaises(ValueError):parse('<!DOCTYPE document><document/>')
