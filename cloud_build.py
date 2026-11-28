"""Explicit, reviewed snapshot submission and GitHub build orchestration."""
import base64, json, os, re, shutil, subprocess, tempfile, uuid
from pathlib import Path
from urllib.parse import quote
from publish_engine import inventory, publish
from build_pipeline import pipeline
from analysis_engine import WORKFLOW

CLOUD_WORKFLOWS={'unsigned':'visual-xcode-studio-device-v2.yml','signed':'visual-xcode-studio-signing-v3.yml'}
RUNNERS=('macos-latest','macos-15','macos-26')

def options(runner='macos-latest',xcode='default'):
    if runner not in RUNNERS or not re.fullmatch(r'default|\d{1,2}(?:\.\d{1,2}){1,2}',xcode): raise ValueError('Invalid runner or Xcode selection')
    return runner,xcode

def template(kind):
    if kind=='unsigned': return WORKFLOW
    if kind=='signed': return Path(__file__).with_name('signed_workflow.yml').read_text(encoding='utf-8')
    raise ValueError('Invalid build kind')

def candidates(root):
    """Associate shared schemes with their project/workspace; targets are hints, not xcodebuild results."""
    from project_tools import discover
    import xml.etree.ElementTree as ET
    root=Path(root); projects,_=discover(root); result=[]
    for name in projects:
        p=root/name; scheme_paths=list((p/'xcshareddata'/'xcschemes').glob('*.xcscheme'))
        if p.suffix=='.xcworkspace':
            # Only directly referenced project containers; no escaping the imported copy.
            try:
                tree=ET.parse(p/'contents.xcworkspacedata')
                for ref in tree.iter('FileRef'):
                    loc=ref.get('location','')
                    if loc.startswith('group:') or loc.startswith('container:'):
                        proj=(p.parent/loc.split(':',1)[1]).resolve()
                        if proj.is_relative_to(root.resolve()) and proj.suffix=='.xcodeproj':scheme_paths+=list((proj/'xcshareddata'/'xcschemes').glob('*.xcscheme'))
            except (OSError,ET.ParseError): pass
        for s in sorted(set(scheme_paths)):
            targets=[]
            try:
                for ref in ET.parse(s).iter('BuildableReference'):
                    target=ref.get('BlueprintName')
                    if target and target not in targets:targets.append(target)
            except (OSError,ET.ParseError):pass
            result.append((name,s.stem,targets))
    from xcodegen_support import specs, spec_info
    for spec in specs(root):
        try:info=spec_info(root/spec)
        except OSError:continue
        for scheme in info['schemes']:result.append((spec,scheme,list(info['apps'])))
    return result

def check_selection(root, project, scheme):
    root=Path(root).resolve(); p=(root/project).resolve()
    from xcodegen_support import is_spec
    buildable=(p.is_dir() and p.suffix in ('.xcodeproj','.xcworkspace')) or (p.is_file() and is_spec(p))
    if Path(project).is_absolute() or not p.is_relative_to(root) or not buildable or not scheme.strip():raise ValueError('Select a project/workspace (or XcodeGen project.yml) inside the working copy and a scheme')
    if any(c in project+scheme for c in '\r\n\x00'):raise ValueError('Invalid project or scheme')

def reviewed_files(root):
    files,blocked=inventory(root)
    allowed=[]
    for p in files:
        if p.parts[0].lower()=='.github':blocked.append(p.as_posix())
        else:allowed.append(p)
    return allowed,blocked

def freeze(root,files,kind):
    tmp=tempfile.TemporaryDirectory(prefix='vxs-cloud-')
    try:
        dest=Path(tmp.name); root=Path(root).resolve()
        for rel in files:
            source=root/rel
            if not source.resolve().is_relative_to(root) or source.is_symlink():raise ValueError('Unsafe snapshot path')
            p=dest/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,p)
        workflow=Path('.github/workflows')/CLOUD_WORKFLOWS[kind]; p=dest/workflow;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(template(kind),encoding='utf-8')
        return tmp,[*files,workflow]
    except Exception:tmp.cleanup();raise

