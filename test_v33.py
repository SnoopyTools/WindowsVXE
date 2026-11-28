import unittest
from studio import elements,mask,end_group
from style_engine import properties
from preview_engine import layout
class LayoutTests(unittest.TestCase):
    def boxes(self,s):
        n=elements(s); p={i:properties(s[a:b],mask,end_group) for i,(a,b,*_) in enumerate(n)}
        return {i:(x,y,w,h) for i,x,y,w,h in layout(n,300,p)[0]}
    def test_alignment_spacing(self):
        b=self.boxes('VStack(alignment: .trailing, spacing: 24) { Text("A").frame(width: 100, height: 40) Text("B").frame(width: 50) }.padding(10)')
        self.assertEqual(b[1][0],190);self.assertEqual(b[2][0],240);self.assertEqual(b[2][1]-b[1][1]-b[1][3],24)
    def test_horizontal(self):
        b=self.boxes('LazyHStack(alignment: .bottom, spacing: 12) { Text("A").frame(height: 40) Text("B").frame(height: 80) }')
        self.assertEqual(b[1][1]+b[1][3],b[2][1]+b[2][3]);self.assertEqual(b[2][0]-b[1][0]-b[1][2],12)
    def test_spacer_divider(self):
        b=self.boxes('VStack { Spacer(minLength: 25) Divider() }');self.assertEqual(b[1][3],25);self.assertEqual(b[2][3],1)
    def test_nested_font(self):
        b=self.boxes('Group { Text("A") }.font(.system(size: 30))');self.assertEqual(b[1][3],61)
