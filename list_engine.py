"""Bounded ForEach layout preview. Generated rows have no editable source identity."""
import re, json
from source_tools import mask

MAX_ROWS = 50
SCALE = 1000000
MAX_GENERATED = 2000

def values(expression, lookup=None):
    expression=expression.strip()
    m=re.fullmatch(r'(-?\d+)\s*(\.\.<|\.\.\.)\s*(-?\d+)',expression)
    if m:
        a,b=int(m[1]),int(m[3])+(m[2]=='...')
        if b<a or b-a>MAX_ROWS:return None
        return list(range(a,b))
    if lookup is not None:
        from expression_engine import evaluate
        bounds=re.fullmatch(r"(.+?)\s*(\.\.<|\.\.\.)\s*(.+)",expression)
        if bounds:
            a,b=(evaluate(bounds[i],lookup) for i in (1,3))
            if all(type(v) in (int,float) and int(v)==v for v in (a,b)):
                a,b=int(a),int(b)+(bounds[2]=="...")
                if 0<=b-a<=MAX_ROWS:return list(range(a,b))
            return None
    try: result=json.loads(expression)
    except (ValueError,TypeError,RecursionError):return None
    if not isinstance(result,list) or len(result)>MAX_ROWS:return None
    if not all(type(x) in (str,int) for x in result):return None
    if len({type(x) for x in result})>1:return None
    return result

def row_spans_for(m):
    """Locate loop bodies without executing source or interpreting strings."""
    from conditional_engine import closing
    spans=[]
    for match in re.finditer(r'\bForEach\s*\(',m):
        depth=0
        for j in range(match.end()-1,len(m)):
            if m[j]=='(':depth+=1
            elif m[j]==')':
                depth-=1
                if depth==0:
                    cl=re.match(r'\s*\{\s*[A-Za-z_]\w*\s+in\b',m[j+1:])
                    if cl:
                        brace=m.find('{',j+1);end=closing(m,brace)
                        if end:spans.append((brace+1,end-1))
                    break
    return spans

class RowAction(str):
    def __new__(cls, fragment, name, value, origin=None):
        obj=str.__new__(cls,fragment);obj.locals={name:value};obj.origin=origin;return obj

