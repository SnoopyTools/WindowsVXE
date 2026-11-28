"""Whole-tree static constraint preview, using local frames and ancestor offsets."""
import math
from constraint_metadata import metadata

MARGINS={'leadingMargin':'leading','trailingMargin':'trailing','leftMargin':'left','rightMargin':'right','topMargin':'top','bottomMargin':'bottom','centerXWithinMargins':'centerX','centerYWithinMargins':'centerY'}

def solve_if_needed(root,elements,safe_area,intrinsic,_guess=None,_attempt=0):
    from autolayout import ATTR,_feasible
    nodes={}; parents={}; guides={}; constraints=[]
    def walk(node,parent=None):
        if not node.id or node.id in nodes:raise ValueError('missing or duplicate view ID')
        nodes[node.id]=node;parents[node.id]=parent
        e=elements[node.id]
        for g in e.findall('./viewLayoutGuide'):
            if g.get('id'):guides[g.get('id')]=(node.id,g.get('key'))
        for c in e.findall('./constraints/constraint'):
            if c.get('placeholder')!='YES':constraints.append((node.id,c))
        for child in node.children:walk(child,node.id)
    try:walk(root)
    except (ValueError,KeyError):return None
    def owner(ident):return guides.get(ident,(ident,None))[0]
    def advanced(o,c):
        a=c.get('firstItem') or o;b=c.get('secondItem')
        if any(c.get(k) in MARGINS for k in ('firstAttribute','secondAttribute')):return True
        if any(i in guides and (guides[i][0]!=root.id or guides[i][1]!='safeArea') for i in (a,b)):return True
        allowed={o}|{i for i,p in parents.items() if p==o}
        return any(i is not None and owner(i) in nodes and owner(i) not in allowed for i in (a,b)) or (b is not None and a==o and b in nodes and parents.get(b)!=o and b!=o)
    # A constraint owned by a common ancestor can reference deeper descendants.
    if not any(advanced(o,c) for o,c in constraints):return None
    ids=[i for i in nodes if i!=root.id]; n=4*len(ids); index={i:4*j for j,i in enumerate(ids)}
    if n>400:return root,['Whole-tree layout exceeds preview limit; saved frames retained']
    def dim(i,axis):
        a=[0.]*n
        if i==root.id:return a,root.frame[2+axis]
        a[index[i]+2+axis]=1.;return a,0.
    def origin(i,axis):
        a=[0.]*n
        while i!=root.id:
            a[index[i]+axis]+=1.;i=parents[i]
        return a,0.
    seed=[v for i in ids for v in nodes[i].frame]
    guess=seed if _guess is None else _guess
    branches=[]
    def evaluate(term,values):
        a,k=term;return sum(x*y for x,y in zip(a,values))+k
    def add(a,b,scale=1.):return ([x+scale*y for x,y in zip(a[0],b[0])],a[1]+scale*b[1])
    def fixed(v):return ([0.]*n,v)
    def safe_edges(i,axis):
        start=origin(i,axis);end=add(start,dim(i,axis))
        low=fixed(safe_area[1 if axis==0 else 0]);high=fixed(root.frame[2+axis]-safe_area[3 if axis==0 else 2])
        # Clip root safe rectangle to this view; collapse fully excluded views
        # to their nearest edge rather than produce a negative guide dimension.
        def choose(v):
            l,r,lo,hi=[evaluate(t,v) for t in (start,end,low,high)]
            if r<lo-1e-7:return (1,1)
            if l>hi+1e-7:return (0,0)
            return (0 if l>=lo-1e-7 else 2,1 if r<=hi+1e-7 else 3)
        pair=choose(guess);branches.append((choose,pair))
        terms=(start,end,low,high)
        return terms[pair[0]],terms[pair[1]]
    def margins(i):
        e=elements[i].find('./directionalEdgeInsets[@key="directionalLayoutMargins"]')
        if e is None:e=elements[i].find('./edgeInsets[@key="layoutMargins"]')
        if e is None:raise ValueError('layout margins not explicitly specified')
        result=tuple(float(e.get(k,'0')) for k in ('top','left','bottom','right')) if e.tag=='edgeInsets' else tuple(float(e.get(k,'0')) for k in ('top','leading','bottom','trailing'))
        if not all(math.isfinite(v) and v>=0 for v in result):raise ValueError('invalid margins')
        return result
    def terms(ident,attr):
        i,guide=guides.get(ident,(ident,None)); inset=None
        if i not in nodes:raise ValueError('unknown view or guide')
        if guide=='layoutMargins':inset=margins(i)
        elif guide=='safeArea':
            if safe_area is None:raise ValueError('unspecified safe area')
            if i!=root.id:
                axis,f=ATTR[attr]; start,end=safe_edges(i,axis%2)
                span=add(end,start,-1.)
                return span if axis>=2 else add(start,span,f)
            inset=safe_area
        elif guide is not None:raise ValueError('unsupported guide')
        if attr in MARGINS:attr=MARGINS[attr];inset=margins(i)
        axis,f=ATTR[attr]; d,k=dim(i,axis if axis<2 else axis-2)
        start,end=(0.,0.) if inset is None else ((inset[1],inset[3]) if axis in (0,2) else (inset[0],inset[2]))
        if axis>=2:return d,k-start-end
        a,l=origin(i,axis);return [x+f*y for x,y in zip(a,d)],l+f*k+start-f*(start+end)
    rows=[];bounds=[];optional=[];warnings=[]
    try:
        for o,c in constraints:
            relation,p,m,constant=metadata(c)
            a,k=terms(c.get('firstItem') or o,c.get('firstAttribute'));b=[0.]*n;l=0.
            if c.get('secondItem'):b,l=terms(c.get('secondItem'),c.get('secondAttribute'))
            row=[x-m*y for x,y in zip(a,b)]+[constant+m*l-k]
            if m<=0 or not all(math.isfinite(v) for v in row):raise ValueError('invalid coefficient')
            if relation=='greaterThanOrEqual':row=[-v for v in row]
            if p<1000:optional.append((p,relation,row,c.get('id','(unnamed)')))
            elif relation=='equal':rows.append(row)
            else:bounds.append(row)
        if intrinsic:
            from intrinsic_layout import intrinsic_sizes
            for i in ids:
                for axis,size,hug,resist in intrinsic_sizes(nodes[i],elements[i]):
                    row=[0.]*(n+1);row[index[i]+axis]=1.;row[-1]=size
                    for p,r,name in ((hug,row,'hugging'),(resist,[-v for v in row],'compression resistance')):
                        if p==1000:bounds.append(r)
                        else:optional.append((p,'lessThanOrEqual',r,f'{i} intrinsic {name} {axis}'))
    except (ValueError,TypeError,KeyError,ZeroDivisionError) as e:return root,[f'Whole-tree unsupported constraint ({e}); saved frames retained']
    values,rank=_feasible(rows,bounds,seed)
    if values is None:return root,['Whole-tree conflicting or unresolved constraints; saved frames retained']
    from priority_layout import optimize
    values,rank,notes=optimize(rows,bounds,optional,seed,values,rank,_feasible,'Whole-tree')
    warnings.extend(notes)
    if any(choose(values)!=pair for choose,pair in branches):
        if _attempt>=7:return root,['Nested safe-area clipping did not converge; saved frames retained']
        return solve_if_needed(root,elements,safe_area,intrinsic,values,_attempt+1)
    for i in ids:nodes[i].frame=tuple(max(0,v) if j>=2 else v for j,v in enumerate(values[index[i]:index[i]+4]))
    if rank<n:warnings.append('Whole-tree underdetermined layout; free coordinates start from saved frames')
    return root,warnings
