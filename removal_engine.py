"""Reviewed lexical removal of simple private Swift functions."""
import re, difflib

def candidates(files, mask, end_group):
    """Private functions referenced nowhere else (same rules as before, computed in linear time)."""
    from collections import Counter
    # \bname\b occurrences of a \w+ name are exactly the maximal \w+ runs equal to it.
    counts=Counter()
    for src,_ in files.values():counts.update(re.findall(r'\w+',src))
    conditional=re.compile(r'(?m)^\s*#(?:if|elseif|else|endif)\b')
    result=[]
    for p,(s,m) in files.items():
        matches=list(re.finditer(r'(?m)^[ \t]*private[ \t]+func[ \t]+(\w+)[ \t]*\(',m))
        # Refuse attributes, multiline signatures, conditional compilation and ambiguous bodies.
        if not matches or conditional.search(m):continue
        for a in matches:
            name=a.group(1)
            j=a.start()
            while j>0 and m[j-1].isspace():j-=1
            prev=m[m.rfind('\n',0,j)+1:j].strip()
            if prev.startswith('@'): continue
            endline=m.find('\n',a.end()); endline=len(m) if endline<0 else endline
            brace=m.find('{',a.end(),endline)
            if brace<0: continue
            end=end_group(m,brace)
            if end is None: continue
            nl=m.find('\n',end)
            if m[end:nl if nl>=0 else len(m)].strip(): continue
            # Count raw source matches too, including selectors, strings and comments.
            if counts[name]==1: result.append((p,a.start(),end,name))
    return result

def plan(files, selected):
    changes={}
    for p,a,b,name in selected:
        changes.setdefault(p,[]).append((a,b))
    out={}
    for p,ranges in changes.items():
        s=files[p][0]; new=s; last=len(s)
        for a,b in sorted(ranges,reverse=True):
            if not 0<=a<b<=last: raise ValueError('Overlapping edits')
            new=new[:a]+new[b:];last=a
        out[p]=(s,new)
    return out

def diff(changes):
    return ''.join(''.join(difflib.unified_diff(a.splitlines(True),b.splitlines(True),fromfile=str(p)+' before',tofile=str(p)+' after')) for p,(a,b) in changes.items())

def apply(changes, prepared=None, exact=None):
    """Stage every replacement before writing; restore exact original bytes on failure.

    Individual replacements are atomic, not the entire multi-file transaction.
    External concurrent writers and process termination are not fully preventable.
    """
    import os, stat, tempfile
    from pathlib import Path
    staged=[]; committed=[]; seen=set()
    def stage(path, data, mode):
        fd, name=tempfile.mkstemp(prefix='.vxs-edit-', dir=path.parent)
        temp=Path(name)
        try:
            with os.fdopen(fd,'wb') as f:
                f.write(data); f.flush(); os.fsync(f.fileno())
            os.chmod(temp,stat.S_IMODE(mode))
            return temp
        except BaseException:
            temp.unlink(missing_ok=True); raise
    def check(path, original, identity):
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or path.resolve()!=path or (info.st_dev,info.st_ino)!=identity or path.read_bytes()!=original:
            raise ValueError('Source changed; reopen review: '+str(path))
    try:
        for raw,(old,new) in changes.items():
            path=Path(os.path.abspath(raw))
            if path in seen:raise ValueError('Duplicate edit path')
            seen.add(path)
            info=path.lstat()
            if not stat.S_ISREG(info.st_mode) or path.resolve()!=path:
                raise ValueError('Only regular non-symlink files may be edited')
            original=path.read_bytes()
            if original.decode('utf-8').replace('\r\n','\n').replace('\r','\n')!=old:
                raise ValueError('Source changed; reopen review')
            from source_buffer import replacement_bytes
            replacement=replacement_bytes(original,new)
            if exact is not None:
                from source_buffer import normalized
                expected,replacement=exact[path]
                if original!=expected or normalized(replacement)!=new:raise ValueError('Source bytes changed; reopen review')
            identity=(info.st_dev,info.st_ino)
            backup=stage(path,original,info.st_mode)
            try: pending=stage(path,replacement,info.st_mode)
            except BaseException:
                backup.unlink(missing_ok=True);raise
            staged.append((path,original,identity,replacement,backup,pending))
        for path,original,identity,*_ in staged:check(path,original,identity)
        if prepared: prepared(staged)
        for item in staged:
            path,original,identity,replacement,backup,pending=item
            check(path,original,identity)
            os.replace(pending,path);committed.append(item)
    except BaseException as failure:
        recovery=[]
        for path,original,identity,replacement,backup,pending in reversed(committed):
            try:
                if path.is_symlink() or path.resolve()!=path or path.read_bytes()!=replacement:
                    raise ValueError('External modification detected')
                os.replace(backup,path)
            except Exception as error:
                recovery.append((backup,path,error))
        if recovery:
            # Keep the original bytes available for manual recovery.
            retained={b for b,_,_ in recovery}
            for *_,backup,pending in staged:
                pending.unlink(missing_ok=True)
                if backup not in retained:backup.unlink(missing_ok=True)
            staged.clear()
            raise RuntimeError('Rollback incomplete; recover original files from: '+ '; '.join(f'{b} -> {p} ({e})' for b,p,e in recovery)) from failure
        raise
    finally:
        for *_,backup,pending in staged:
            backup.unlink(missing_ok=True);pending.unlink(missing_ok=True)

    return {path:(original,replacement) for path,original,_,replacement,_,_ in staged}
