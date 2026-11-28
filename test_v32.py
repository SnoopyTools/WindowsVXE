import unittest, tempfile, json
from pathlib import Path
from types import SimpleNamespace
from build_pipeline import pipeline,correlate_template
class PipelineTests(unittest.TestCase):
    def test_template(self):
        x=correlate_template('name: Test\non:\n  workflow_dispatch:\n    inputs:\n      scheme:\n        type: string\n')
        self.assertIn('inputs.request_id',x);self.assertIn('request_id:',x)
    def fake(self, conclusion='success', duplicate=False):
        calls=[]; token=['']
        def run(args,**kwargs):
            calls.append(args);a=args[1:3];out=''
            if a==['workflow','run']:token[0]=next(x.split('=',1)[1] for x in args if x.startswith('request_id='))
            elif a==['run','list']:
                row={'databaseId':42,'displayTitle':'Visual Xcode Studio '+token[0],'headBranch':'main'}
                out=json.dumps([dict(row,displayTitle='unrelated',databaseId=99),row]+([row] if duplicate else []))
            elif a==['run','view']:out='log' if '--log' in args else json.dumps({'status':'completed','conclusion':conclusion})
            return SimpleNamespace(returncode=0,stdout=out,stderr='')
        return run,calls
    def test_success(self):
        with tempfile.TemporaryDirectory() as d:
            run,calls=self.fake();rid,status,folder=pipeline('a/b','main','A.xcodeproj','A','unsigned',d,run=run,sleep=lambda _:None)
            self.assertEqual(rid,'42');self.assertEqual((Path(folder)/'build.log').read_text(),'log');self.assertTrue(any(a[1:3]==['run','download'] and a[3]=='42' for a in calls))
    def test_failure(self):
        with tempfile.TemporaryDirectory() as d:
            run,calls=self.fake('failure');rid,status,folder=pipeline('a/b','main','A.xcodeproj','A','unsigned',d,run=run,sleep=lambda _:None)
            self.assertEqual(status['conclusion'],'failure');self.assertTrue(any(a[1:3]==['run','download'] for a in calls));self.assertFalse(status['artifact_verified'])
    def test_ambiguous(self):
        with tempfile.TemporaryDirectory() as d:
            run,calls=self.fake(duplicate=True)
            with self.assertRaisesRegex(RuntimeError,'Ambiguous'):pipeline('a/b','main','A.xcodeproj','A','unsigned',d,run=run,sleep=lambda _:None)
