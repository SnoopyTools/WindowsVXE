import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch
import pytest
from workspace_store import WorkspaceStore, atomic_write
from environment_check import inspect_tools


def fixture(tmp_path):
    source=tmp_path/'Source';source.mkdir();(source/'A.swift').write_bytes(b'a\r\n');(source/'B.swift').write_bytes(b'b\n')
    store=WorkspaceStore(tmp_path/'data');root=store.create(source)
    return source,store,root


def test_reopen_and_isolation(tmp_path):
    source,store,root=fixture(tmp_path);atomic_write(root/'A.swift',b'edit')
    assert WorkspaceStore(store.home).list_projects()==[('Source',root,False)]
    assert (source/'A.swift').read_bytes()==b'a\r\n'


def test_settings_allowlist(tmp_path):
    store=WorkspaceStore(tmp_path);store.save_settings('1000x800+2+3',True)
    assert WorkspaceStore(tmp_path).settings()=={'geometry':'1000x800+2+3','validate':True}
    store.save_settings('invalid',False);assert store.settings()['geometry']=='1440x900+0+0'


def test_corrupt_settings(tmp_path):
    store=WorkspaceStore(tmp_path);(tmp_path/'settings.json').write_text('bad');assert store.settings()=={}


def test_lock_exclusive_and_released(tmp_path):
    a=WorkspaceStore(tmp_path);b=WorkspaceStore(tmp_path);a.acquire()
    try:
        with pytest.raises(RuntimeError):b.acquire()
    finally:a.close()
    b.acquire();b.close()


def test_atomic_write_failure(tmp_path):
    p=tmp_path/'file';p.write_bytes(b'original')
    with patch('workspace_store.os.replace',side_effect=OSError('fail')),pytest.raises(OSError):atomic_write(p,b'change')
    assert p.read_bytes()==b'original' and list(tmp_path.iterdir())==[p]


def test_successful_edit(tmp_path):
    _,s,r=fixture(tmp_path);s.apply(r,{r/'A.swift':('a\n','x\n'),r/'B.swift':('b\n','y\n')})
    assert (r/'A.swift').read_text()=='x\n' and (r/'B.swift').read_text()=='y\n'
    assert not (r.parent/'pending.json').exists()


def interrupted(store,root):
    code='''import os,sys
from pathlib import Path
from workspace_store import WorkspaceStore
r=Path(sys.argv[2]);s=WorkspaceStore(sys.argv[1]);s.acquire();real=os.replace
def kill(src,dst):
    real(src,dst)
    if Path(dst)==r/'A.swift':os._exit(77)
os.replace=kill
s.apply(r,{r/'A.swift':('a\\n','x\\n'),r/'B.swift':('b\\n','y\\n')})
'''
    p=subprocess.run([sys.executable,'-c',code,str(store.home),str(root)],cwd=Path(__file__).parent,timeout=15)
    assert p.returncode==77 and (root.parent/'pending.json').exists()
    assert (root/'A.swift').read_text()=='x\n' and (root/'B.swift').read_bytes()==b'b\n'


def test_real_process_termination_recovery(tmp_path):
    source,s,r=fixture(tmp_path);interrupted(s,r)
    fresh=WorkspaceStore(s.home);fresh.acquire()
    try:
        assert fresh.list_projects()[0][2] is True
        assert fresh.recover(r)==2
        assert (r/'A.swift').read_bytes()==b'a\r\n' and (r/'B.swift').read_bytes()==b'b\n'
        assert not list(r.glob('.vxs-edit-*')) and not (r.parent/'pending.json').exists()
        assert fresh.recover(r)==0 and (source/'A.swift').read_bytes()==b'a\r\n'
    finally:fresh.close()


def test_recovery_conflict_no_overwrite(tmp_path):
    _,s,r=fixture(tmp_path);interrupted(s,r);(r/'B.swift').write_bytes(b'external')
    with pytest.raises(RuntimeError,match='Recovery conflict'):s.recover(r)
    assert (r/'A.swift').read_text()=='x\n' and (r/'B.swift').read_bytes()==b'external'
    assert (r.parent/'pending.json').exists()


def test_reject_outside_edit(tmp_path):
    source,s,r=fixture(tmp_path)
    with pytest.raises(ValueError):s.apply(r,{source/'A.swift':('a\n','x\n')})
    assert (source/'A.swift').read_bytes()==b'a\r\n'


def test_reject_recursive_import(tmp_path):
    s=WorkspaceStore(tmp_path/'data')
    with pytest.raises(ValueError,match='containing'):s.create(tmp_path)


def test_dependency_detection():
    with patch('environment_check.shutil.which',side_effect=lambda n:'/fake/git' if n=='git' else None):rows=inspect_tools()
    assert [r[0] for r in rows]==['git','gh','ssh','scp','swiftc']
    assert rows[0][2]=='/fake/git' and all(r[2] is None for r in rows[1:])


def test_export_original_folder_protection(tmp_path):
    source,s,r=fixture(tmp_path)
    for p in (source/'new.zip',r/'export.zip',s.home/'settings.json'):
        with pytest.raises(ValueError):s.check_export(r,p)
    assert s.check_export(r,tmp_path/'safe.zip')==tmp_path/'safe.zip'


def test_export_original_archive_protection(tmp_path):
    source=tmp_path/'extracted';source.mkdir();(source/'A.swift').write_text('a');archive=tmp_path/'original.zip';archive.write_bytes(b'original')
    s=WorkspaceStore(tmp_path/'data');r=s.create(source,'original.zip',archive)
    with pytest.raises(ValueError):s.check_export(r,archive)
    assert archive.read_bytes()==b'original'
