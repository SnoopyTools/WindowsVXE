"""Local end-to-end feature removal; receipts and compiler indexes are fixtures."""
import json, zipfile
from types import SimpleNamespace
import pytest
from batch_removal import plan
from apple_gate import export_bundle, verify_receipt, run_pair, prepare
from removal_engine import apply
from test_batch_removal import setup

@pytest.fixture
def case(tmp_path):
    root=tmp_path/'working'; root.mkdir(); idx=setup(root)
    project=root/'App.xcodeproj';project.mkdir();(project/'project.pbxproj').write_text('fixture')
    selections=[('A.swift',1,1),('B.swift',1,1)]
    changes,_=plan(root,selections,idx)
    archive=tmp_path/'bundle.zip'; manifest=export_bundle(archive,root,changes,'App.xcodeproj','App')
    receipt=dict(version=1,manifest=manifest,baseline='passed',proposed='passed',run_id='fixture',commit='fixture')
    return root,idx,selections,changes,archive,manifest,receipt

def commit(case):
    root,idx,selections,changes,_,manifest,receipt=case
    current,_=plan(root,selections,idx)
    assert current==changes
    verify_receipt(root,changes,manifest,receipt)
    apply(changes)

def test_review_commit_undo(case):
    root,_,_,changes,archive,_,_=case
    originals={p:p.read_bytes() for p in changes}
    commit(case)
    with zipfile.ZipFile(archive) as z:
        for p in changes: assert p.read_bytes()==z.read('proposed/'+p.name)
    apply({p:(new,old) for p,(old,new) in changes.items()})
    assert all(p.read_bytes()==b for p,b in originals.items())

@pytest.mark.parametrize('status',['failed','not-run'])
def test_failed_validation_preserves_files(case,status):
    root,_,_,changes,_,_,receipt=case;receipt['proposed']=status
    with pytest.raises(ValueError,match='must pass'):commit(case)
    assert all(p.read_text()==old for p,(old,new) in changes.items())

def test_resource_added_after_review(case):
    root,_,_,changes,_,_,_=case
    (root/'Main.storyboard').write_text('<viewController customClass="feature"/>')
    with pytest.raises(ValueError):commit(case)
    assert all(p.read_text()==old for p,(old,new) in changes.items())

def test_unrelated_resource_invalidates_receipt(case):
    root,_,_,changes,_,_,_=case
    (root/'Notes.txt').write_text('new')
    with pytest.raises(ValueError,match='stale'):commit(case)
    assert all(p.read_text()==old for p,(old,new) in changes.items())

def test_runner_rejects_build_mutation(case,tmp_path):
    _,_,_,_,archive,_,_=case;dest=tmp_path/'bundle'
    with zipfile.ZipFile(archive) as z:z.extractall(dest)
    def fake(args,**kw):
        (kw['cwd']/'A.swift').write_text('changed by build')
        return SimpleNamespace(returncode=0)
    with pytest.raises(ValueError,match='during build'):run_pair(dest,run=fake)
    receipt=json.loads((dest/'validation-receipt.json').read_text())
    assert receipt['baseline']=='failed' and receipt['proposed']=='not-run'

def test_alias_edit_rejected(case):
    root,_,_,changes,_,_,_=case
    alias=root/'Alias.swift';alias.symlink_to(root/'A.swift')
    with pytest.raises(ValueError):prepare(root,{alias:changes[root/'A.swift']},'App.xcodeproj','App')
