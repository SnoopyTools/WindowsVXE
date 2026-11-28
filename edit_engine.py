"""Conservative edits of adjacent standalone layout children."""
from preview_engine import hierarchy

def edit(source,nodes,index,operation,mask,end_group,target=None):
    if not 0<=index<len(nodes): raise ValueError('Select a control first.')
    groups=hierarchy(nodes); parent=next(p for p,k in groups.items() if index in k)
    if parent is None or nodes[parent][2] not in ('VStack','HStack','ZStack','List','Form','Section','ScrollView'):
        raise ValueError('Select a direct child of a supported layout.')
    a,b,*_=nodes[index]; siblings=groups[parent]; pos=siblings.index(index)
    m=mask(source); pa,pb,*_=nodes[parent]
    # Only accept the primary trailing closure, with plain consecutive view expressions.
    import re
    k=pa+re.match(r'\w+\s*',m[pa:]).end()
    if m[k]=='(': k=end_group(m,k)
    if k is None: raise ValueError('Unsupported layout syntax.')
    while k<len(m) and m[k].isspace(): k+=1
    if k>=len(m) or m[k]!='{': raise ValueError('Unsupported layout syntax.')
    end=end_group(m,k)
    if not end: raise ValueError('Unbalanced layout.')
    cursor=k+1
    for i in siblings:
        x,y,*_=nodes[i]
        if x<cursor or y>=end or source[cursor:x].strip(): raise ValueError('Layout contains conditional, commented or unsupported code; edit manually.')
        cursor=y
    if source[cursor:end-1].strip(): raise ValueError('Layout contains unsupported code.')
    if operation=='duplicate':
        indent=source[source.rfind('\n',0,a)+1:a]
        if indent.strip(): indent='    '
        return source[:b]+'\n'+indent+source[a:b]+source[b:]
    if operation=='up': target=siblings[pos-1] if pos else index
    if operation=='down': target=siblings[pos+1] if pos+1<len(siblings) else index
    if target not in siblings: raise ValueError('Move within the same layout only.')
    if target==index:return source
    dest=siblings.index(target); fragments=[source[nodes[i][0]:nodes[i][1]] for i in siblings]; fragments.insert(dest,fragments.pop(pos))
    out=source
    for i,fragment in reversed(list(zip(siblings,fragments))):
        x,y,*_=nodes[i];out=out[:x]+fragment+out[y:]
    return out
