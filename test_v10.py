import unittest,tempfile
from pathlib import Path
from studio import mask,end_group
from analysis_engine import index_project
from removal_engine import candidates,plan,apply
class Removal(unittest.TestCase):
    def test_multi_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a=root/'A.swift';b=root/'B.swift'
            a.write_text('private func unusedA() { print(1) }\nprivate func used() {}\nused()\n')
            b.write_text('private func unusedB() {}\n')
            files,_=index_project(root,mask);rows=candidates(files,mask,end_group)
            self.assertEqual({r[3] for r in rows},{'unusedA','unusedB'})
            changes=plan(files,rows);apply(changes);self.assertNotIn('unusedA',a.read_text());apply({p:(n,o) for p,(o,n) in changes.items()});self.assertEqual(a.read_text(),files[a][0])
    def test_stale(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'A.swift';p.write_text('changed')
            with self.assertRaises(ValueError):apply({p:('old','new')})
if __name__=='__main__':unittest.main()
