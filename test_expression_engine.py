import unittest
from expression_engine import evaluate,text_label
from conditional_engine import visible_conditionals
from button_state import simulate
from studio import elements,end_group

class Expressions(unittest.TestCase):
    def test_precedence(self):
        self.assertEqual(evaluate('2 + 3 * 4',{}.get),14)
        self.assertEqual(evaluate('(2 + 3) * 4',{}.get),20)
    def test_boolean(self):
        self.assertIs(evaluate('count >= 3 && !disabled',{'count':4,'disabled':False}.get),True)
    def test_rejection(self):
        for expr in ['foo()', 'self.count', '2 / 3', '1 + true', 'unknown', '1e99', '2 ** 3', '9'*5000]:
            self.assertIsNone(evaluate(expr,{}.get),expr[:40])
    def test_interpolation(self):
        self.assertEqual(text_label(r'Text("Total: \(count * 2)")',{'count':3}.get,end_group),'Total: 6')
    def test_string(self):
        self.assertEqual(text_label('Text(title)',{'title':'Hello'}.get,end_group),'Hello')
    def test_branch(self):
        s='VStack { if count >= 3 && enabled { Text("yes") } else { Text("no") } }';n=elements(s)
        self.assertEqual([n[i][3] for i in visible_conditionals(s,n,range(len(n)),None,{'count':3,'enabled':True}.get,advanced=True)],['VStack','yes'])
    def test_atomic(self):
        scope='@State var count = 1\n@State var enabled = false\n'
        self.assertEqual(simulate('Button("Go") { count = count * 2; enabled = count >= 2 }',scope,{}.get,end_group),{'count':2.0,'enabled':True})
        self.assertIsNone(simulate('Button("Go") { count = 2; enabled = unknown() }',scope,{}.get,end_group))
