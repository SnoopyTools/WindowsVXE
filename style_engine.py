"""Literal SwiftUI modifiers only; not a Swift evaluator."""
import re
COLORS={'red':'#ff453a','blue':'#0a84ff','green':'#30d158','white':'#ffffff','black':'#000000','orange':'#ff9f0a','purple':'#bf5af2','gray':'#8e8e93','cyan':'#64d2ff','yellow':'#ffd60a','pink':'#ff375f','primary':'#f5f5f7','secondary':'#a1a1aa','clear':''}
def properties(fragment, mask, end_group):
    m=mask(fragment); a=re.match(r'\w+\s*',m)
    if not a:return {}
    i=a.end(); result={}
    if i<len(m) and m[i]=='(':
        e=end_group(m,i)
        if e:
            args=m[i+1:e-1]
            for key in ('spacing','minLength'):
                v=re.search(r'\b'+key+r'\s*:\s*(\d+(?:\.\d+)?)',args)
                if v:result[key]=min(100,float(v[1]))
            v=re.search(r'\balignment\s*:\s*\.(leading|trailing|top|bottom|center)\b',args)
            if v:result['alignment']=v[1]
    # Skip arguments and trailing closures, then read only this view's modifiers.
    while i<len(m) and m[i] in '({':
        e=end_group(m,i)
        if e is None:return result
        i=e
        while i<len(m) and m[i].isspace():i+=1
    while i<len(m):
        a=re.match(r'\s*\.(\w+)\s*\(',m[i:])
        if not a:break
        start=i+a.end()-1;e=end_group(m,start)
        if e is None:break
        name=a.group(1); arg=m[start+1:e-1].strip()
        if name in ('foregroundColor','foregroundStyle','background','tint'):
            v=re.fullmatch(r'\.(\w+)',arg)
            if v and v[1] in COLORS:result[name]=COLORS[v[1]]
        elif name in ('padding','cornerRadius'):
            if not arg and name=='padding':result[name]=16
            elif re.fullmatch(r'\d+(?:\.\d+)?',arg):result[name]=min(100,float(arg))
        elif name=='font':
            v=re.search(r'\bsize\s*:\s*(\d+(?:\.\d+)?)',arg)
            sizes={'largeTitle':34,'title':28,'title2':22,'headline':17,'body':17,'caption':12,'footnote':13}
            if v:result['font']=max(8,min(48,float(v[1])))
            elif arg.startswith('.') and arg[1:] in sizes:result['font']=sizes[arg[1:]]
        elif name=='frame':
            for key in ('width','height'):
                v=re.search(r'\b'+key+r'\s*:\s*(\d+(?:\.\d+)?)',arg)
                if v:result[key]=min(600,float(v[1]))
        i=e
        while i<len(m) and m[i].isspace():i+=1
        if i<len(m) and m[i]=='{':
            e=end_group(m,i)
            if e is None:break
            i=e
    return result
