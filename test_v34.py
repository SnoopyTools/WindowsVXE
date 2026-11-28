import unittest
from studio import mask,end_group
from property_edit import rewrite,current
class PropertyTests(unittest.TestCase):
    def change(self,s,**kw):return rewrite(s,kw,mask,end_group)
    def test_replace(self):
        s='Text("Hi").padding(4).background(.red)'
        self.assertEqual(self.change(s,padding='8'),'Text("Hi").padding(8).background(.red)')
    def test_nested(self):
        s='VStack { Text("Hi").padding(4) }.padding(12)'
        self.assertEqual(self.change(s,padding='8'),'VStack { Text("Hi").padding(4) }.padding(8)')
    def test_remove(self):self.assertEqual(self.change('Text("Hi").padding(4).font(.body)',padding=None),'Text("Hi").font(.body)')
    def test_frame(self):self.assertEqual(self.change('Text("Hi").frame(width: 50, height: 80)',frame=('100','')),'Text("Hi").frame(width: 100, height: 80)')
    def test_dynamic(self):
        for s in ['Text("Hi").padding(amount)','Text("Hi").padding(4).padding(5)']:
            with self.assertRaises(ValueError):self.change(s,padding='8')
    def test_style(self):self.assertEqual(self.change('Text("Hi").foregroundStyle(.red)',foreground='blue'),'Text("Hi").foregroundStyle(.blue)')
    def test_current(self):self.assertEqual(current('Text("Hi").padding(4)',mask,end_group),{'padding':'4'})
