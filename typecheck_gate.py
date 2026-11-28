"""Strict before/after Swift module validation on isolated copies.
Does not run project code or claim Apple SDK/target coverage.
"""
from pathlib import Path
import shutil, subprocess, tempfile
from dataclasses import dataclass

@dataclass(frozen=True)
class Result:
    status: str
    diagnostics: str


def validate(root, changes, compiler=None, timeout=60):
    root=Path(root).resolve()
    compiler=compiler or shutil.which('swiftc')
    if not compiler:return Result('unavailable','Swift compiler not found.')
    files={}
    for p in sorted(root.rglob('*.swift')):
        if any(x in {'.git','.build','DerivedData'} for x in p.relative_to(root).parts):continue
        if p.is_symlink() or not p.resolve().is_relative_to(root):raise ValueError('Source outside working copy')
        files[p.resolve()]=p.read_bytes()
    if not files or len(files)>100:return Result('unavailable','Select a single module with 1–100 Swift files.')
    proposed=dict(files)
    for p,(old,new) in changes.items():
        p=Path(p).resolve()
        if p not in files:raise ValueError('Edit outside checked Swift module')
        if files[p].decode('utf-8').replace('\r\n','\n').replace('\r','\n')!=old:raise ValueError('Source changed; reopen review.')
        proposed[p]=new.encode('utf-8')
    if len({p.name.casefold() for p in files})!=len(files):return Result('unavailable','Duplicate source basenames; select a single module.')
    if sum(map(len,files.values()))>16*1024*1024:return Result('unavailable','Module exceeds 16 MB limit.')
    def check(snapshot):
        with tempfile.TemporaryDirectory(prefix='vxs-typecheck-') as d:
            paths=[]
            for p,content in snapshot.items():
                dest=Path(d)/p.relative_to(root);dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(content);paths.append(str(dest))
            r=subprocess.run([compiler,'-typecheck','-module-name','StudioValidation',*paths],cwd=d,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
            return r.returncode,(r.stdout+r.stderr).replace(d,'<working-copy>')
    try:
        code,detail=check(files)
        if code:return Result('baseline-failed',detail)
        code,detail=check(proposed)
        return Result('failed' if code else 'passed',detail)
    except (OSError,subprocess.TimeoutExpired) as e:return Result('unavailable',str(e))
