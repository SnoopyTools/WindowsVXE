import unittest,tempfile,shutil
from pathlib import Path
from typecheck_gate import validate

@unittest.skipUnless(shutil.which('swiftc'),'Swift compiler unavailable')
class CompilerGateTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.a=self.root/'A.swift';self.b=self.root/'B.swift';self.old='func helper() -> Int { 42 }\n';self.a.write_text(self.old);self.b.write_text('func caller() -> Int { helper() }\n')
    def test_cross_file_breakage(self):
        self.assertEqual(validate(self.root,{self.a:(self.old,'')}).status,'failed');self.assertEqual(self.a.read_text(),self.old)
    def test_valid_removal(self):
        self.assertEqual(validate(self.root,{self.a:(self.old,''),self.b:(self.b.read_text(),'')}).status,'passed');self.assertEqual(self.a.read_text(),self.old)
    def test_baseline_invalid(self):
        self.b.write_text('func caller() -> Int { missing() }');self.assertEqual(validate(self.root,{self.a:(self.old,'')}).status,'baseline-failed')
    def test_stale(self):
        with self.assertRaisesRegex(ValueError,'changed'):validate(self.root,{self.a:('stale','')})
    def test_missing_compiler(self):
        self.assertEqual(validate(self.root,{self.a:(self.old,'')},compiler='/missing/compiler').status,'unavailable')
