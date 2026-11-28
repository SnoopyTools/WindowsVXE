import unittest
from autolayout import preview
from storyboard_tools import navigation_target
from test_constraint_edit import SOURCE

NAV='''<document><scenes><scene><objects><viewController id="a"><view key="view" id="av"><rect key="frame" width="100" height="100"/><subviews><button id="b"><connections><segue destination="nav" kind="show"/></connections></button></subviews></view></viewController></objects></scene><scene><objects><navigationController id="nav"><connections><segue destination="c" kind="relationship" relationship="rootViewController"/></connections></navigationController></objects></scene><scene><objects><viewController id="c"><view key="view" id="cv"><rect key="frame" width="100" height="100"/></view></viewController></objects></scene></scenes></document>'''

class PriorityNavigation(unittest.TestCase):
    def test_priority_conflict(self):
        s=SOURCE.replace('id="w"','id="w" priority="250"').replace('</constraints></label>','<constraint firstAttribute="width" constant="50" priority="750" id="preferred"/></constraints></label>')
        root,w=preview(s,0,100,100)
        self.assertEqual(root.children[0].frame,(5,2,50,12));self.assertTrue(any('priority 250' in x for x in w))
    def test_required_beats_optional(self):
        s=SOURCE.replace('</constraints></label>','<constraint firstAttribute="width" constant="50" priority="999" id="preferred"/></constraints></label>')
        self.assertEqual(preview(s,0,100,100)[0].children[0].frame[2],10)
    def test_optional_bound(self):
        s=SOURCE.replace('id="w"','id="w" priority="250"').replace('</constraints></label>','<constraint firstAttribute="width" relation="greaterThanOrEqual" constant="30" priority="750" id="bound"/></constraints></label>')
        self.assertEqual(preview(s,0,100,100)[0].children[0].frame[2],30)
    def test_safe_area(self):
        s=SOURCE.replace('<subviews>','<viewLayoutGuide key="safeArea" id="safe"/><subviews>').replace('secondItem="root"','secondItem="safe"')
        self.assertEqual(preview(s,0,100,100,safe_area=(10,20,5,0))[0].children[0].frame[0],25)
        self.assertIn('unsupported',preview(s,0,100,100)[1][0])
    def test_invalid_insets(self):
        with self.assertRaises(ValueError):preview(SOURCE,0,100,100,safe_area=(-1,0,0,0))
    def test_navigation(self):
        self.assertEqual(navigation_target(NAV,[('nav','show')]),2)
    def test_navigation_rejects_ambiguity(self):
        for links in ([],[('nav','show'),('c','show')],[('missing','show')],[('c','unwind')]):
            with self.assertRaises(ValueError):navigation_target(NAV,links)
    def test_navigation_cycle(self):
        with self.assertRaises(ValueError):navigation_target(NAV.replace('destination="c" kind="relationship"','destination="nav" kind="relationship"'),[('nav','show')])
