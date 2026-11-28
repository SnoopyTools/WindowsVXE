import tempfile,unittest
from pathlib import Path
from expanded_preview import expand_mapped,origin_at
from studio import mask,end_group
class MappedExpansion(unittest.TestCase):
    def test_nested_sources(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); a=root/'A.swift';b=root/'B.swift';c=root/'C.swift'
            a.write_text('struct A: View { var body: some View { B() } }'); b.write_text('struct B: View { var body: some View { Text("Hi") } }'); c.write_text('prefix\nA()')
            out,spans,snap=expand_mapped('A()',root,mask,end_group,path=c,offset=7)
            self.assertEqual(origin_at(spans,out.index('Text')),(b,b.read_text().index('Text'),False))
            self.assertEqual(origin_at(spans,0),(a,0,True));self.assertEqual(snap[b],b.read_text())
    def test_offsets(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'Home.swift';p.write_text('prefix\nText("Hi")')
            out,spans,_=expand_mapped('Text("Hi")',Path(d),mask,end_group,path=p,offset=7)
            self.assertEqual(origin_at(spans,0),(p,7,False));self.assertIsNone(origin_at(spans,len(out)))
    def test_limit(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):expand_mapped('Text("Hi")',d,mask,end_group,limit=3)
