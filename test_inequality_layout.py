import unittest
from autolayout import preview
from storyboard_tools import edit_constraint
from test_constraint_edit import SOURCE

class InequalityLayout(unittest.TestCase):
    def test_upper_bound(self):
        s=edit_constraint(SOURCE,'w',constant=6,priority=1000,relation='lessThanOrEqual')
        self.assertEqual(preview(s,0,100,100)[0].children[0].frame,(5,2,6,12))
    def test_satisfied_bound(self):
        s=edit_constraint(SOURCE,'w',constant=20,priority=1000,relation='lessThanOrEqual')
        self.assertEqual(preview(s,0,100,100)[0].children[0].frame,(5,2,10,12))
    def test_conflict_with_equality(self):
        s=SOURCE.replace('id="w"/>','id="w"/><constraint firstAttribute="width" relation="greaterThanOrEqual" constant="20" id="bound"/>')
        root,warnings=preview(s,0,100,100)
        self.assertEqual(root.children[0].frame,(1,2,10,12))
        self.assertTrue(any('conflicting' in w for w in warnings))
    def test_conflicting_bounds(self):
        s=edit_constraint(SOURCE,'w',constant=6,priority=1000,relation='lessThanOrEqual').replace('id="w"','id="w"',1)
        s=s.replace('</constraints></label>','<constraint firstAttribute="width" relation="greaterThanOrEqual" constant="20" id="bound"/></constraints></label>')
        root,warnings=preview(s,0,100,100)
        self.assertEqual(root.children[0].frame,(1,2,10,12))
        self.assertTrue(any('conflicting' in w for w in warnings))
    def test_relative_bound(self):
        s=SOURCE.replace('firstAttribute="leading" secondItem="root" secondAttribute="leading"','firstAttribute="trailing" secondItem="root" secondAttribute="trailing"')
        s=edit_constraint(s,'x',constant=-95,priority=1000,relation='lessThanOrEqual')
        self.assertEqual(preview(s,0,100,100)[0].children[0].frame,(-5,2,10,12))
