import os
from pathlib import Path
from unittest.mock import patch
import pytest
from removal_engine import apply


def setup(root):
    a=root/'A.swift'; b=root/'B.swift'
    a.write_bytes(b'a\r\n'); b.write_bytes(b'b\n')
    return a,b,{a:('a\n','x\n'),b:('b\n','y\n')}


def test_commit_and_undo(tmp_path):
    a,b,changes=setup(tmp_path);apply(changes)
    assert a.read_text()=='x\n' and b.read_text()=='y\n'
    apply({p:(n,o) for p,(o,n) in changes.items()})
    assert a.read_text()=='a\n' and b.read_text()=='b\n'
    assert not list(tmp_path.glob('.vxs-edit-*'))


def test_failure_restores_bytes(tmp_path):
    a,b,changes=setup(tmp_path);real=os.replace
    def fail(src,dst):
        if dst==b:raise OSError('injected failure')
        real(src,dst)
    with patch('os.replace',side_effect=fail),pytest.raises(OSError):apply(changes)
    assert a.read_bytes()==b'a\r\n' and b.read_bytes()==b'b\n'
    assert not list(tmp_path.glob('.vxs-edit-*'))


def test_rollback_failure_retains_backup(tmp_path):
    a,b,changes=setup(tmp_path);real=os.replace;calls=[]
    def fail(src,dst):
        calls.append(dst)
        if len(calls)>1:raise OSError('injected failure')
        real(src,dst)
    with patch('os.replace',side_effect=fail),pytest.raises(RuntimeError,match='Rollback incomplete'):apply(changes)
    backups=list(tmp_path.glob('.vxs-edit-*'))
    assert len(backups)==1 and backups[0].read_bytes()==b'a\r\n'


def test_stale_second_file_no_writes(tmp_path):
    a,b,changes=setup(tmp_path);b.write_text('changed')
    with pytest.raises(ValueError,match='Source changed'):apply(changes)
    assert a.read_bytes()==b'a\r\n' and not list(tmp_path.glob('.vxs-edit-*'))


def test_symlink_rejected(tmp_path):
    a,b,changes=setup(tmp_path);link=tmp_path/'link.swift';link.symlink_to(a)
    with pytest.raises(ValueError,match='non-symlink'):apply({link:('a\n','x\n')})
    assert a.read_bytes()==b'a\r\n'


def test_hardlink_original_protected(tmp_path):
    a,b,changes=setup(tmp_path);original=tmp_path/'original.swift';os.link(a,original)
    apply(changes)
    assert original.read_bytes()==b'a\r\n'


def test_external_change_during_commit(tmp_path):
    a,b,changes=setup(tmp_path);real=os.replace
    def change(src,dst):
        real(src,dst)
        if dst==a and a.read_text()=='x\n':b.write_text('external')
    with patch('os.replace',side_effect=change),pytest.raises(ValueError,match='Source changed'):apply(changes)
    assert a.read_bytes()==b'a\r\n' and b.read_text()=='external'
