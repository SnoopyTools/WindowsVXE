"""Conservative, read-only recursive suggestions for simple private functions."""
import re
from pathlib import Path
from feature_discovery import discover
from source_tools import mask
from resource_guard import check_resources
from batch_removal import plan


def boundary(text, line, name):
    lines=text.splitlines(); masked=mask(text).splitlines()
    if not 1 <= line <= len(lines): return None
    # Only unadorned private functions; reject attributes, conditional compilation,
    # multiline signatures and ambiguous same-line trailing code.
    if any(x.lstrip().startswith(('#','@')) for x in lines): return None
    m=re.fullmatch(r'\s*private\s+func\s+('+re.escape(name)+r')\s*\([^{}]*\)\s*[^{}]*\{(.*)',masked[line-1])
    if not m or '/*' in lines[line-1]: return None
    depth=1
    for i in range(line-1,len(lines)):
        if '/' in lines[i]: return None
        body=m.group(2) if i==line-1 else masked[i]
        for j,c in enumerate(body):
            if c=='{': depth+=1
            elif c=='}':
                depth-=1
                if depth==0:
                    if body[j+1:].strip(): return None
                    return line,i+1
    return None


def screen_boundary(text, line, name):
    """Recognise only simple top-level, private screen types; fail closed."""
    # The lightweight lexer cannot prove boundaries with regexes, interpolation,
    # multiline strings or conditional compilation. Exclude those files entirely.
    if any(c in text for c in ('/', '#', '\\', '"""')): return None
    lines=text.splitlines(); masked=mask(text).splitlines()
    if not 1 <= line <= len(lines): return None
    prefix='\n'.join(masked[:line-1])
    if prefix.count('{') != prefix.count('}'): return None
    # An attribute may be on a preceding line, including with blank lines.
    if any(x.lstrip().startswith('@') for x in masked[:line-1]): return None
    pattern=r'\s*private\s+(?:(?:final\s+)?class|struct)\s+'+re.escape(name)+r'\s*:\s*(?:SwiftUI\.View|View|UIKit\.UIViewController|UIViewController|UITableViewController|UICollectionViewController)\s*\{(.*)'
    m=re.fullmatch(pattern,masked[line-1])
    if not m: return None
    depth=1
    for i in range(line-1,len(lines)):
        body=m.group(1) if i==line-1 else masked[i]
        for j,c in enumerate(body):
            if c=='{': depth+=1
            elif c=='}':
                depth-=1
                if depth==0:
                    if body[j+1:].strip(): return None
                    return line,i+1
    return None


def suggest(root,index,selections,include_screens=False):
    root=Path(root).resolve(); selected=list(selections); added=[]
    while True:
        rows=discover(root,index,selected)
        candidates=[]
        for kind,name,file,line,column,usr in rows:
            if kind!='Potential orphan (review only)' or not file.endswith('.swift'): continue
            identifier=name.split('(')[0]
            if not re.fullmatch(r'[A-Za-z_]\w*',identifier): continue
            if sum(r[0]==kind and r[-1]==usr for r in rows)!=1: continue
            source=(root/file).read_text(encoding='utf-8')
            bounds=boundary(source,line,identifier)
            is_screen=False
            if not bounds and include_screens:
                bounds=screen_boundary(source,line,identifier)
                is_screen=bool(bounds)
            if not bounds: continue
            a,b=bounds
            if any(f==file and a<=y and x<=b for f,x,y in selected): continue
            try: check_resources(root,{identifier})
            except ValueError: continue
            if is_screen:
                # Check every indexed member, not merely the enclosing type.
                try: plan(root,selected+[(file,a,b)],index)
                except ValueError: continue
            candidates.append((file,a,b))
        if not candidates: return added
        for f,a,b in sorted(set(candidates)):
            if any(g==f and a<=y and x<=b for g,x,y in selected): continue
            selected.append((f,a,b));added.append((f,a,b))
