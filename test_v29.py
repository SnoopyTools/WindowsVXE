import unittest,tempfile,json,hashlib
from pathlib import Path
from semantic_removal import verify,offset
class Guard(unittest.TestCase):
    def test_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=root/'A.swift';b=root/'B.swift';idx=root/'index.json';old='private func foo() {}\n';a.write_text(old);b.write_text('foo()\n')
            data={'version':1,'files':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (a,b)},'occurrences':[{'usr':'foo','name':'foo()','file':'A.swift','line':1,'column':14,'roles':2},{'usr':'foo','name':'foo()','file':'B.swift','line':1,'column':1,'roles':4}]};idx.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,'surviving'):verify(root,idx,{a:(old,'')})
            self.assertEqual(verify(root,idx,{a:(old,''),b:('foo()\n','')}),1)
            b.write_text('changed')
            with self.assertRaisesRegex(ValueError,'stale'):verify(root,idx,{a:(old,'')})
            (root/'C.swift').write_text('')
            with self.assertRaisesRegex(ValueError,'cover'):verify(root,idx,{a:(old,'')})
    def test_utf8(self):self.assertEqual(offset('éfoo\n',1,3),1)
    def test_real_compiler(self):
        import shutil,subprocess
        from remote_index import export_index
        lib=Path('/usr/local/swift/usr/lib/libIndexStore.so')
        if not shutil.which('swiftc') or not lib.exists():self.skipTest('Linux Swift compiler required')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);a=root/'A.swift';idx=root/'index.json';old='private func foo() {}\nfunc run() { foo() }\n';a.write_text(old)
            subprocess.run(['swiftc','-typecheck','-index-store-path',str(root/'store'),str(a)],check=True)
            idx.write_text(json.dumps(export_index(lib,root/'store',root)))
            with self.assertRaisesRegex(ValueError,'surviving'):verify(root,idx,{a:(old,'func run() { foo() }\n')})
            self.assertGreaterEqual(verify(root,idx,{a:(old,'')}),2)
