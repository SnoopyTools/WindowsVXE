import base64, hashlib, io, os, shlex, shutil, struct, subprocess, tarfile, tempfile
from pathlib import Path
from types import SimpleNamespace
import pytest
from simulator_session import Target, Frame, checked, refresh, deploy_command, snapshot_archive, upload_snapshot, _DEPLOY, _UPLOAD

UID='12345678-1234-1234-1234-123456789abc'
def target():return Target('tester@mac',UID,3)
def png():return base64.b64encode(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'+struct.pack('>II',1170,2532)+b'\0'*9).decode()

def test_commands():
    t=target();cmd=t.input('tap',20,40)
    assert 'StrictHostKeyChecking=yes' in cmd and 'BatchMode=yes' in cmd
    assert shlex.split(cmd[-1])==['idb','ui','tap','--udid',UID,'--','20','40']
    text="hello ' ; $(echo test)"
    assert shlex.split(t.input('text',text)[-1])[-1]==text
    assert shlex.split(t.input('swipe',1,2,3,4)[-1])[-4:]==['1','2','3','4']
    assert UID in shlex.split(t.capture()[-1])

@pytest.mark.parametrize('host,uid,scale',[('-oProxyCommand=bad',UID,3),('mac','wrong',3),('mac',UID,0),('mac',UID,4),('mac',UID,True)])
def test_invalid_target(host,uid,scale):
    with pytest.raises(ValueError):Target(host,uid,scale)

@pytest.mark.parametrize('action,args',[('tap',(-1,0)),('tap',(1,)),('tap',(1.5,2)),('swipe',(1,2,3)),('text',('abc\n',)),('text',('',)),('text',('x'*513,)),('shell',('ls',))])
def test_invalid_input(action,args):
    with pytest.raises(ValueError):target().input(action,*args)

@pytest.mark.parametrize('frame,point,expected',[(Frame(1170,2532,3,234,507),(0,0),(0,0)),(Frame(1170,2532,3,234,507),(233,506),(388,842)),(Frame(2532,1170,3,507,234),(253,117),(421,195)),(Frame(750,1334,2,375,667),(374,666),(374,666))])
def test_scale(frame,point,expected):assert frame.point(*point)==expected

def test_gestures():
    f=Frame(750,1334,2,375,667)
    assert f.gesture((10,10),(12,12))==('tap',10,10)
    assert f.gesture((10,10),(12,300))==('swipe',10,10,12,300)
    for p in [(-1,0),(375,0),(0,667),(float('nan'),1)]:
        with pytest.raises(ValueError):f.point(*p)
    with pytest.raises(ValueError):Frame(751,1334,2,375,667)


def test_refresh_order():
    seen=[]
    def run(cmd,**kw):
        seen.append(cmd);return SimpleNamespace(returncode=0,stdout=png() if len(seen)==2 else '',stderr='')
    assert refresh(target(),('tap',2,3),run)[1:]==(1170,2532)
    assert len(seen)==2 and 'idb ui tap' in seen[0][-1] and 'simctl' in seen[1][-1]


def test_failed_input_does_not_capture_or_leak():
    seen=[]
    def run(cmd,**kw):seen.append(cmd);return SimpleNamespace(returncode=1,stderr='secretish',stdout='')
    with pytest.raises(RuntimeError,match='details withheld') as exc:refresh(target(),('text','secretish'),run)
    assert 'secretish' not in str(exc.value) and len(seen)==1


def test_bad_png():
    with pytest.raises(ValueError):refresh(target(),run=lambda *a,**k:SimpleNamespace(returncode=0,stdout='YQ==',stderr=''))


def test_timeout_redacted():
    def run(cmd,**kw):raise subprocess.TimeoutExpired(cmd,1)
    with pytest.raises(RuntimeError,match='timed out') as e:checked(target().input('text','private'),run,sensitive=True)
    assert 'private' not in str(e.value)


def test_deploy_args():
    cmd=deploy_command(target(),'/tmp/my project/App.xcodeproj',"Scheme ' ;",'com.example.app')
    assert shlex.split(cmd[-1])[-4:]==['/tmp/my project/App.xcodeproj',"Scheme ' ;",UID,'com.example.app']
    assert 'CODE_SIGNING_ALLOWED=NO' in _DEPLOY and 'simctl install' in _DEPLOY
    if os.name!='nt' and shutil.which('sh'):
        subprocess.run(['sh','-n'],input=_DEPLOY,text=True,check=True)
        subprocess.run(['sh','-n'],input=_UPLOAD,text=True,check=True)

@pytest.mark.parametrize('project,scheme,bundle',[('relative.xcodeproj','App','com.example.app'),('/tmp/App.txt','App','com.example.app'),('/tmp/App.xcodeproj','','com.example.app'),('/tmp/App.xcodeproj','App','bad;id')])
def test_invalid_deploy(project,scheme,bundle):
    with pytest.raises(ValueError):deploy_command(target(),project,scheme,bundle)


def project_fixture(root):
    p=root/'App.xcodeproj';p.mkdir();(p/'project.pbxproj').write_text('source');(root/'App.swift').write_text('original');(root/'secret.p12').write_bytes(b'secret');(root/'.github').mkdir();(root/'.github'/'bad.yml').write_text('ignored')


@pytest.mark.skipif(os.name=='nt' or not shutil.which('shasum') or not shutil.which('sh'),reason='POSIX shell transfer fixture')
def test_frozen_snapshot_and_real_shell_transfer(tmp_path):
    root=tmp_path/'local';root.mkdir();project_fixture(root);archive=tmp_path/'snapshot.tar.gz'
    files,blocked,digest=snapshot_archive(root,'App.xcodeproj','App',archive)
    assert files==['App.swift','App.xcodeproj/project.pbxproj'] and {'secret.p12','.github/bad.yml'}<=set(blocked)
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==digest
    (root/'App.swift').write_text('changed after review')
    with tarfile.open(archive) as tar:assert tar.extractfile('App.swift').read()==b'original' and all(x.isfile() for x in tar)
    def local_shell(cmd,**kwargs):return subprocess.run(['sh','-c',cmd[-1]],env={**os.environ,'TMPDIR':str(tmp_path)},**kwargs)
    remote=Path(upload_snapshot(target(),archive,digest,run=local_shell))
    assert remote.joinpath('App.swift').read_text()=='original' and not remote.joinpath('secret.p12').exists()
    assert root.joinpath('App.swift').read_text()=='changed after review'
    before=set(tmp_path.glob('vxs-src.*'))
    with pytest.raises(RuntimeError,match='digest mismatch'):upload_snapshot(target(),archive,'0'*64,run=local_shell)
    assert set(tmp_path.glob('vxs-src.*'))==before


def test_upload_invalid_remote_path(tmp_path):
    a=tmp_path/'a';a.write_bytes(b'a')
    with pytest.raises(RuntimeError,match='Unexpected'):upload_snapshot(target(),a,'0'*64,run=lambda *a,**k:SimpleNamespace(returncode=0,stdout=b'/tmp/not-ours/project\n',stderr=b''))
