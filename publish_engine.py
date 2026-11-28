"""Publish a reviewed snapshot to a NEW branch, require branch nonexistence."""
import hashlib, re, shutil, subprocess, tempfile
from pathlib import Path

def inventory(root):
    files=[]; blocked=[]
    for p in sorted(Path(root).rglob('*')):
        rel=p.relative_to(root)
        if any(x in {'.git','DerivedData','.build','__MACOSX'} for x in rel.parts): continue
        if p.is_symlink(): blocked.append(rel.as_posix()); continue
        if not p.is_file(): continue
        if p.name.lower().startswith('.env') or p.suffix.lower() in {'.p12','.pfx','.pem','.key','.mobileprovision','.ipa'} or p.stat().st_size>=100*1024*1024:
            blocked.append(rel.as_posix()); continue
        files.append(rel)
    return files,blocked

def publish(root,repo,branch,files,run=subprocess.run,gh_auth=False,return_sha=False):
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',repo) or not re.fullmatch(r'visual-xcode/[A-Za-z0-9_-]+',branch): raise ValueError('Invalid repository or snapshot branch')
    git=shutil.which('git')
    if not git: raise RuntimeError('Install Git for Windows first.')
    with tempfile.TemporaryDirectory(prefix='vxs-publish-') as tmp:
        def cmd(*args):
            p=run([git,*(['-c','credential.helper=','-c','credential.helper=!gh auth git-credential'] if gh_auth else []),*args],cwd=tmp,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=300)
            if p.returncode: raise RuntimeError(p.stderr or p.stdout or 'Git command failed')
            return p.stdout
        remote='https://github.com/'+repo+'.git'
        if cmd('ls-remote','--heads',remote,'refs/heads/'+branch).strip(): raise RuntimeError('Branch already exists; choose a new snapshot name.')
        cmd('init','--object-format=sha1','-b',branch)
        expected={}; root=Path(root).resolve()
        for rel in files:
            rel=Path(rel)
            if rel.is_absolute() or '..' in rel.parts or not rel.parts or any(x.lower()=='.git' for x in rel.parts):raise ValueError('Unsafe publication path')
            source=root/rel
            if source.resolve()!=source or not source.is_file():raise ValueError('Unsafe publication source: '+str(rel))
            dest=Path(tmp)/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
            content=dest.read_bytes();expected[rel.as_posix()]=hashlib.sha1(b'blob '+str(len(content)).encode()+b'\x00'+content).hexdigest()
        cmd('-c','core.autocrlf=false','add','-f','--','.')
        cmd('-c','user.name=Visual Xcode Studio','-c','user.email=visual-xcode-studio@users.noreply.github.com','commit','-m','Visual Xcode Studio project snapshot')
        # Compare actual committed Git objects with the reviewed bytes. Git attributes,
        # clean filters, hooks or global newline settings must not silently change them.
        actual={}
        for record in cmd('ls-tree','-r','-z','HEAD').split('\x00'):
            if not record:continue
            metadata,name=record.split('\t',1);mode,kind,oid=metadata.split()
            if kind!='blob' or mode not in ('100644','100755'):raise RuntimeError('Unexpected committed Git object')
            actual[name]=oid
        if actual!=expected:raise RuntimeError('Committed bytes differ from reviewed snapshot; check Git attributes/filters. No push performed.')
        sha=cmd('rev-parse','HEAD').strip() if return_sha else None
        result=cmd('push','--porcelain','--force-with-lease=refs/heads/'+branch+':',remote,'HEAD:refs/heads/'+branch)
        return sha if return_sha else result

def diagnostics(log):
    out=[]
    for line in log.splitlines():
        m=re.search(r'([^\t]*?\.(?:swift|m|mm|h)):(\d+):(\d+):\s*(error|warning|note):\s*(.*)',line)
        if m:
            row=(m[4],m[1].strip(),int(m[2]),int(m[3]),m[5])
            if row not in out:out.append(row)
    return out
