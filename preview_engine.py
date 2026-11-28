"""Approximate nested layout with literal sizing, spacing and alignment."""
CONTAINERS=set('VStack HStack ZStack List Form Section ScrollView TabView NavigationStack NavigationView Group LazyVStack LazyHStack'.split())
HORIZONTAL={'HStack','LazyHStack'}
def hierarchy(nodes):
    children={None:[]}; stack=[]
    for i,(a,b,*_) in enumerate(nodes):
        while stack and not (nodes[stack[-1]][0]<a and b<=nodes[stack[-1]][1]): stack.pop()
        children.setdefault(stack[-1] if stack else None,[]).append(i)
        children[i]=[]; stack.append(i)
    return children

def layout(nodes,width,styles=None):
    styles=styles or {}; children=hierarchy(nodes); boxes=[]
    def plan(i,available,inherited):
        t=nodes[i][2]; st=styles.get(i,{}); font=st.get('font',inherited); kids=children[i] if t in CONTAINERS else []
        w=max(1,min(available,st.get('width',available)))
        if t not in CONTAINERS:
            pad=st.get('padding',8)
            h= max(28,font*1.5+2*pad) if t not in ('Spacer','Divider') else (st.get('minLength',8) if t=='Spacer' else 1)
            return w,max(1,st.get('height',h)),[]
        pad=st.get('padding',6); gap=st.get('spacing',6); inner=max(1,w-2*pad); header=22
        horizontal=t in HORIZONTAL; overlay=t=='ZStack'; available_each=max(1,(inner-gap*max(0,len(kids)-1))/max(1,len(kids))) if horizontal else inner
        plans=[plan(k,available_each,font) for k in kids]
        content=(max((p[1] for p in plans),default=0) if horizontal or overlay else sum(p[1] for p in plans)+gap*max(0,len(kids)-1))
        h=max(34,header+2*pad+content,st.get('height',0)); content=max(content,h-header-2*pad)
        placements=[]; cursor=pad
        for k,p in zip(kids,plans):
            kw,kh,_=p; align=st.get('alignment','center')
            if horizontal:
                xx=cursor; yy=header+pad+(0 if align=='top' else content-kh if align=='bottom' else (content-kh)/2);cursor+=kw+gap
            else:
                xx=pad+(0 if align=='leading' else inner-kw if align=='trailing' else (inner-kw)/2)
                yy=header+pad+(0 if align=='top' else content-kh if align=='bottom' else (content-kh)/2) if overlay else header+cursor
                if not overlay:cursor+=kh+gap
            placements.append((k,xx,yy,p))
        return w,h,placements
    def place(i,x,y,p):
        w,h,kids=p; boxes.append((i,x,y,w,h))
        for k,xx,yy,sub in kids:place(k,x+xx,y+yy,sub)
    y=0
    for i in children[None]:
        p=plan(i,width,12);place(i,(width-p[0])/2,y,p);y+=p[1]+8
    return boxes,y
