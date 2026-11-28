"""Conservative, review-only cascade of newly unreferenced private functions."""
import re
import removal_engine as removal

def plan_feature(files, path, start, end, mask, end_group):
    original=files[path][0]
    if not 0 <= start < end <= len(original): raise ValueError('Invalid selection')
    working=dict(files)
    baseline={(p,n) for p,a,b,n in removal.candidates(files,mask,end_group)}
    removed=[original[start:end]]
    new=original[:start]+original[end:]
    working[path]=(new,mask(new))
    names=[]
    while True:
        eligible=[]
        for p,a,b,n in removal.candidates(working,mask,end_group):
            if (p,n) in baseline: continue
            if any(re.search(r'\b'+re.escape(n)+r'\b',mask(s)) for s in removed):
                eligible.append((p,a,b,n))
        if not eligible: break
        changes=removal.plan(working,eligible)
        for p,a,b,n in eligible:
            removed.append(working[p][0][a:b]); names.append((p,n))
        for p,(_,s) in changes.items(): working[p]=(s,mask(s))
    return {p:(s,working[p][0]) for p,(s,_) in files.items() if s!=working[p][0]},names
