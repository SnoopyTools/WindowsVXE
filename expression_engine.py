"""Bounded, non-executing subset of Swift expressions for virtual previews."""
import re, json, math

class Unsupported(ValueError): pass

TOKEN = re.compile(r'\s*(?:(\d+(?:\.\d+)?)|("(?:[^"\\\n]|\\["\\nrt])*")|([A-Za-z_]\w*)|(&&|\|\||==|!=|<=|>=|[()+*/%<>!\-]))')
PRECEDENCE={'||':1,'&&':2,'==':3,'!=':3,'<':3,'>':3,'<=':3,'>=':3,'+':4,'-':4,'*':5,'/':5,'%':5}

def evaluate(source, lookup):
    if len(source)>4096:return None
    source=source.strip(); tokens=[]; pos=0
    try:
        while pos<len(source):
            m=TOKEN.match(source,pos)
            if not m:raise Unsupported()
            tokens.append((m.lastindex,m[m.lastindex]));pos=m.end()
            if len(tokens)>256:raise Unsupported()
        i=0
        def take():
            nonlocal i
            if i>=len(tokens):raise Unsupported()
            t=tokens[i];i+=1;return t
        def parse(level=0):
            nonlocal i
            k,t=take()
            if t in ('!','-') and k==4:
                v=parse(6)
                if t=='!' and type(v) is bool:v=not v
                elif t=='-' and type(v) in (int,float):v=-v
                else:raise Unsupported()
            elif k==4 and t=='(':
                v=parse();
                if take()!=(4,')'):raise Unsupported()
            elif k==1:v=float(t)
            elif k==2:v=json.loads(t)
            elif k==3:
                v={'true':True,'false':False}.get(t) if t in ('true','false') else lookup(t)
                if type(v) not in (bool,int,float,str):raise Unsupported()
            else:raise Unsupported()
            while i<len(tokens) and tokens[i][0]==4 and PRECEDENCE.get(tokens[i][1],-1)>=level:
                op=take()[1]; r=parse(PRECEDENCE[op]+1);v=apply(op,v,r)
            return v
        result=parse()
        if i!=len(tokens):return None
        return result if bounded(result) else None
    except (ValueError, ArithmeticError, RecursionError, TypeError):return None

def bounded(v):
    return (type(v) is str and len(v)<=4096) or type(v) is bool or (type(v) in (int,float) and math.isfinite(v) and abs(v)<=1e15)

def apply(op,a,b):
    if not bounded(a) or not bounded(b):raise Unsupported()
    numeric=type(a) in (int,float) and type(b) in (int,float)
    if op in ('&&','||') and type(a) is type(b) is bool:return a and b if op=='&&' else a or b
    if op in ('==','!=') and (numeric or type(a) is type(b)):return (a==b) if op=='==' else (a!=b)
    if op=='+' and type(a) is type(b) is str:return a+b
    if numeric:
        # Numeric state currently erases Swift Int/Double distinctions; refuse division/remainder.
        if op=='+':return a+b
        if op=='-':return a-b
        if op=='*':return a*b
        if op=='<':return a<b
        if op=='>':return a>b
        if op=='<=':return a<=b
        if op=='>=':return a>=b
    raise Unsupported()

def format_value(v):
    if type(v) is bool:return str(v).lower()
    if type(v) is float and v.is_integer():return str(int(v))
    return str(v)

def text_label(fragment,lookup,end_group):
    from source_tools import mask
    m=re.match(r'Text\s*\(',fragment)
    if not m:return None
    end=end_group(mask(fragment),m.end()-1)
    if end is None:return None
    expr=fragment[m.end():end-1].strip()
    if expr.startswith('"') and expr.endswith('"') and '\\(' in expr:
        raw=expr[1:-1];out=[];pos=0
        while pos<len(raw):
            if raw.startswith('\\(',pos):
                stop=end_group(mask(raw),pos+1)
                if stop is None:return None
                v=evaluate(raw[pos+2:stop-1],lookup)
                if v is None:return None
                out.append(format_value(v));pos=stop
            elif raw[pos] in '\\"':return None
            else:out.append(raw[pos]);pos+=1
        return ''.join(out)
    v=evaluate(expr,lookup)
    return v if type(v) is str else None
