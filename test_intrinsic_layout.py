import unittest
from autolayout import preview
from test_constraint_edit import SOURCE

class IntrinsicLayout(unittest.TestCase):
    def test_opt_in(self):
        s=SOURCE.replace('<constraint firstAttribute="width" constant="10" id="w"/>','')
        self.assertEqual(preview(s,0,100,100)[0].children[0].frame,(5,2,10,12))
        self.assertEqual(preview(s,0,100,100,intrinsic=True)[0].children[0].frame,(5,2,47,21))
    def test_required_overrides_intrinsic(self):
        r,w=preview(SOURCE,0,100,100,intrinsic=True)
        self.assertEqual(r.children[0].frame,(5,2,10,21))
        self.assertTrue(any('compression resistance' in x for x in w))
    def test_nested_constraints(self):
        s=SOURCE.replace('<label id="a" text="Label">','<view id="a">').replace('</label>','<subviews><label id="b"><rect key="frame" width="5" height="5"/></label></subviews></view>').replace('id="w"/>','id="w"/><constraint firstItem="b" firstAttribute="width" constant="7" id="bw"/>')
        r,w=preview(s,0,100,100)
        self.assertEqual(r.children[0].frame,(5,2,10,12))
        self.assertEqual(r.children[0].children[0].frame[2],7)
        self.assertFalse(any('unsupported' in x for x in w))
