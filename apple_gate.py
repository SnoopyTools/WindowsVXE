"""Exact-byte paired build validation. Receipts are user-supplied evidence, not signatures."""
import hashlib,json,zipfile,subprocess,sys,os
from source_buffer import replacement_bytes
from pathlib import Path

EXCLUDED={'.git','DerivedData','.build','__MACOSX'}
def digest(b):return hashlib.sha256(b).hexdigest()
SPEC_NAMES=('project.yml','project.yaml')

def spec_project(root,spec):
    """Relative path of the .xcodeproj XcodeGen generates for spec (from its top-level name)."""
    import re
    m=re.search(r'(?m)^name:[ \t]*["\']?([^"\'#\n]*[^"\'#\s])',(Path(root)/spec).read_text(encoding='utf-8'))
    if not m:raise ValueError('project.yml has no top-level name')
    parent=Path(spec).parent.as_posix()
    return (m.group(1)+'.xcodeproj') if parent=='.' else parent+'/'+m.group(1)+'.xcodeproj'

def snapshot(root,ignore=None):
    root=Path(root).resolve(); out={}
    for p in sorted(root.rglob('*')):
        rel=p.relative_to(root)
        if EXCLUDED.intersection(rel.parts):continue
        if ignore and (rel.as_posix()==ignore or rel.as_posix().startswith(ignore+'/')):continue
        if p.is_symlink():raise ValueError('Symlinks unsupported: '+str(rel))
        if not p.is_file():continue
        if p.name.lower().startswith('.env') or p.suffix.lower() in {'.p12','.pfx','.pem','.key','.mobileprovision','.ipa'}:raise ValueError('Sensitive file in snapshot: '+str(rel))
        if p.stat().st_size>90*1024*1024:raise ValueError('Oversized snapshot file: '+str(rel))
        out[rel.as_posix()]=p.read_bytes()
        if sum(map(len,out.values()))>256*1024*1024:raise ValueError('Snapshot exceeds 256 MB')
    return out

def prepare(root,changes,project,scheme):
    root=Path(root).resolve(); before=snapshot(root); after=dict(before)
    p=Path(project)
    container=p.suffix in {'.xcodeproj','.xcworkspace'} and any(n.startswith(p.as_posix()+'/') for n in before)
    spec=p.name in SPEC_NAMES and p.as_posix() in before
    if p.is_absolute() or '..' in p.parts or '\\' in project or ':' in project or not (container or spec):raise ValueError('Select a relative Xcode project/workspace in the snapshot')
    if not scheme.strip() or scheme.startswith('-'):raise ValueError('Invalid scheme')
    if not changes:raise ValueError('No changes')
    for path,(old,new) in changes.items():
        candidate=Path(os.path.abspath(path))
        if candidate.resolve()!=candidate or not candidate.is_file():raise ValueError('Unsafe edit path: '+str(candidate))
        rel=candidate.relative_to(root).as_posix()
        if rel not in before or before[rel].decode('utf-8').replace('\r\n','\n').replace('\r','\n')!=old:raise ValueError('Source changed: '+rel)
        after[rel]=replacement_bytes(before[rel],new)
    manifest={'version':1,'project':p.as_posix(),'scheme':scheme,'configuration':'Debug','sdk':'iphonesimulator','before':{n:digest(b) for n,b in before.items()},'after':{n:digest(b) for n,b in after.items()}}
    return manifest,before,after

def export_bundle(dest,root,changes,project,scheme):
    manifest,before,after=prepare(root,changes,project,scheme)
    if Path(dest).resolve().is_relative_to(Path(root).resolve()):raise ValueError('Save bundle outside working project')
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        for prefix,files in [('baseline',before),('proposed',after)]:
            for n,b in files.items():z.writestr(prefix+'/'+n,b)
        z.writestr('manifest.json',json.dumps(manifest,sort_keys=True))
        z.write(Path(__file__).with_name('apple_gate.py'),'apple_gate.py')
        z.write(Path(__file__).with_name('source_buffer.py'),'source_buffer.py')
        z.write(Path(__file__).with_name('apple_validation.yml'),'.github/workflows/validation.yml')
    return manifest

def verify_receipt(root,changes,manifest,receipt):
    actual,_,_=prepare(root,changes,manifest['project'],manifest['scheme'])
    if actual!=manifest or receipt.get('manifest')!=manifest:raise ValueError('Snapshot or build settings changed; validation is stale')
    if receipt.get('version')!=1 or receipt.get('baseline')!='passed' or receipt.get('proposed')!='passed':raise ValueError('Both Apple builds must pass')
    if not receipt.get('run_id') or not receipt.get('commit'):raise ValueError('Missing run metadata')
    return True

def run_pair(directory,run=subprocess.run):
    directory=Path(directory).resolve(); manifest=json.loads((directory/'manifest.json').read_text()); receipt={'version':1,'manifest':manifest,'baseline':'not-run','proposed':'not-run','run_id':os.environ.get('GITHUB_RUN_ID',''),'commit':os.environ.get('GITHUB_SHA',''),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT','')}
    project=manifest['project']; generated=None
    if Path(project).name in SPEC_NAMES:
        generated=spec_project(directory/'baseline',project)
        # The generated project must not already be part of the reviewed snapshot.
        if any(n==generated or n.startswith(generated+'/') for n in manifest['before']):generated=None
    for folder,key in [('baseline','before'),('proposed','after')]:
        root=directory/folder
        if {n:digest(b) for n,b in snapshot(root,generated).items()}!=manifest[key]:raise ValueError('Snapshot mismatch: '+folder)
    try:
        for folder in ('baseline','proposed'):
            root=directory/folder
            if {n:digest(b) for n,b in snapshot(root,generated).items()}!=manifest['before' if folder=='baseline' else 'after']:raise ValueError('Snapshot changed before build: '+folder)
            target=project
            if Path(project).name in SPEC_NAMES:
                spec_dir=root/Path(project).parent
                with (directory/(folder+'-xcodegen.log')).open('w') as log:
                    gen=run(['xcodegen','generate','--spec',Path(project).name],cwd=spec_dir,stdout=log,stderr=subprocess.STDOUT,timeout=600)
                if gen.returncode:receipt[folder]='failed';break
                target=spec_project(root,project)
            flag='-workspace' if target.endswith('.xcworkspace') else '-project'
            args=['xcodebuild',flag,target,'-scheme',manifest['scheme'],'-configuration','Debug','-sdk','iphonesimulator','-destination','generic/platform=iOS Simulator','-derivedDataPath',str(directory/('derived-'+folder)),'CODE_SIGNING_ALLOWED=NO','build']
            with (directory/(folder+'.log')).open('w') as log:
                result=run(args,cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=1500)
            if {n:digest(b) for n,b in snapshot(root,generated).items()}!=manifest['before' if folder=='baseline' else 'after']:
                receipt[folder]='failed';raise ValueError('Snapshot changed during build: '+folder)
            receipt[folder]='passed' if result.returncode==0 else 'failed'
            if result.returncode:break
    finally:(directory/'validation-receipt.json').write_text(json.dumps(receipt,indent=2))
    return receipt

if __name__=='__main__':
    r=run_pair(Path.cwd());sys.exit(0 if r['baseline']==r['proposed']=='passed' else 1)
