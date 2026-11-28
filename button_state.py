"""Small allowlisted interpreter for literal state mutations. No Swift execution."""
import re, json
from source_tools import tokens, mask

def simulate(fragment, scoped, lookup, end_group, locals=None):
    locals=locals or {}
    m=mask(fragment)
    head=re.match(r'Button\s*\(',m)
    if not head:return None
    end=end_group(m,head.end()-1)
    if end is None or not re.fullmatch(r'\s*"[^"\\\n]*"\s*',fragment[head.end():end-1]):return None
    opening=re.match(r'\s*\{',m[end:])
    if not opening:return None
    start=end+opening.end()-1; stop=end_group(m,start)
    if stop is None:return None
    # Refuse additional closures and modifiers: they can alter runtime behaviour.
    if m[stop:].strip():return None
    body=fragment[start+1:stop-1]
    # Keep strings intact while stripping comments; split only outside literals.
    chars=list(body); protected=set()
    for a,b,k in tokens(body):
        if k=='comment':chars[a:b]=['\n' if c=='\n' else ' ' for c in body[a:b]]
        elif k=='string':protected.update(range(a,b))
    clean=''.join(chars); parts=[]; prev=0
    for i,c in enumerate(clean):
        if c in ';\n' and i not in protected:parts.append(clean[prev:i].strip());prev=i+1
    parts.append(clean[prev:].strip()); updates={}
    for stmt in filter(None,parts):
        match=re.fullmatch(r'(?:self\.)?([A-Za-z_]\w*)\s*(?:\.toggle\(\s*\)|([+\-]?=)\s*(.+))',stmt)
        if not match:return None
        name,op,rhs=match.groups()
        if name in locals:return None
        # Only declared local @State variables are eligible.
        from state_engine import initial
        original=initial(scoped,name)
        if original is None:return None
        value=updates.get(name,lookup(name))
        if value is None:value=original
        if op is None:
            if type(value) is not bool:return None
            new=not value
        else:
            from expression_engine import evaluate
            def current(n):
                if n in locals:return locals[n]
                if n in updates:return updates[n]
                if initial(scoped,n) is None:return None
                v=lookup(n)
                return initial(scoped,n) if v is None else v
            literal=evaluate(rhs,current)
            if type(original) is float and type(literal) is int:literal=float(literal)
            if type(literal) is not type(original):return None
            if op=='=':new=literal
            elif type(value) is float:new=value+literal if op=='+=' else value-literal
            else:return None
        from expression_engine import bounded
        if not bounded(new):return None
        updates[name]=new
    return updates or None
