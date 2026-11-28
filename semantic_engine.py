"""Read-only compiler-resolved reference inspection for a selected Swift module."""
import re, shutil, subprocess, tempfile
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class Reference:
    symbol: str
    source: str
    line: int
    column: int
    target: str
    target_line: int
    target_column: int

# AST format is compiler-version dependent. Only accept explicitly located references.
def parse_references(dump, paths):
    aliases={str(Path(p).resolve()).replace('\\','/'): name for p,name in paths.items()}
    def loc(value):
        m=re.fullmatch(r'(.+):(\d+):(\d+)',value.replace('\\','/'))
        if not m:return None
        name=aliases.get(m[1]);return (name,int(m[2]),int(m[3])) if name else None
    rows=set()
    for line in dump.splitlines():
        if not re.match(r'\s*\((?:declref_expr|member_ref_expr|subscript_expr|overloaded_decl_ref_expr)\b',line):continue
        if re.match(r'\s*\(\w+\s+implicit\b',line):continue
        a=re.search(r'\blocation=(.+?)\s+range=',line)
        b=re.search(r'\bdecl="([^"\n]+)"',line)
        if not a or not b or '@' not in b[1]:continue
        symbol,target=b[1].rsplit('@',1);s=loc(a[1]);t=loc(target)
        if s and t:rows.add(Reference(symbol,*s,*t))
    return sorted(rows,key=lambda r:(r.symbol,r.source,r.line,r.column,r.target))

def inspect_module(sources, compiler=None, timeout=90):
    executable=compiler or shutil.which('swiftc')
    if not executable:raise RuntimeError('Install the Swift toolchain and ensure swiftc is on PATH.')
    if not sources:raise ValueError('Select at least one Swift source file.')
    if len(sources)>100:raise ValueError('Select at most 100 Swift files per analysis.')
    with tempfile.TemporaryDirectory(prefix='vxs-semantic-') as temp:
        paths={}; root=Path(temp)
        for i,(name,source) in enumerate(sources.items()):
            # Preserve basename; duplicate names are not valid within a Swift module.
            p=root/str(i)/Path(name).name;p.parent.mkdir();p.write_text(source,encoding='utf-8');paths[str(p)]=name
        import time
        deadline=time.monotonic()+timeout
        rows=set();diagnostics=[]
        for primary in paths:
            args=[executable,'-frontend','-typecheck','-dump-ast','-module-name','StudioInspection','-primary-file',primary,*[p for p in paths if p!=primary]]
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('Module analysis exceeded its time limit.')
            result=subprocess.run(args,cwd=temp,capture_output=True,encoding='utf-8',errors='replace',timeout=remaining)
            output=result.stderr
            for p,name in paths.items():output=output.replace(p,name)
            if output:diagnostics.append(output)
            if result.returncode!=0:return False,[], '\n'.join(diagnostics)
            rows.update(parse_references(result.stdout+'\n'+result.stderr,paths))
        return True,sorted(rows,key=lambda r:(r.symbol,r.source,r.line,r.column,r.target)), '\n'.join(diagnostics)
