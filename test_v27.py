import unittest,shutil
from semantic_engine import inspect_module,parse_references
class SemanticTests(unittest.TestCase):
    def test_parse(self):
        from pathlib import Path
        p=str(Path('One.swift').resolve()).replace('\\','/')
        dump=f' (declref_expr type="Int" location={p}:8:4 range=[x] decl="main.A.work()@{p}:2:6")'
        rows=parse_references(dump,{p:'One.swift'});self.assertEqual(len(rows),1);self.assertEqual(rows[0].target_line,2)
    @unittest.skipUnless(shutil.which('swiftc'),'Swift compiler missing')
    def test_same_name(self):
        ok,rows,diag=inspect_module({'A.swift':'struct A { func work() -> Int { 1 } }\nstruct B { func work() -> Int { 2 } }','Run.swift':'func run() -> Int { A().work() }'})
        self.assertTrue(ok,diag);hits=[r for r in rows if '.work()' in r.symbol];self.assertEqual(len(hits),1);self.assertIn('.A.work()',hits[0].symbol);self.assertEqual(hits[0].target,'A.swift')
    @unittest.skipUnless(shutil.which('swiftc'),'Swift compiler missing')
    def test_invalid(self):
        ok,rows,_=inspect_module({'A.swift':'func run() { missing() }'});self.assertFalse(ok);self.assertEqual(rows,[])
