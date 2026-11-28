"""Conservative compiler-index gate for reviewed source deletions.
Index coverage is not proof of runtime reachability or coverage of other targets.
"""
from pathlib import Path
import hashlib,re,difflib
from remote_index_window import load_index
from resource_guard import check_resources

SUFFIXES={'.swift','.m','.mm','.h','.c','.cpp','.cc','.hpp'}

def offset(text,line,column):
    lines=text.splitlines(keepends=True)
    if not 1<=line<=len(lines):raise ValueError('Invalid compiler line')
    raw=lines[line-1].encode('utf-8')
    if not 1<=column<=len(raw):raise ValueError('Invalid compiler column')
    return sum(map(len,lines[:line-1]))+len(raw[:column-1].decode('utf-8'))

def verify(root,index_path,changes):
    root=Path(root).resolve(); hashes,valid,rows=load_index(index_path,root)
    sources={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p.suffix.lower() in SUFFIXES and '.git' not in p.relative_to(root).parts}
    missing=sources-set(hashes)
    if missing:raise ValueError('Index does not cover all project source files: '+', '.join(sorted(missing)[:10]))
    if not all(valid.values()):raise ValueError('Index is stale; rebuild before removing code.')
    removed={}; texts={}
    for p,(old,new) in changes.items():
        rel=Path(p).resolve().relative_to(root).as_posix()
        if rel not in hashes or (root/rel).read_text(encoding='utf-8')!=old:raise ValueError('Changed file not covered by current index: '+rel)
        # Only deletion edits are accepted. Ambiguous alignment is conservative:
        # a declaration is checked whenever the diff removes any part of its name.
        spans=[]
        for tag,a,b,c,d in difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes():
            if tag not in ('equal','delete'):raise ValueError('Semantic review supports deletion-only changes.')
            if tag=='delete':spans.append((a,b))
        removed[rel]=spans
    def location(r):
        rel=r['file'];text=texts.setdefault(rel,(root/rel).read_text(encoding='utf-8')) if rel not in texts else texts[rel]
        return offset(text,r['line'],r['column'])
    def gone(r):
        pos=location(r); name=re.match(r'[^\W\d]\w*',r['name']);end=pos+len(name.group()) if name else pos+1
        spans=removed.get(r['file'],[])
        if any(a<end and pos<b for a,b in spans):
            if not any(a<=pos and end<=b for a,b in spans):
                raise ValueError('Ambiguous partial indexed occurrence deletion: '+r['name'])
            return True
        return False
    declarations=[r for r in rows if r['roles']&3 and r['file'] in removed and gone(r)]
    deleted={r['usr'] for r in declarations}
    # Protect indexed declarations beyond the lexical private-function candidates.
    names={m.group() for r in declarations if (m:=re.match(r'[^\W\d]\w*',r['name']))}
    check_resources(root,names)
    conflicts=[r for r in rows if r['usr'] in deleted and not gone(r)]
    if conflicts:
        raise ValueError('Compiler index reports surviving occurrences of deleted declarations:\n'+'\n'.join(f"{r['name']} — {r['file']}:{r['line']}" for r in conflicts[:20]))
    return len(deleted)
