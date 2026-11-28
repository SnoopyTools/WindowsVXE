import unittest
from studio import elements
from conditional_engine import visible_conditionals
class ConditionalTests(unittest.TestCase):
    def labels(self,s,values,scope=None):
        n=elements(s);return [n[i][3] for i in visible_conditionals(s,n,range(len(n)),scope,values.get)]
    def test_branches(self):
        s='VStack { if enabled { Text("yes") } else { Text("no") } }'
        self.assertEqual(self.labels(s,{'enabled':True}),['VStack','yes'])
        self.assertEqual(self.labels(s,{'enabled':False}),['VStack','no'])
    def test_nested(self):
        s='if a { VStack { if !b { Text("inner") } } } else { Text("outer") }'
        self.assertEqual(self.labels(s,{'a':False,'b':False}),['outer'])
        self.assertEqual(self.labels(s,{'a':True,'b':False}),['VStack','inner'])
    def test_unknown(self):
        self.assertEqual(self.labels('if unknown { Text("a") } else { Text("b") }',{}),['a','b'])
    def test_comments(self):
        self.assertEqual(self.labels('/* if false { */ Text("a")',{}),['a'])
    def test_literal(self):
        self.assertEqual(self.labels('if false { Text("a") } else { Text("b") }',{}),['b'])
    def test_complex(self):
        self.assertEqual(self.labels('if a && b { Text("a") } else { Text("b") }',{'a':False,'b':False}),['a','b'])
