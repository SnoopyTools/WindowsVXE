import json, shutil, subprocess, zipfile
from pathlib import Path
import pytest
from apple_gate import export_bundle, prepare
from publish_engine import publish
from release_acceptance import execute, BASE
from removal_engine import apply


def test_local_acceptance(tmp_path):
    report=execute(tmp_path/'acceptance')
    assert report['checks']=={'prepare_review_apply_undo':'passed'}
    assert report['mode']=='local-preparation' and report['signed_ipa']=='not-run'
    assert json.loads((tmp_path/'acceptance'/'acceptance-report.json').read_text())==report
    with zipfile.ZipFile(tmp_path/'acceptance'/'valid.zip') as z:
        assert 'source_buffer.py' in z.namelist()
        assert b'optionalFeature' not in z.read('proposed/AcceptanceApp.swift')
    with zipfile.ZipFile(tmp_path/'acceptance'/'invalid.zip') as z:
        assert b'optionalFeature()' in z.read('proposed/AcceptanceApp.swift')
        assert b'private func optionalFeature' not in z.read('proposed/AcceptanceApp.swift')


@pytest.mark.parametrize('raw',[b'let x = 1\r\nlet y = 2\r\n',b'let x = 1\nlet y = 2\n',b'let x = 1\rlet y = 2\r',b'let x = 1\r\nlet y = 2\n'])
def test_review_bytes_equal_transaction(tmp_path,raw):
    root=tmp_path/'source';root.mkdir();p=root/'A.swift';p.write_bytes(raw)
    (root/'App.xcodeproj').mkdir();(root/'App.xcodeproj'/'project.pbxproj').write_text('fixture')
    changes={p:('let x = 1\nlet y = 2\n','let x = 1\n')}
    _,_,after=prepare(root,changes,'App.xcodeproj','App');apply(changes)
    assert after['A.swift']==p.read_bytes()


@pytest.mark.skipif(not shutil.which('git'),reason='Git required')
@pytest.mark.parametrize('attributes',[False,True])
def test_git_commit_exact_bytes(tmp_path,attributes):
    remote=tmp_path/'remote.git';subprocess.run(['git','init','--bare',str(remote)],check=True,capture_output=True)
    root=tmp_path/'source';root.mkdir();raw=b'let a = 1\r\nlet b = 2\r\n';(root/'A.swift').write_bytes(raw)
    files=[Path('A.swift')]
    if attributes:
        (root/'.gitattributes').write_bytes(b'*.swift text eol=lf\n');files.append(Path('.gitattributes'))
    def run(args,**kwargs):return subprocess.run([str(remote) if a=='https://github.com/test/repo.git' else a for a in args],**kwargs)
    if attributes:
        with pytest.raises(RuntimeError,match='Committed bytes differ'):publish(root,'test/repo','visual-xcode/test',files,run=run)
        assert not subprocess.check_output(['git','--git-dir='+str(remote),'for-each-ref'])
    else:
        sha=publish(root,'test/repo','visual-xcode/test',files,run=run,return_sha=True)
        assert subprocess.check_output(['git','--git-dir='+str(remote),'show',sha+':A.swift'])==raw


def test_signing_raw_credentials_removed_before_build():
    script=(BASE/'signed_workflow.yml').read_text()
    assert script.index('unset CERTIFICATE CERT_PASSWORD PROFILE')<script.index('CODE_SIGN_STYLE=Manual')
    assert script.index('rm -f "$WORK/cert.p12"')<script.index('CODE_SIGN_STYLE=Manual')


def test_live_mode_refuses_non_mac(tmp_path,monkeypatch):
    monkeypatch.setattr('release_acceptance.platform.system',lambda:'Linux')
    with pytest.raises(RuntimeError,match='requires macOS'):execute(tmp_path/'live',live=True)
    report=json.loads((tmp_path/'live'/'acceptance-report.json').read_text())
    assert report['checks']=={'prepare_review_apply_undo':'passed'} and 'error' in report
