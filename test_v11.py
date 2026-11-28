import unittest
from source_tools import tokens,mask
from studio import elements
from analysis_engine import WORKFLOW
class V11(unittest.TestCase):
    def test_nested(self):
        s='/* outer /* inner */ Button("bad") */ Button("good") {}'
        self.assertEqual([x[3] for x in elements(s)],['good'])
    def test_raw(self):
        s='let x = #"Button("bad")"#\nText("good")'
        self.assertEqual([x[3] for x in elements(s)],['good'])
        self.assertEqual(len(mask(s)),len(s))
        self.assertEqual(mask(s).count('\n'),s.count('\n'))
    def test_tags(self):
        self.assertEqual([k for _,_,k in tokens('let x = 42 // hi')],['keyword','number','comment'])
    def test_package(self):
        self.assertIn('--keepParent Payload',WORKFLOW)
        self.assertIn('CODE_SIGNING_ALLOWED=NO',WORKFLOW)
if __name__=='__main__':unittest.main()
