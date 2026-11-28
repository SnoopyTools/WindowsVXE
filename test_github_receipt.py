import json
from pathlib import Path
from types import SimpleNamespace
import test_apple_gate
from github_receipt import fetch_receipt

import unittest
class RemoteReceipt(unittest.TestCase):
    setUp=test_apple_gate.PairedGate.setUp
    manifest=test_apple_gate.PairedGate.manifest
    receipt=test_apple_gate.PairedGate.receipt
    def check(self, metadata=None, receipt_changes=None, second=None):
        sha='a'*40;repo='owner/repo';m=self.manifest()
        data=dict(id=1,head_sha=sha,status='completed',conclusion='success',event='workflow_dispatch',path='.github/workflows/validation.yml',head_repository={'full_name':repo},run_attempt=1)
        data.update(metadata or {});receipt=self.receipt();receipt.update(commit=sha,run_attempt='1');receipt.update(receipt_changes or {})
        calls=[]
        def fake(args,**kw):
            if args[1]=='api':
                calls.append(1);return SimpleNamespace(returncode=0,stdout=json.dumps(dict(data,**(second or {})) if len(calls)>1 else data),stderr='')
            (Path(args[-1])/'validation-receipt.json').write_text(json.dumps(receipt));return SimpleNamespace(returncode=0,stdout='',stderr='')
        return fetch_receipt(repo,'1',sha,self.root,self.changes,m,run=fake)
    def test_remote_matching(self):self.assertEqual(self.check()['commit'],'a'*40)
    def test_remote_failed(self):
        with self.assertRaises(ValueError):self.check({'conclusion':'failure'})
    def test_remote_wrong_workflow(self):
        with self.assertRaises(ValueError):self.check({'path':'other.yml'})
    def test_remote_wrong_commit(self):
        with self.assertRaises(ValueError):self.check({'head_sha':'b'*40})
    def test_remote_wrong_repository(self):
        with self.assertRaises(ValueError):self.check({'head_repository':{'full_name':'other/repo'}})
    def test_remote_wrong_attempt(self):
        with self.assertRaises(ValueError):self.check(receipt_changes={'run_attempt':'2'})
    def test_remote_rerun_race(self):
        with self.assertRaises(ValueError):self.check(second={'run_attempt':2})
    def test_remote_wrong_receipt(self):
        with self.assertRaises(ValueError):self.check(receipt_changes={'run_id':'2'})
