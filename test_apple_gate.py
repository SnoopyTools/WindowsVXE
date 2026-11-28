import json, tempfile, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from apple_gate import prepare, export_bundle, verify_receipt, run_pair

class PairedGate(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.root=self.base/'source';self.root.mkdir()
        (self.root/'App.xcodeproj').mkdir();(self.root/'App.xcodeproj/project.pbxproj').write_text('fixture')
        self.a=self.root/'A.swift';self.a.write_text('func f() {}\n');self.changes={self.a:(self.a.read_text(),'')}
        self.args=(self.root,self.changes,'App.xcodeproj','App')
    def manifest(self):return prepare(*self.args)[0]
    def receipt(self):return dict(version=1,manifest=self.manifest(),baseline='passed',proposed='passed',run_id='1',commit='fixture')
    def test_unchanged_and_archive(self):
        path=self.base/'bundle.zip';m=export_bundle(path,*self.args)
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip());self.assertEqual(z.read('baseline/A.swift'),self.a.read_bytes());self.assertEqual(z.read('proposed/A.swift'),b'');self.assertIn('.github/workflows/validation.yml',z.namelist())
        self.assertEqual(m,self.manifest());self.assertEqual(self.a.read_text(),'func f() {}\n')
    def test_receipt_matching(self):self.assertTrue(verify_receipt(self.root,self.changes,self.manifest(),self.receipt()))
    def test_resource_stale(self):
        m=self.manifest();r=self.receipt();(self.root/'Other.storyboard').write_text('new')
        with self.assertRaisesRegex(ValueError,'stale'):verify_receipt(self.root,self.changes,m,r)
    def test_failed_receipt(self):
        r=self.receipt();r['proposed']='failed'
        with self.assertRaisesRegex(ValueError,'must pass'):verify_receipt(self.root,self.changes,self.manifest(),r)
    def test_wrong_scheme(self):
        r=self.receipt();r['manifest']['scheme']='Other'
        with self.assertRaisesRegex(ValueError,'stale'):verify_receipt(self.root,self.changes,self.manifest(),r)
    def test_stale_edit(self):
        self.a.write_text('different')
        with self.assertRaisesRegex(ValueError,'changed'):self.manifest()
    def test_inside_export_rejected(self):
        with self.assertRaisesRegex(ValueError,'outside'):export_bundle(self.root/'bundle.zip',*self.args)
    def test_sensitive_rejected(self):
        (self.root/'secret.p12').write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'Sensitive'):self.manifest()
    def test_runner_failure_stops(self):
        archive=self.base/'bundle.zip';export_bundle(archive,*self.args);dest=self.base/'bundle'
        with zipfile.ZipFile(archive) as z:z.extractall(dest)
        calls=[]
        def fake(args,**kw):calls.append(args);return SimpleNamespace(returncode=1)
        result=run_pair(dest,run=fake);self.assertEqual(len(calls),1);self.assertEqual(result['baseline'],'failed');self.assertEqual(result['proposed'],'not-run')
    def test_runner_tampered_snapshot_rejected(self):
        archive=self.base/'bundle.zip';export_bundle(archive,*self.args);dest=self.base/'bundle'
        with zipfile.ZipFile(archive) as z:z.extractall(dest)
        (dest/'proposed/A.swift').write_text('changed')
        with self.assertRaisesRegex(ValueError,'mismatch'):run_pair(dest,run=lambda *a,**k:self.fail('unexpected build'))
