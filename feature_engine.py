"""Conservative lexical feature review, not compiler-resolved refactoring."""
import re
from analysis_engine import references

def review(files, symbols, path, start, end, masked):
    names=set(re.findall(r'\b(\w+)\b',masked[start:end]))
    rows=[]
    for kind,name,p,offset,line in symbols:
        if name not in names or (p==path and start<=offset<end): continue
        hits=references(files,name)
        external=[h for h in hits if not (h[0]==path and start<=h[2]<end)]
        # Never automatically delete declarations on lexical evidence.
        rows.append((kind,name,p,line,len(external),hits))
    return rows

def binding_destinations(source, masked):
    # Simple sheet/fullScreenCover with literal boolean binding and direct view.
    pattern=r'\.(?:sheet|fullScreenCover)\s*\(\s*isPresented\s*:\s*\$(\w+)\s*\)\s*\{\s*(\w+)\s*\('
    return [(m.group(1),m.group(2)) for m in re.finditer(pattern,masked)]

def button_destination(fragment, bindings, screens):
    assignments=re.findall(r'\b(\w+)\s*=\s*true\b',fragment)
    candidates={view for state,view in bindings if state in assignments and view in screens}
    return next(iter(candidates)) if len(candidates)==1 else None
