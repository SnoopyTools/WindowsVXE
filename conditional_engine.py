"""Conservative literal Boolean conditional rendering; never evaluates Swift."""
import re
from source_tools import mask

def closing(m,start):
    depth=0
    for i in range(start,len(m)):
        if m[i]=='{': depth+=1
        elif m[i]=='}':
            depth-=1
            if depth==0:return i+1
    return None

def visible_conditionals(source,nodes,indices,scope,lookup, *, advanced=False, defer_rows=True, active_row=None):
    m=mask(source); lo,hi=scope or (0,len(m)); hidden=[]; consumed=set()
    row_spans=[]
    if advanced and defer_rows:
        from list_engine import row_spans_for
        row_spans=[(a,b) for a,b in row_spans_for(m) if active_row is None or (active_row[0]<=a and b<=active_row[1])]
    # Recognise only direct Boolean identifiers, negation and Boolean literals.
    pattern=r'(?<![\w#])if\s+([^{};\n]+)\{' if advanced else r'(?<![\w#])if\s+(!\s*)?([A-Za-z_]\w*)\s*\{'
    for match in re.finditer(pattern,m[lo:hi]):
        start=lo+match.start(); opening=lo+match.end()-1
        if start in consumed or any(a<=start<b for a,b in row_spans):continue
        end=closing(m,opening)
        if end is None or end>hi:continue
        if advanced:
            from expression_engine import evaluate
            value=evaluate(source[lo+match.start(1):lo+match.end(1)],lookup)
        else:
            name=match[2]; value={'true':True,'false':False}.get(name)
            if name not in ('true','false'):value=lookup(name)
            if match[1] and type(value) is bool:value=not value
        branches=[(opening+1,end-1,value)]
        cursor=end
        while True:
            tail=re.match(r'\s*else\s+(if\s+([^{};\n]+)\{)',m[cursor:hi]) if advanced else None
            if tail:
                consumed.add(cursor+tail.start(1))
                op=cursor+tail.end()-1; finish=closing(m,op)
                if finish is None or finish>hi:break
                val=evaluate(source[cursor+tail.start(2):cursor+tail.end(2)],lookup)
                branches.append((op+1,finish-1,val));cursor=finish;continue
            tail=re.match(r'\s*else\s*\{',m[cursor:hi])
            if tail:
                op=cursor+tail.end()-1;finish=closing(m,op)
                if finish is not None and finish<=hi:branches.append((op+1,finish-1,True));cursor=finish
            break
        if re.match(r'\s*else\b',m[cursor:hi]):continue
        selected=False; uncertain=False; pending=[]
        for a,b,val in branches:
            if selected:pending.append((a,b))
            elif type(val) is not bool:uncertain=True;break
            elif val:selected=True
            else:pending.append((a,b))
        if not uncertain:hidden.extend(pending)
    return [i for i in indices if not any(a<=nodes[i][0] and nodes[i][1]<=b for a,b in hidden)]
