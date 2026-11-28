"""Conservative direct modifier editing, preserving modifier order and nested views."""
import re
from decimal import Decimal, InvalidOperation
from style_engine import COLORS

def spans(fragment, mask, end_group):
    m=mask(fragment); start=re.match(r'\w+\s*',m)
    if not start: raise ValueError('Unsupported view expression.')
    i=start.end(); out=[]
    def skip(i):
        while i<len(m) and m[i].isspace(): i+=1
        return i
    while i<len(m) and m[i] in '({':
        e=end_group(m,i)
        if e is None: raise ValueError('Unbalanced view expression.')
        i=skip(e)
    while i<len(m):
        q=re.match(r'\.(\w+)\s*(?=[({])',m[i:])
        if not q: raise ValueError('Unsupported modifier chain.')
        a=i; p=i+q.end(); e=end_group(m,p)
        if e is None: raise ValueError('Unbalanced modifier.')
        arg=fragment[p+1:e-1] if m[p]=='(' else None
        i=skip(e)
        if i<len(m) and m[i]=='{':
            e=end_group(m,i)
            if e is None: raise ValueError('Unbalanced closure.')
            arg=None;i=skip(e)
        out.append((q[1],a,e,arg))
    return out

SPECS={'padding':('padding',), 'font':('font',), 'foreground':('foregroundColor','foregroundStyle'), 'background':('background',), 'frame':('frame',)}

def current(fragment, mask, end_group):
    result={}
    for key,names in SPECS.items():
        matches=[x for x in spans(fragment,mask,end_group) if x[0] in names]
        if not matches: continue
        name,a,b,arg=matches[-1]
        result[key]=arg.strip() if arg is not None and len(matches)==1 else None
    return result

def number(value,low=0,high=600):
    try: n=Decimal(value)
    except InvalidOperation: raise ValueError('Enter a finite numeric value.')
    if not n.is_finite() or not low<=n<=high: raise ValueError(f'Enter a value from {low} to {high}.')
    return format(n.normalize(),'f')

def rewrite(fragment, changes, mask, end_group):
    chain=spans(fragment,mask,end_group); edits=[]; append=[]
    for key,value in changes.items():
        if key not in SPECS: raise ValueError('Unknown property.')
        matches=[x for x in chain if x[0] in SPECS[key]]
        if len(matches)>1 or (matches and matches[0][3] is None): raise ValueError(f'{key}: multiple or closure-based modifiers; edit manually.')
        old=matches[0][3].strip() if matches else None
        name=matches[0][0] if matches else SPECS[key][0]
        if old is not None:
            valid={'padding':r'(?:\d+(?:\.\d+)?)?', 'font':r'\.(?:system\(size:\s*\d+(?:\.\d+)?\)|largeTitle|title|title2|headline|body|caption|footnote)', 'foreground':r'\.\w+', 'background':r'\.\w+', 'frame':r'(?:width|height):\s*\d+(?:\.\d+)?(?:\s*,\s*height:\s*\d+(?:\.\d+)?)?'}[key]
            if not re.fullmatch(valid,old) or (key in ('foreground','background') and old[1:] not in COLORS): raise ValueError(f'{key}: dynamic or complex modifier; edit manually.')
        if value is None: new=''
        elif key=='padding': new=f'.padding({number(value,0,100)})'
        elif key=='font': new=f'.font(.system(size: {number(value,8,48)}))'
        elif key in ('foreground','background'):
            if value not in COLORS: raise ValueError('Unsupported colour.')
            new=f'.{name}(.{value})'
        else:
            width,height=value
            args=[]
            for k,v in [('width',width),('height',height)]:
                if v: args.append(f'{k}: {number(v,1,600)}')
                elif old:
                    match=re.search(r'\b'+k+r':\s*(\d+(?:\.\d+)?)',old)
                    if match:args.append(f'{k}: {match[1]}')
            if not args: raise ValueError('Enter width or height.')
            new='.frame('+', '.join(args)+')'
        if matches: edits.append((matches[0][1],matches[0][2],new))
        elif new: append.append(new)
    for a,b,v in sorted(edits,reverse=True): fragment=fragment[:a]+v+fragment[b:]
    return fragment+''.join(append)
