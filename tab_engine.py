"""Static TabView selection. No Swift execution or dynamic tab evaluation."""
from preview_engine import hierarchy
import re

def visible_nodes(nodes, indices, state):
    local=[nodes[i] for i in indices]; children=hierarchy(local); visible=[]; tabs={}
    def visit(j):
        i=indices[j];visible.append(i)
        kids=children[j]
        if nodes[i][2]=='TabView' and kids:
            options=[indices[k] for k in kids]
            selected=state.get(nodes[i][0],0)
            selected=max(0,min(selected,len(kids)-1))
            tabs[i]=(options,selected)
            visit(kids[selected])
        else:
            for k in kids:visit(k)
    for j in children[None]:visit(j)
    return visible,tabs

def tab_label(fragment,fallback):
    m=re.search(r'\.tabItem\s*\{\s*(?:Label|Text)\s*\(\s*"([^"\n]+)"',fragment)
    return m[1] if m else fallback
