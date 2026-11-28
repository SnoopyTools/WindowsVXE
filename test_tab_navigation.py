import unittest
from storyboard_tools import navigation_options,navigation_target
from test_priority_navigation import NAV
TABS=NAV.replace('destination="nav" kind="show"','destination="tabs" kind="show"').replace('</scenes>','''<scene><objects><tabBarController id="tabs"><connections><segue destination="nav" kind="relationship" relationship="viewControllers"/><segue destination="a" kind="relationship" relationship="viewControllers"/></connections></tabBarController></objects></scene></scenes>''')
class TabNavigation(unittest.TestCase):
    def test_tabs(self):
        self.assertEqual([i for _,i in navigation_options(TABS,[('tabs','show')])],[2,0])
    def test_explicit_selection(self):
        with self.assertRaises(ValueError):navigation_target(TABS,[('tabs','show')])
    def test_multiple_segues(self):
        self.assertEqual([i for _,i in navigation_options(NAV,[('nav','show'),('a','presentation')])],[2,0])
    def test_cycle(self):
        with self.assertRaises(ValueError):navigation_options(TABS.replace('destination="nav" kind="relationship"','destination="tabs" kind="relationship"'),[('tabs','show')])
    def test_duplicate(self):
        with self.assertRaises(ValueError):navigation_options(TABS.replace('id="av"','id="tabs"'),[('tabs','show')])
