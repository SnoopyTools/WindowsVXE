"""Opt-in expanded preview model. All state is virtual and scoped to a caller."""
import re, hashlib
from expanded_preview import expand_mapped, origin_at
from state_engine import initial, binding, constant, slider_range
from conditional_engine import visible_conditionals
from tab_engine import visible_nodes
from button_state import simulate

class ComponentPreview:
    def __init__(self, source, root, path, scope, mask, end_group, elements):
        self.source=source; self.path=path; self.scope=scope; self.end_group=end_group
        lo,hi=scope or (0,len(source)); self.scoped=source[lo:hi]
        self.aliases={};self.local_states={}
        self.text,self.spans,self.snapshots=expand_mapped(self.scoped,root,mask,end_group,path=path,offset=lo,live_bindings=self.aliases,source_override=source,local_states=self.local_states)
        self.nodes=elements(self.text)
        self.revision=hashlib.sha256(self.text.encode()).hexdigest()
        import json
        self.state_source=self.scoped+'\n'+'\n'.join('@State var '+k+' = '+json.dumps(v,ensure_ascii=False) for k,v in self.local_states.items())
        self.mask=mask;self.elements=elements
    def origin(self,i):return origin_at(self.spans,self.nodes[i][0])
    def child(self,i):
        pos=self.nodes[i][0];return any(s.start<=pos<s.end and s.expanded for s in self.spans)
    def fragment(self,i):
        a,b,*_=self.nodes[i];return self.text[a:b]
    def original_fragment(self,i):
        origin=self.origin(i)
        if origin and not origin[2]:
            p,pos,_=origin;source=self.snapshots.get(p,'')
            for a,b,t,l in self.elements(source):
                if a==pos:return source[a:b]
        return self.fragment(i)
    def name(self,name):return self.aliases.get(name,name)
    def key(self,name):
        name=self.name(name)
        return (self.path,self.scope,name,self.revision) if name in self.local_states else (self.path,self.scope,name)
    def lookup(self,name,runtime):
        name=self.name(name);return runtime.get(self.key(name),initial(self.state_source,name))
    def visible(self,runtime,tabs):
        ids=visible_conditionals(self.text,self.nodes,list(range(len(self.nodes))),None,lambda n:self.lookup(n,runtime),advanced=True)
        return visible_nodes(self.nodes,ids,tabs)
    def control(self,i,runtime):
        kind=self.nodes[i][2];fragment=self.fragment(i);name=binding(fragment,kind)
        # Only declared caller or explicitly mapped child-local state may be changed.
        if name and (not self.child(i) or name in self.aliases) and len(re.findall(r"@State\s+(?:(?:private|fileprivate)\s+)?var\s+"+re.escape(self.name(name))+r"\b",self.mask(self.state_source)))==1 and initial(self.state_source,self.name(name)) is not None:
            return self.key(name),self.lookup(name,runtime)
        m=re.search(r'\.constant\s*\(\s*(true|false|-?\d+(?:\.\d+)?|"[^"\n]*")\s*\)',fragment)
        if m:
            raw=m[1];return None,raw=='true' if raw in ('true','false') else raw[1:-1] if raw.startswith('"') else float(raw)
        return None,False if kind=='Toggle' else slider_range(fragment)[0] if kind=='Slider' else ''
    def button(self,i,runtime,locals=None):
        locals=locals or {}
        fragment=self.fragment(i)
        # Rewrite only known synthetic binding identifiers; never execute arbitrary Swift.
        for alias,name in self.aliases.items():
            if alias in locals or name in locals:return None
            fragment=re.sub(r'\b'+re.escape(alias)+r'\b',name,fragment)
        origin=self.origin(i)
        if not origin:return None
        # Child buttons may only mutate explicitly forwarded bindings.
        if self.child(i):
            names=set(re.findall(r'\b(vxsBinding\w+)\b',self.fragment(i)))
            if not names:return None
            allowed={self.aliases[n] for n in names if n in self.aliases}
        else:allowed=None
        updates=simulate(fragment,self.state_source,lambda n:self.lookup(n,runtime),self.end_group,locals)
        if updates is None or (allowed is not None and not set(updates)<=allowed):return None
        return {self.key(n):v for n,v in updates.items()}
