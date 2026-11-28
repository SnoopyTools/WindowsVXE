"""Conservative static solver for required and optional equality and inequality constraints in a view tree.
Unsupported/conflicting groups retain saved frames; never writes XML.
"""
import math
import xml.etree.ElementTree as ET
from storyboard_tools import parse
from constraint_metadata import metadata

ATTR={'leading':(0,0),'trailing':(0,1),'left':(0,0),'right':(0,1),'centerX':(0,.5),'top':(1,0),'bottom':(1,1),'centerY':(1,.5),'width':(2,1),'height':(3,1)}

def _feasible(rows,bounds,seed):
    n=len(seed);rows=[r[:] for r in rows];bounds=[r[:] for r in bounds]
    piv=[];r=0
    for col in range(n):
        j=max(range(r,len(rows)),key=lambda j:abs(rows[j][col]),default=None)
        if j is None or abs(rows[j][col])<1e-8:continue
        rows[r],rows[j]=rows[j],rows[r]; d=rows[r][col];rows[r]=[v/d for v in rows[r]]
        for j in range(len(rows)):
            if j!=r:
                d=rows[j][col];rows[j]=[a-d*b for a,b in zip(rows[j],rows[r])]
        piv.append(col);r+=1
    if any(max(map(abs,row[:-1]),default=0)<1e-7 and abs(row[-1])>1e-7 for row in rows):return None,0
    else:
        values=seed[:]
        for i,col in reversed(list(enumerate(piv))):values[col]=rows[i][-1]-sum(rows[i][j]*values[j] for j in range(n) if j!=col)
        # Eliminate pivot variables from inequalities, then project free
        # coordinates onto half spaces. Never publish an unverified solution.
        free=[j for j in range(n) if j not in piv]
        def restore():
            for i,col in reversed(list(enumerate(piv))):
                values[col]=rows[i][-1]-sum(rows[i][j]*values[j] for j in free)
        if bounds or any(values[j]<-1e-7 for j in range(n) if j%4>=2):
            for j in range(n):
                if j%4>=2:
                    row=[0.]*(n+1);row[j]=-1.;bounds.append(row)
            reduced=[]
            for row in bounds:
                row=row[:]
                for i,col in enumerate(piv):
                    d=row[col];row=[a-d*b for a,b in zip(row,rows[i])]
                reduced.append(row)
            for _ in range(256):
                changed=False
                for row in reduced:
                    excess=sum(row[j]*values[j] for j in free)-row[-1]
                    if excess>1e-7:
                        norm=sum(row[j]**2 for j in free)
                        if norm>1e-16:
                            for j in free:values[j]-=excess*row[j]/norm
                            changed=True
                if not changed:break
            restore()
        valid=all(math.isfinite(v) and (i%4<2 or v>=-1e-7) for i,v in enumerate(values))
        valid=valid and all(abs(sum(a*v for a,v in zip(row,values))-row[-1])<=1e-6 for row in rows)
        valid=valid and all(sum(a*v for a,v in zip(row,values))-row[-1]<=1e-6 for row in bounds)
        return (values,len(piv)) if valid else (None,0)