def expand(source,nodes,visible,end_group,lookup=None,interactive=False, _depth=0, _scope=None, _locals=None, _budget=None):
    """Return (layout node, original index or None, style source) records."""
    m=mask(source); replacements={}; hidden=set(); _locals=_locals or {}
    visible=list(visible); covered=[]
    if _budget is None:_budget=[MAX_GENERATED*4]
    if _budget[0]<0:return []
    if _depth>6: _budget[0]=-1; return []
    for match in re.finditer(r'\bForEach\s*\(',m):
        start=match.start()
        if _scope and not (_scope[0]<=start<_scope[1]):continue
        if any(a<=start<b for a,b in covered):continue
        opening=match.end()-1; end=end_group(m,opening)
        if end is None:continue
        args=source[opening+1:end-1].strip()
        # Arrays require explicit identity; ranges use the standard range overload.
        args=re.sub(r',\s*id\s*:\s*\\\.self\s*$','',args) if args.startswith('[') else args
        if args.startswith('[') and not re.search(r',\s*id\s*:\s*\\\.self\s*$',source[opening+1:end-1]):continue
        vals=values(args,lookup)
        if vals is None:continue
        closure=re.match(r'\s*\{\s*([A-Za-z_]\w*)\s+in\b',m[end:])
        if not closure:continue
        brace=m.find('{',end); finish=end_group(m,brace)
        if finish is None:continue
        body_start=end+closure.end(); body=source[body_start:finish-1].strip()
        var=closure[1]
        # Expand simple nested layouts only, never attach actions to generated nodes.
        inside=[i for i in visible if body_start<=nodes[i][0] and nodes[i][1]<=finish-1]
        all_inside=[i for i,n in enumerate(nodes) if body_start<=n[0] and n[1]<=finish-1]
        if inside and inside==all_inside and (len(inside)>1 or nodes[inside[0]][2] in ('HStack','VStack','ZStack','Group') or (interactive and nodes[inside[0]][2]=='Button') or re.search(r'\bif\b',mask(body))):
            from expression_engine import text_label, format_value, evaluate
            allowed={'HStack','VStack','ZStack','Group','Text','Image','Spacer','Divider'}
            if interactive:allowed.add('Button')
            # Avoid nested loops, control flow, declarations and interactive controls.
            if any(nodes[i][2] not in allowed for i in inside) or re.search(r'\b(?:switch|let|var|return)\b',mask(body)):continue
            if len(inside)*len(vals)+sum(map(len,replacements.values()))>MAX_GENERATED:continue
            generated=[]; valid=True; width=(finish-start)*SCALE//max(1,len(vals))
            for j,v in enumerate(vals):
                _budget[0]-=max(1,len(inside))
                if _budget[0]<0:valid=False;break
                def local(name):return v if name==var else lookup(name) if lookup else None
                from conditional_engine import visible_conditionals
                row_ids=visible_conditionals(source,nodes,inside,(body_start,finish-1),local,advanced=True,defer_rows=True, active_row=(body_start,finish-1))
                if re.search(r'\bForEach\s*\(',mask(body)):
                    nested=expand(source,nodes,row_ids,end_group,local,interactive,_depth+1,(body_start,finish-1),{**_locals,var:v},_budget)
                    if _budget[0]<0:valid=False;break
                    if any(x[1] is not None and any(a<=nodes[x[1]][0]<b for a,b in row_spans_for(m) if body_start<=a<b<=finish-1) for x in nested):valid=False;break
                    if len(generated)+len(nested)>MAX_GENERATED:valid=False;break
                    base=start*SCALE+j*width
                    for (a,b,t,l),idx,fragment in nested:
                        if idx is not None:
                            if t=='Text':
                                l=text_label(fragment,local,end_group)
                                if l is None:valid=False;break
                            if t=='Button':
                                fragment=RowAction(fragment,var,v,idx);fragment.locals={**_locals,var:v}
                        aa=base+(a-start*SCALE)*width//((finish-start)*SCALE)
                        bb=base+(b-start*SCALE)*width//((finish-start)*SCALE)
                        if bb<=aa:valid=False;break
                        generated.append(((aa,bb,t,l),None,fragment))
                    if not valid:break
                    continue
                for i in row_ids:
                    a,b,t,l=nodes[i];fragment=source[a:b]
                    if t=='Text':
                        l=text_label(fragment,local,end_group)
                        if l is None:
                            call=re.match(r'Text\s*\(',fragment); stop=end_group(mask(fragment),call.end()-1) if call else None
                            expr=fragment[call.end():stop-1].strip() if stop else ''
                            if expr==var:l=format_value(v)
                            elif expr==f'String({var})':l=format_value(v)
                        if l is None:valid=False;break
                    base=start*SCALE+j*width
                    aa=base+(a-start)*width//(finish-start)
                    bb=base+(b-start)*width//(finish-start)
                    if t=='Button':
                        fragment=RowAction(fragment,var,v,i);fragment.locals={**_locals,var:v}
                    generated.append(((aa,bb,t,l),None,fragment))
                if not valid:break
            if valid:
                covered.append((start,finish));hidden.update(inside);replacements[inside[0]]=generated
                for i in inside[1:]:replacements[i]=[]
                continue
        # Single Text call compatibility path.
        text=re.fullmatch(r'Text\s*\(\s*(.*?)\s*\)',body,re.S)
        if not text:continue
        expr=text[1]; template=None
        if expr==var or expr==f'String({var})':template=lambda v:str(v)
        elif re.fullmatch(r'"[^"\n]*"',expr):
            raw=expr[1:-1]; marker='\\('+var+')'
            if '\\' not in raw.replace(marker,''):template=lambda v,raw=raw,marker=marker:raw.replace(marker,str(v))
        if lookup is not None:
            from expression_engine import text_label
            def calculated(v):
                return text_label(body,lambda n:v if n==var else lookup(n),end_group)
            if all(calculated(v) is not None for v in vals):template=calculated
        if template is None:continue
        inside=[i for i in visible if body_start<=nodes[i][0] and nodes[i][1]<=finish-1]
        if len(inside)!=1 or nodes[inside[0]][2]!='Text':continue
        # Do not expand hidden conditional/tab branches; the visible Text is required.
        i=inside[0]; hidden.add(i); covered.append((start,finish))
        replacements[i]=[((start*SCALE+2*j+1,start*SCALE+2*j+2,'Text',template(v)),None,body) for j,v in enumerate(vals)]
    out=[]
    for i in visible:
        if i in hidden:out.extend(replacements[i]);continue
        a,b,t,l=nodes[i];out.append(((a*SCALE,b*SCALE,t,l),i,source[a:b]))
    return out
