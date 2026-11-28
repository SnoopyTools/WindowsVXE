"""Retarget simple static NavigationLink destinations without changing labels or modifiers."""
import re

def retarget(fragment, destination, names, mask, end_group):
    if destination not in names or names.count(destination)!=1 or not re.fullmatch(r'[A-Za-z_]\w*',destination):
        raise ValueError('Choose an unambiguous screen declaration.')
    m=mask(fragment)
    start=re.match(r'NavigationLink\s*\(',m)
    if not start: raise ValueError('Select a static NavigationLink.')
    a=start.end()-1; b=end_group(m,a)
    if not b: raise ValueError('Unbalanced link.')
    # Support a literal label followed by a single zero-argument destination closure.
    k=b
    while k<len(m) and m[k].isspace(): k+=1
    if k<len(m) and m[k]=='{' and re.fullmatch(r'\s*"[^"\\\n]*"\s*',fragment[a+1:b-1]):
        e=end_group(m,k)
        if not e: raise ValueError('Unbalanced destination.')
        base=k+1; part=m[base:e-1]
        match=re.fullmatch(r'\s*([A-Za-z_]\w*)\s*\(\s*\)\s*',part)
    else:
        # NavigationLink("Label", destination: Screen())
        base=a+1; part=m[base:b-1]
        match=re.fullmatch(r'\s*"\s*"\s*,\s*destination\s*:\s*([A-Za-z_]\w*)\s*\(\s*\)\s*',part)
        # Mask implementations may replace quotes; match literal prefix in original instead.
        if not match:
            prefix=re.match(r'\s*"[^"\\\n]*"\s*,\s*destination\s*:\s*',fragment[base:b-1])
            if prefix:
                base+=prefix.end(); match=re.fullmatch(r'([A-Za-z_]\w*)\s*\(\s*\)\s*',m[base:b-1])
    if not match or match.group(1) not in names or names.count(match.group(1))!=1:
        raise ValueError('Only unambiguous static zero-argument destinations are supported.')
    x,y=match.span(1); return fragment[:base+x]+destination+fragment[base+y:]
