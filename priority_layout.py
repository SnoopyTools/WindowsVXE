"""Lexicographic priority tiers with a minimax error policy for tied constraints.

This is a deterministic preview policy, not a replica of Apple's solver.
"""
from itertools import groupby
import math


def optimize(rows, bounds, optional, seed, values, rank, feasible, prefix):
    warnings=[]
    for priority, items in groupby(sorted(optional,key=lambda x:-x[0]),key=lambda x:x[0]):
        group=list(items)
        eq=rows+[row for _,relation,row,_ in group if relation=='equal']
        le=bounds+[row for _,relation,row,_ in group if relation!='equal']
        candidate,r=feasible(eq,le,seed)
        if candidate is not None:
            rows,bounds,values,rank=eq,le,candidate,r
            continue
        # Retain historical skip behaviour for a single incompatible preference.
        if len(group)==1:
            warnings.append(f'{prefix} optional constraint {group[0][3]} (priority {priority:g}) skipped; conflict or unresolved')
            continue
        soft=[]
        for _,relation,row,_ in group:
            soft.append(row)
            if relation=='equal':soft.append([-v for v in row])
        hi=max(0.,*(sum(a*v for a,v in zip(row,values))-row[-1] for row in soft))
        if not math.isfinite(hi):
            warnings.append(f'{prefix} priority {priority:g} tier unresolved; retained higher priority layout')
            continue
        def relaxed(error):return bounds+[row[:-1]+[row[-1]+error] for row in soft]
        lo=0.; hi+=1e-6
        best=values; best_rank=rank
        # Bound the maximum error without allowing a later tier to worsen it.
        for _ in range(32):
            if hi-lo<1e-6:break
            mid=(lo+hi)/2
            candidate,r=feasible(rows,relaxed(mid),seed)
            if candidate is None:lo=mid
            else:hi=mid;best,best_rank=candidate,r
        # Verify the final relaxed tier with a small numeric tolerance.
        le=relaxed(hi+2e-6)
        candidate,r=feasible(rows,le,best)
        if candidate is None:
            warnings.append(f'{prefix} priority {priority:g} tier unresolved; retained higher priority layout')
            continue
        bounds,values,rank=le,candidate,r
        # Secondary tie-break: satisfy exact preferences where possible within
        # the frozen minimax envelope (e.g. an independent intrinsic height).
        for _,relation,row,_ in group:
            eq=rows+[row] if relation=='equal' else rows
            le=bounds+[row] if relation!='equal' else bounds
            candidate,r=feasible(eq,le,values)
            if candidate is not None:rows,bounds,values,rank=eq,le,candidate,r
        warnings.append(f'{prefix} priority {priority:g} tied constraints relaxed (maximum error approximately {hi:.4g}): '+', '.join(item[3] for item in group))
    return values,rank,warnings
