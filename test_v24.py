import unittest
from list_engine import expand, values
from studio import elements,end_group

class Lists(unittest.TestCase):
    def render(self,s,visible=None):
        n=elements(s)
        return expand(s,n,list(range(len(n))) if visible is None else visible,end_group)
    def test_ranges(self):
        self.assertEqual(values('2...4'),[2,3,4]);self.assertEqual(values('0..<0'),[]);self.assertIsNone(values('0..<9999'))
    def test_array(self):
        s=r'List { ForEach(["A", "B"], id: \.self) { item in Text(item) } }'
        self.assertEqual([n[3] for n,i,_ in self.render(s) if i is None],['A','B'])
    def test_interpolation(self):
        s=r'VStack { ForEach(0..<3) { i in Text("Row \(i)") } Button("Done") {} }'
        rows=self.render(s)
        self.assertEqual([n[3] for n,i,_ in rows if i is None],['Row 0','Row 1','Row 2'])
        self.assertEqual(rows[-1][0][3],'Done');self.assertIsNotNone(rows[-1][1])
    def test_unsupported(self):
        self.assertFalse(any(i is None for _,i,_ in self.render('ForEach(items) { i in Text(i) }')))
        self.assertFalse(any(i is None for _,i,_ in self.render('ForEach(0..<3) { i in Button("X") {} }')))
    def test_hidden(self):
        s='VStack { ForEach(0..<3) { i in Text(i) } }';self.assertEqual(len(self.render(s,[0])),1)
