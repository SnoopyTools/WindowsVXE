import unittest,tempfile,json,zipfile,plistlib
from pathlib import Path
from build_pipeline import pipeline,valid_product
import test_v32
from types import SimpleNamespace

class ArtifactTests(unittest.TestCase):
    def run_case(self, conclusion='success', artifact=True, error=False):
        with tempfile.TemporaryDirectory() as d:
            fake,_=test_v32.PipelineTests().fake(conclusion)
            def run(args,**kwargs):
                if args[1:3]==['run','download']:
                    if error:return SimpleNamespace(returncode=1,stdout='',stderr='network failure')
                    root=Path(args[args.index('--dir')+1]);root.mkdir()
                    (root/'diagnostics.log').write_text('diagnostic')
                    if artifact:
                        with zipfile.ZipFile(root/'test.ipa','w') as z:
                            z.writestr('Payload/Test.app/Info.plist',plistlib.dumps({'CFBundleIdentifier':'com.test.app','CFBundleExecutable':'Test'}))
                            z.writestr('Payload/Test.app/Test',bytes.fromhex('cffaedfe'))
                return fake(args,**kwargs)
            _,status,folder=pipeline('a/b','main','A.xcodeproj','A','unsigned',d,run=run,sleep=lambda _:None)
            report=json.loads((Path(folder)/'build-result.json').read_text())
            return status,report
    def test_success_product(self):
        status,r=self.run_case();self.assertTrue(status['artifact_verified']);self.assertEqual(len(r['files']),2);self.assertEqual(len(r['files'][0]['sha256']),64)
    def test_missing_product(self):
        status,r=self.run_case(artifact=False);self.assertFalse(status['artifact_verified']);self.assertEqual(r['remote_status']['conclusion'],'success')
    def test_failure_logs(self):
        status,r=self.run_case('failure',False);self.assertEqual(r['files'][0]['path'],'diagnostics.log');self.assertFalse(status['artifact_verified'])
    def test_download_error(self):
        status,r=self.run_case(error=True);self.assertFalse(status['artifact_verified']);self.assertEqual(r['retrieval_error'],'network failure')
    def test_invalid_product(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.ipa';p.write_text('not zip');self.assertFalse(valid_product(p,'signed'))
