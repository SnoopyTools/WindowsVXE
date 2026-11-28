import unittest,tempfile,hashlib,json,shutil,subprocess
from pathlib import Path
from remote_index_window import load_index
from remote_index import export_index
class RemoteIndexTests(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); f=p/'A.swift';f.write_text('abc'); j=p/'index.json'; data={'version':1,'files':{'A.swift':hashlib.sha256(f.read_bytes()).hexdigest()},'occurrences':[{'usr':'a','name':'a','file':'A.swift','line':1,'column':1,'roles':2}]};j.write_text(json.dumps(data));self.assertTrue(load_index(j,p)[1]['A.swift']);f.write_text('changed');self.assertFalse(load_index(j,p)[1]['A.swift']);data['files']['../bad']='x';j.write_text(json.dumps(data));self.assertRaises(ValueError,load_index,j,p)
    @unittest.skipUnless(shutil.which('swiftc') and Path('/usr/local/swift/usr/lib/libIndexStore.so').exists(),'Requires Linux Swift index library')
    def test_real_index(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);f=p/'A.swift';f.write_text('struct A { func work() -> Int { 1 } }; struct B { func work() -> Int { 2 } }; func run() -> Int { A().work() }');subprocess.run(['swiftc','-typecheck','-index-store-path',str(p/'index'),str(f)],check=True);r=export_index('/usr/local/swift/usr/lib/libIndexStore.so',p/'index',p);hits=[x for x in r['occurrences'] if x['name']=='work()'];self.assertEqual(len({x['usr'] for x in hits}),2);self.assertEqual(len([x for x in hits if x['roles']&4]),1)
