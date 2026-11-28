import unittest
from autolayout import preview
from test_v15 import S

def doc(constraints):return S.replace('</subviews>','</subviews><constraints>'+constraints+'</constraints>')
class LayoutTests(unittest.TestCase):
    def test_edges(self):
        s=doc('<constraint firstItem="l" firstAttribute="left" secondItem="v" secondAttribute="left" constant="20"/><constraint firstItem="l" firstAttribute="right" secondItem="v" secondAttribute="right" constant="-20"/>')
        self.assertEqual(preview(s,0,430,932)[0].children[0].frame,(20,20,390,40))
    def test_conflict(self):
        s=doc('<constraint firstItem="l" firstAttribute="width" constant="80"/><constraint firstItem="l" firstAttribute="width" constant="90"/>')
        root,w=preview(s,0,390,844);self.assertEqual(root.children[0].frame,(10,20,100,40));self.assertIn('conflicting',w[0])
    def test_unsupported(self):
        s=doc('<constraint firstItem="l" firstAttribute="firstBaseline" secondItem="v" secondAttribute="firstBaseline"/>')
        root,w=preview(s,0,390,844);self.assertEqual(root.children[0].frame,(10,20,100,40));self.assertIn('unsupported',w[0])
    def test_center(self):
        s=doc('<constraint firstItem="l" firstAttribute="centerX" secondItem="v" secondAttribute="centerX"/>')
        self.assertEqual(preview(s,0,400,800)[0].children[0].frame[0],150)
