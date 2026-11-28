import unittest, shutil
from compiler_syntax import inspect_source, tree_rows

class CompilerTests(unittest.TestCase):
    def test_rows(self):
        rows=list(tree_rows('(source_file "x"\n  (func_decl range=[Source.swift:4:1 - line:5:1] "test()")'))
        self.assertEqual(rows[1][1], 'func_decl');self.assertEqual(rows[1][3],4)
    @unittest.skipUnless(shutil.which('swiftc'),'Swift toolchain unavailable')
    def test_real_parse(self):
        result=inspect_source('import SwiftUI\nstruct X: View { var body: some View { Text("Hello") } }')
        self.assertTrue(result.ok,result.diagnostics); self.assertIn('struct_decl',result.tree)
    @unittest.skipUnless(shutil.which('swiftc'),'Swift toolchain unavailable')
    def test_invalid(self):
        result=inspect_source('func broken( {')
        self.assertFalse(result.ok);self.assertIn('error:',result.diagnostics)
