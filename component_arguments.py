"""Conservative memberwise SwiftUI initializer preview (not Swift execution)."""
import re

LITERAL = re.compile(r'(?:"(?:[^"\\\n]|\\["\\])*"|true|false|-?\d+(?:\.\d+)?|\.[A-Za-z_]\w*)\Z')

def split_args(raw, mask, end_group):
    m=mask(raw); result=[]; start=i=0
    while i<len(m):
        if m[i] in '([{':
            end=end_group(m,i)
            if end is None:return None
            i=end;continue
        if m[i]==',':result.append(raw[start:i].strip());start=i+1
        i+=1
    if raw[start:].strip():result.append(raw[start:].strip())
    return result

def parameters(header, mask):
    # Only plain stored properties and @Binding, not custom initializers or wrappers.
    m=mask(header)
    if re.search(r'\binit\s*\(',m):return None
    result={}
    for line in header.splitlines():
        if not line.strip():continue
        if re.fullmatch(r"\s*@State\s+(?:(?:private|fileprivate)\s+)?var\s+\w+(?:\s*:\s*\w+)?\s*=\s*.+",line):continue
        match=re.fullmatch(r'\s*(?:(@Binding)\s+)?(?:let|var)\s+(\w+)\s*:\s*(String|Bool|Int|Double|Float|CGFloat|Color)\s*(?:=\s*(.+?))?\s*',line)
        if not match:return None
        binding,name,kind,default=match.groups()
        if name in result or (default and (binding or not LITERAL.fullmatch(default))):return None
        result[name]=(bool(binding),default,kind)
    return result

def resolve(raw, params, mask, end_group, scope, *, live_bindings=None, live_scope=None):
    if params is None:return None
    values={}; args=split_args(raw,mask,end_group)
    if args is None:return None
    for arg in args:
        match=re.fullmatch(r'(\w+)\s*:\s*(.+)',arg,re.S)
        if not match:return None
        name,value=match.groups()
        if name not in params or name in values:return None
        binding,_,kind=params[name]
        if binding:
            if live_bindings is not None and value.startswith('$vxsBinding') and value[1:] in live_bindings:
                values[name]=(value,True);continue
            original=value
            constant=re.fullmatch(r'\.constant\s*\((.*)\)',value,re.S)
            if constant:value=constant[1].strip()
            elif re.fullmatch(r'\$\w+',value):
                from state_engine import initial
                if live_scope is not None:scope=live_scope
                if len(re.findall(r"@State\s+(?:(?:private|fileprivate)\s+)?var\s+"+re.escape(value[1:])+r"\b",mask(scope))) != 1:return None
                state=initial(scope,value[1:])
                if state is None:return None
                import json
                value=json.dumps(int(state) if kind=="Int" and isinstance(state,float) and state.is_integer() else state,ensure_ascii=False)
            else:return None
        if not LITERAL.fullmatch(value):return None
        if kind=='String' and not value.startswith('"'):return None
        if kind=='Bool' and value not in ('true','false'):return None
        if kind in ('Int','Double','Float','CGFloat') and not re.fullmatch(r'-?\d+(?:\.\d+)?',value):return None
        if kind=='Int' and '.' in value:return None
        if kind=='Color' and not re.fullmatch(r'\.\w+',value):return None
        if binding and live_bindings is not None and live_scope is not None and re.fullmatch(r'\$\w+',original):
            from state_engine import initial
            caller=original[1:]
            if initial(live_scope,caller) is not None and len(re.findall(r'@State\s+(?:(?:private|fileprivate)\s+)?var\s+'+re.escape(caller)+r'\b',mask(live_scope)))==1:
                alias=next((k for k,v in live_bindings.items() if v==caller),None)
                if alias is None:
                    alias='vxsBinding'+str(len(live_bindings))
                    while alias in live_bindings or re.search(r'\b'+alias+r'\b',scope):alias+='x'
                    live_bindings[alias]=caller
                value='$'+alias
        values[name]=(value,binding)
    for name,(binding,default,_) in params.items():
        if name not in values:
            if default is None:return None
            values[name]=(default,binding)
    return values
