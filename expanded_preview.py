"""Read-only expansion with source provenance for unambiguous custom views."""
import re
from component_arguments import parameters, resolve
from pathlib import Path
from dataclasses import dataclass

@dataclass(frozen=True)
class Span:
    start:int
    end:int
    path:Path
    offset:int
    synthetic:bool=False
    expanded:bool=False

def expand_mapped(source, root, mask, end_group, *, path=None, offset=0, depth=8, limit=250000, live_bindings=None, source_override=None, local_states=None):
    definitions={}; snapshots={}; instance_count=0
    for p in sorted(Path(root).rglob('*.swift')):
        try: text=p.read_text(encoding='utf-8')
        except (OSError,UnicodeError): continue
        if p==path and source_override is not None:text=source_override
        snapshots[p]=text; m=mask(text)
        for match in re.finditer(r'\bstruct\s+(\w+)\s*:[^{]*\bView\b[^{}]*\{',m):
            end=end_group(m,match.end()-1)
            if not end: continue
            body=re.search(r'\bvar\s+body\s*:\s*some\s+View\s*\{',m[match.end():end])
            if not body: continue
            start=match.end()+body.end()-1; finish=end_group(m,start)
            if finish and finish<=end: definitions.setdefault(match[1],[]).append((p,start+1,text[start+1:finish-1],match.start(),None if re.search(r"\binit\s*\(",m[match.end():end]) else parameters(text[match.end():match.end()+body.start()],mask),text[match.end():match.end()+body.start()]))
    chunks=[]; spans=[]; size=0
    def emit(text,p,origin,synthetic=False,expanded=False):
        nonlocal size
        if not text:return
        if size+len(text)>limit:raise ValueError('Expanded preview exceeds size limit')
        if p is not None:spans.append(Span(size,size+len(text),p,origin,synthetic,expanded))
        chunks.append(text);size+=len(text)
    def visit(text,p,origin,stack,values=None):
        nonlocal instance_count
        values=values or {}; cursor=0; masked=mask(text)
        # Replace only direct argument expressions, never arbitrary Swift identifiers.
        pattern=r'(?<=[(:,])\s*(\$?[A-Za-z_]\w*)\s*(?=[,)])'
        matches=list(re.finditer(pattern,masked)) if values else []
        if live_bindings is not None and values:
            matches += list(re.finditer(r'(?<=if )([A-Za-z_]\w*)\s*(?=\{)|(?<=!)([A-Za-z_]\w*)\s*(?=\{)',masked))
            matches += list(re.finditer(r'\b([A-Za-z_]\w*)\s*(?=\.toggle\(\s*\)|(?:[+\-]?=)(?!=))',masked))
            matches.sort(key=lambda m:m.start())
        def replacements(a,b):
            for match in matches:
                group=1 if match[1] is not None else 2
                start,end=match.span(group); token=match[group]; name=token.lstrip('$')
                if start<a or end>b or name not in values:continue
                value,binding=values[name]
                if token.startswith('$'):
                    if not binding:continue
                    value=value if value.startswith('$vxsBinding') else '.constant('+value+')'
                elif value.startswith('$vxsBinding'):value=value[1:]
                yield start,end,value
        def piece(a,b):
            for start,end,value in replacements(a,b):
                emit(text[a:start],p,origin+a,expanded=bool(stack));emit(value,p,origin+start,True,bool(stack));a=end
            emit(text[a:b],p,origin+a,expanded=bool(stack))
        if len(stack)<depth:
            for match in re.finditer(r'\b([A-Z]\w*)\s*\(',masked):
                if match.start()<cursor:continue
                name=match[1]; candidates=definitions.get(name,[])
                if len(candidates)!=1 or name in stack:continue
                end=end_group(masked,match.end()-1)
                if not end or re.match(r'\s*\{',masked[end:]):continue
                target,start,body,declaration,params,header=candidates[0]
                argstart=match.end(); raw=text[argstart:end-1]
                for x,y,value in reversed(list(replacements(argstart,end-1))):
                    raw=raw[:x-argstart]+value+raw[y-argstart:]
                resolved=resolve(raw,params,mask,end_group,snapshots.get(p,text),live_bindings=live_bindings,live_scope=source if not stack else None)
                # Retain v0.36's zero-argument static expansion for complex view declarations.
                if resolved is None and not raw.strip() and params is None:resolved={}
                # Do not substitute if a local declaration shadows a component property.
                if resolved and any(re.search(r'\b(?:let|var|for)\s+'+re.escape(key)+r'\b',mask(body)) for key in resolved):continue
                if resolved is None:continue
                if local_states is not None:
                    from state_engine import initial
                    instance_count+=1
                    for state in re.finditer(r'@State\s+(?:(?:private|fileprivate)\s+)?var\s+(\w+)\b',mask(header)):
                        key=state[1]; value=initial(header,key)
                        if value is None or key in resolved or re.search(r'\b(?:let|var|for)\s+'+re.escape(key)+r'\b',mask(body)):continue
                        alias='vxsBindingLocal'+str(instance_count)+'_'+key
                        if alias in live_bindings or re.search(r'\b'+alias+r'\b',source):continue
                        live_bindings[alias]=alias;local_states[alias]=value;resolved[key]=('$'+alias,True)
                piece(cursor,match.start())
                emit('VStack {\n',target,declaration,True,True)
                visit(body,target,start,stack+(name,),resolved)
                emit('\n}',target,declaration,True,True)
                cursor=end
        piece(cursor,len(text))
    visit(source,path,offset,())
    return ''.join(chunks),spans,snapshots

def origin_at(spans, position):
    for s in spans:
        if s.start<=position<s.end:
            return s.path,s.offset+(0 if s.synthetic else position-s.start),s.synthetic
    return None

def expand(source, root, mask, end_group, **kwargs):
    return expand_mapped(source,root,mask,end_group,**kwargs)[0]