def preview(source, scene_index, width, height, *, safe_area=None, intrinsic=False):
    screens=parse(source); root=screens[scene_index][2]
    if root is None:return root,[]
    if not all(math.isfinite(v) and v>0 for v in (width,height)):raise ValueError('Invalid device size')
    xml=ET.fromstring(source); elements={e.get('id'):e for e in xml.iter() if e.get('id')}; warnings=[]
    all_ids=[e.get("id") for e in xml.iter() if e.get("id")]
    if len(set(all_ids))!=len(all_ids):return root,["Duplicate XML IDs; saved frames retained"]
    if root.id not in elements:return root,['Root has no unique ID']
    if safe_area is not None and (len(safe_area)!=4 or not all(math.isfinite(v) and v>=0 for v in safe_area)):raise ValueError("Invalid safe area insets")
    if safe_area is not None and (safe_area[0]+safe_area[2]>height or safe_area[1]+safe_area[3]>width):raise ValueError("Safe area exceeds device size")
    root.frame=(0,0,width,height)
    from hierarchy_layout import solve_if_needed
    advanced=solve_if_needed(root,elements,safe_area,intrinsic)
    if advanced is not None:return advanced
    def solve(parent):
        children=parent.children; ids=[c.id for c in children]; owner=elements.get(parent.id)
        if owner is None or not children:return
        n=4*len(children); rows=[]; bounds=[]; optional=[]; unsupported=0
        guides={e.get("id"):e.get("key") for e in owner.findall("./viewLayoutGuide") if e.get("id")}
        def terms(ident,attr):
            if attr not in ATTR:raise ValueError()
            axis,f=ATTR[attr]; a=[0.]*n
            if ident==parent.id:
                return a,(parent.frame[2+axis]*f if axis<2 else parent.frame[axis])
            if ident in guides and guides[ident]=='safeArea' and safe_area is not None and parent is root:
                top,left,bottom,right=safe_area
                frame=(left,top,parent.frame[2]-left-right,parent.frame[3]-top-bottom)
                if min(frame[2:])<0:raise ValueError()
                return a,(frame[axis]+frame[axis+2]*f if axis<2 else frame[axis])
            if ident not in ids or ids.count(ident)!=1:raise ValueError()
            i=4*ids.index(ident);a[i+axis]=1
            if axis<2:a[i+axis+2]=f
            return a,0.
        constraints=[(c,parent.id) for c in owner.findall('./constraints/constraint') if not ((c.get("firstItem") or parent.id)==parent.id and c.get("secondItem") in (None,parent.id) and parent is not root)]
        for c in children:
            e=elements.get(c.id)
            if e is not None:constraints.extend((row,c.id) for row in e.findall('./constraints/constraint') if (row.get("firstItem") or c.id)==c.id and row.get("secondItem") in (None,c.id))
        for c,owner_id in constraints:
            if c.get("placeholder")=="YES":continue
            try:
                relation,priority,m,constant=metadata(c)
                a,k=terms(c.get('firstItem') or owner_id,c.get('firstAttribute')); b=[0.]*n;l=0.
                if c.get('secondItem'):b,l=terms(c.get('secondItem'),c.get('secondAttribute'))
                v=constant+m*l-k
                row=[x-m*y for x,y in zip(a,b)]+[v]
                if not all(math.isfinite(x) for x in row):raise ValueError()
                if relation=='greaterThanOrEqual':row=[-v for v in row]
                if priority<1000:optional.append((priority,relation,row,c.get('id','(unnamed)')))
                elif relation=='equal':rows.append(row)
                else:bounds.append(row)
            except (ValueError,TypeError,ZeroDivisionError):unsupported+=1
        if intrinsic:
            from intrinsic_layout import intrinsic_sizes
            for i, child in enumerate(children):
                element=elements.get(child.id)
                if element is None:continue
                for axis, size, hug, resist in intrinsic_sizes(child,element):
                    row=[0.]*(n+1);row[4*i+axis]=1.;row[-1]=size
                    for priority, bound, name in ((hug,row,'hugging'),(resist,[-v for v in row],'compression resistance')):
                        if priority==1000:bounds.append(bound)
                        else:optional.append((priority,'lessThanOrEqual',bound,f'{child.id} intrinsic {name} {axis}'))
        if unsupported:warnings.append(f'{parent.id}: {unsupported} unsupported constraints; saved frames retained for group')
        elif rows or bounds or optional:
            seed=[v for c in children for v in c.frame]
            values,rank=_feasible(rows,bounds,seed)
            if values is None:warnings.append(f'{parent.id}: conflicting or unresolved constraints; saved frames retained')
            else:
                from priority_layout import optimize
                values,rank,notes=optimize(rows,bounds,optional,seed,values,rank,_feasible,f'{parent.id}:')
                warnings.extend(notes)
                for i,c in enumerate(children):c.frame=tuple(max(0,v) if j>=2 else v for j,v in enumerate(values[4*i:4*i+4]))
                if rank<n:warnings.append(f'{parent.id}: underdetermined layout; free coordinates start from saved frames')
        for c in children:solve(c)
    solve(root);return root,warnings
