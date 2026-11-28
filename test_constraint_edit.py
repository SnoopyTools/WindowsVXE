import unittest
from storyboard_tools import constraints,edit_constraint
from autolayout import preview

SOURCE='''<document><objects><view id="root"><rect key="frame" x="0" y="0" width="100" height="100"/><subviews><label id="a" text="Label"><rect key="frame" x="1" y="2" width="10" height="12"/><constraints><constraint firstAttribute="width" constant="10" id="w"/></constraints></label></subviews><constraints><constraint firstItem="a" firstAttribute="leading" secondItem="root" secondAttribute="leading" constant="5" id="x"/></constraints></view></objects></document>'''
class ConstraintEdit(unittest.TestCase):
    def test_owner_and_parent_constraints(self):
        self.assertEqual({r['id'] for r in constraints(SOURCE,'a')},{'w','x'})
        new=edit_constraint(SOURCE,'w',constant=40,priority=1000)
        root,_=preview(new,0,100,100);self.assertEqual(root.children[0].frame,(5,2,40,12))
        self.assertEqual(new.replace('constant="40" id="w" priority="1000"','constant="10" id="w"'),SOURCE)
    def test_invalid_inputs(self):
        for constant,priority in [(float('nan'),1000),(2,0),(2,1001)]:
            with self.assertRaises(ValueError):edit_constraint(SOURCE,'w',constant=constant,priority=priority)
    def test_comments_preserved(self):
        comment='<!-- <constraint id="w" constant="999"/> -->'
        source=SOURCE.replace('<objects>',comment+'<objects>');self.assertIn(comment,edit_constraint(source,'w',constant=22,priority=500))
