import unittest
from storyboard_tools import parse,resize,remove_control
from test_v15 import S
class FrameTests(unittest.TestCase):
    def test_resize(self):
        self.assertEqual(parse(resize(S,'l',(5,6,70,80)))[0][2].children[0].frame,(5,6,70,80))
    def test_invalid(self):
        for frame in [(0,0,-1,20),(0,0,float('nan'),20)]:
            with self.assertRaises(ValueError):resize(S,'l',frame)
    def test_remove(self):
        self.assertEqual([c.id for c in parse(remove_control(S,'l'))[0][2].children],['b'])
    def test_reference(self):
        s=S.replace('</subviews>','</subviews><constraints><constraint firstItem="l"/></constraints>')
        with self.assertRaises(ValueError):remove_control(s,'l')
    def test_root(self):
        with self.assertRaises(ValueError):remove_control(S,'v')