class GitHub:
    def __init__(self,gh='gh',run=subprocess.run):self.gh=gh;self.run=run
    def cmd(self,args,body=None,secret=False):
        p=self.run([self.gh,*args],input=body,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=180,env={**os.environ,'GH_PROMPT_DISABLED':'1','GH_HOST':'github.com'})
        if p.returncode:raise RuntimeError('GitHub secret upload failed (details withheld)' if secret else (p.stderr or 'GitHub command failed').strip())
        return p.stdout
    def repo_info(self,repo,create=False):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):raise ValueError('Expected owner/name')
        self.cmd(['auth','status','--hostname','github.com'])
        if create:self.cmd(['repo','create',repo,'--private','--add-readme'])
        data=json.loads(self.cmd(['repo','view',repo,'--json','defaultBranchRef,isPrivate,nameWithOwner']))
        if data['nameWithOwner'].casefold()!=repo.casefold():raise RuntimeError('Repository identity mismatch')
        branch=(data.get('defaultBranchRef') or {}).get('name')
        if not branch:raise RuntimeError('Empty repository: initialize a default branch or create a new private repository through Studio')
        return data,branch
    def install(self,repo,branch,kind):
        path='.github/workflows/'+CLOUD_WORKFLOWS[kind]; endpoint='repos/'+repo+'/contents/'+path
        # List directory via git tree to distinguish absence from authentication/API errors.
        tree=json.loads(self.cmd(['api','repos/'+repo+'/git/trees/'+quote(branch,safe='')+'?recursive=1']))
        if tree.get('truncated'):raise RuntimeError('Repository tree truncated; cannot safely register workflow')
        if any(x.get('path')==path for x in tree['tree']):
            existing=json.loads(self.cmd(['api',endpoint+'?ref='+quote(branch,safe='')]))
            if base64.b64decode(existing['content'])!=template(kind).encode():raise RuntimeError('Existing workflow differs; refusing to overwrite it')
            return
        self.cmd(['api','--method','PUT',endpoint,'--input','-'],json.dumps({'message':'Register Visual Xcode Studio build workflow','content':base64.b64encode(template(kind).encode()).decode(),'branch':branch}))
    def signing_secrets(self,repo,cert,profile,password,extensions=()):
        data,_=self.repo_info(repo)
        if not data['isPrivate']:raise ValueError('Signing requires a private repository')
        self.cmd(['api','repos/'+repo+'/environments/ios-signing']) # must already exist; do not weaken protections
        values=signing_values(cert,profile,password,extensions)
        for name,value in values.items():
            try:self.cmd(['secret','set',name,'--repo',repo,'--env','ios-signing'],value,secret=True)
            except Exception:raise RuntimeError('Secret update stopped at '+name+'; earlier secrets may have changed. Re-enter all signing files before signing.') from None
        if 'IOS_EXTENSION_PROFILES_BASE64' not in values:
            # stale extension profiles from an earlier upload must not be used with a new main profile
            try:self.cmd(['secret','delete','IOS_EXTENSION_PROFILES_BASE64','--repo',repo,'--env','ios-signing'])
            except Exception:pass

def extension_profiles_value(paths):
    """ZIP several extension .mobileprovision files into one base64 secret value."""
    import io, zipfile
    paths=[Path(p) for p in paths]
    if any(p.suffix.lower()!='.mobileprovision' or not p.is_file() or not 0<p.stat().st_size<=64*1024 for p in paths):
        raise ValueError('Select .mobileprovision files for the app extensions')
    if len({p.name for p in paths})!=len(paths):raise ValueError('Extension profiles need distinct file names')
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in paths:z.writestr(p.name,p.read_bytes())
    value=base64.b64encode(buf.getvalue()).decode()
    if len(value)>48*1024:raise ValueError('Extension profiles exceed the 48 KB GitHub secret limit; remove unneeded profiles')
    return value

def signing_values(cert,profile,password,extensions=()):
    cert=Path(cert);profile=Path(profile)
    if cert.suffix.lower() not in ('.p12','.pfx') or profile.suffix.lower()!='.mobileprovision':raise ValueError('Select a .p12/.pfx certificate and .mobileprovision profile')
    if not cert.is_file() or not profile.is_file() or any(not 0<p.stat().st_size<=36*1024 for p in (cert,profile)):raise ValueError('Signing files missing or exceed GitHub secret size limit')
    if not isinstance(password,str) or len(password.encode())>48*1024 or '\x00' in password or '\n' in password or '\r' in password:raise ValueError('Invalid certificate password')
    values={'IOS_CERTIFICATE_BASE64':base64.b64encode(cert.read_bytes()).decode(),'IOS_CERTIFICATE_PASSWORD':password,'IOS_PROFILE_BASE64':base64.b64encode(profile.read_bytes()).decode()}
    if extensions:
        if any(Path(p).resolve()==profile.resolve() for p in extensions):raise ValueError('Do not repeat the main app profile in the extension list')
        values['IOS_EXTENSION_PROFILES_BASE64']=extension_profiles_value(extensions)
    return values

def submit(snapshot,files,repo,project,scheme,kind,destination,bundle='',runner='macos-latest',xcode='default',create=False,gh='gh',notify=lambda _:None,client=None,publisher=publish,builder=pipeline):
    options(runner,xcode);check_selection(snapshot,project,scheme)
    if kind not in CLOUD_WORKFLOWS:raise ValueError('Invalid build kind')
    if kind=='signed' and not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',bundle):raise ValueError('Explicit bundle ID required')
    api=client or GitHub(gh); notify('Checking repository and default branch')
    data,default=api.repo_info(repo,create)
    if kind=='signed':
        if not data['isPrivate']:raise ValueError('Signing requires a private repository')
        api.cmd(['api','repos/'+repo+'/environments/ios-signing'])
    notify('Registering workflow on '+default);api.install(repo,default,kind)
    branch='visual-xcode/'+uuid.uuid4().hex
    notify('Publishing reviewed snapshot to '+branch);local_sha=publisher(snapshot,repo,branch,files,gh_auth=True,return_sha=True)
    sha=api.cmd(['api','repos/'+repo+'/git/ref/heads/'+branch,'--jq','.object.sha']).strip()
    if not re.fullmatch(r'[0-9a-f]{40}',sha) or sha!=local_sha:raise RuntimeError('Remote branch does not match the reviewed local commit')
    notify('Snapshot commit '+sha)
    return builder(repo,branch,project,scheme,kind,destination,bundle,gh=gh,notify=notify,workflow_override=CLOUD_WORKFLOWS[kind],runner=runner,xcode=xcode,expected_sha=sha)
