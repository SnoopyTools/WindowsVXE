"""Conservative Swift lexer for highlighting and balanced source analysis."""
import re
KEYWORDS=set('actor any as associatedtype async await break case catch class continue default defer deinit do else enum extension fallthrough false fileprivate for func guard if import in init inout internal is let nil nonisolated open operator private protocol public repeat rethrows return self Self some static struct subscript super switch throw throws true try typealias var where while'.split())
WORD=re.compile(r'[A-Za-z_][A-Za-z_0-9]*|\d+(?:\.\d+)?')
def tokens(s):
    i=0
    while i<len(s):
        start=i
        if s.startswith('//',i):
            j=s.find('\n',i);i=len(s) if j<0 else j;yield start,i,'comment'
        elif s.startswith('/*',i):
            i+=2;depth=1
            while i<len(s) and depth:
                if s.startswith('/*',i):depth+=1;i+=2
                elif s.startswith('*/',i):depth-=1;i+=2
                else:i+=1
            yield start,i,'comment'
        elif s[i] in '#"':
            j=i
            while j<len(s) and s[j]=='#':j+=1
            if j>=len(s) or s[j]!='"':i+=1;continue
            hashes=s[i:j];quote='"""' if s.startswith('"""',j) else '"';i=j+len(quote);end=quote+hashes
            while i<len(s):
                if s.startswith(end,i):i+=len(end);break
                if s.startswith('\\'+hashes,i):i=min(len(s),i+len(hashes)+2)
                else:i+=1
            yield start,i,'string'
        else:
            m=WORD.match(s,i)
            if m:
                i=m.end();w=m.group();kind='keyword' if w in KEYWORDS else 'number' if w[0].isdigit() else None
                if kind:yield start,i,kind
            else:i+=1

def mask(s):
    out=list(s)
    for a,b,k in tokens(s):
        if k in ('comment','string'):out[a:b]=['\n' if c=='\n' else ' ' for c in s[a:b]]
    return ''.join(out)


def end_group(s,i):
    pairs={'(':')','{':'}','[':']'}; stack=[]
    for j in range(i,len(s)):
        c=s[j]
        if c in pairs: stack.append(pairs[c])
        elif c in pairs.values():
            if not stack or stack.pop()!=c:return None
            if not stack:return j+1
    return None
