import unittest
from storyboard_tools import edit_constraint,constraints
from autolayout import preview
from test_constraint_edit import SOURCE

class AdvancedConstraintEdit(unittest.TestCase):
    def test_multiplier_preview(self):
        s=SOURCE.replace('firstAttribute="leading" secondItem="root" secondAttribute="leading"','firstAttribute="width" secondItem="root" secondAttribute="width"').replace('<constraints><constraint firstAttribute="width" constant="10" id="w"/></constraints>','')
        new=edit_constraint(s,'x',constant=5,priority=1000,multiplier='1:2',relation='equal')
        self.assertEqual(preview(new,0,100,100)[0].children[0].frame[2],55)
        self.assertEqual(preview(new,0,200,100)[0].children[0].frame[2],105)
        self.assertEqual(constraints(new,'a')[0]['multiplier'],'0.5')
    def test_inequality_preview(self):
        new=edit_constraint(SOURCE,'x',constant=5,priority=1000,relation='greaterThanOrEqual')
        root,warnings=preview(new,0,100,100)
        self.assertEqual(root.children[0].frame,(5,2,10,12))
        self.assertFalse(any('unsupported' in w for w in warnings))
    def test_invalid(self):
        for multiplier in ('0','-1','nan','1:0','1:2:3','1e300:1e-300','1\" bad=\"'):
            with self.subTest(multiplier=multiplier),self.assertRaises(ValueError):edit_constraint(SOURCE,'x',constant=0,priority=1000,multiplier=multiplier)
        with self.assertRaises(ValueError):edit_constraint(SOURCE,'w',constant=10,priority=1000,multiplier='2')
        with self.assertRaises(ValueError):edit_constraint(SOURCE,'x',constant=0,priority=1000,relation='bad')
    def test_preserves_other_xml(self):
        new=edit_constraint(SOURCE,'x',constant=5,priority=1000,relation='equal',multiplier='1')
        self.assertEqual(new.replace(' priority="1000" relation="equal" multiplier="1"',''),SOURCE)
