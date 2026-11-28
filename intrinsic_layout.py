"""Deterministic approximate UIKit intrinsic sizes; not Apple font metrics."""
import math

def intrinsic_sizes(control, element):
    kind=control.kind
    if kind not in ('label','button','textField','switch','activityIndicatorView'):return ()
    font=element.find('fontDescription')
    try:
        point=float(font.get('pointSize','17')) if font is not None else 17.
        if not math.isfinite(point) or not 0<point<=512:return ()
        if kind=='label' and element.get('numberOfLines','1')!='1':return ()
        text=control.title if control.title!=kind else ''
        width=sum(1 if ord(ch)>255 else .55 for ch in text)*point
        height=math.ceil(point*1.2)
        if kind=='button':width+=20;height+=12
        elif kind=='textField':width=max(44,width+16);height+=10
        elif kind=='switch':width,height=51,31
        elif kind=='activityIndicatorView':width=height=20
        result=[]
        for axis,prefix in ((2,'horizontal'),(3,'vertical')):
            hug=float(element.get(prefix+'HuggingPriority','250'))
            resist=float(element.get(prefix+'CompressionResistancePriority','750'))
            if not all(math.isfinite(p) and 1<=p<=1000 for p in (hug,resist)):return ()
            result.append((axis,math.ceil(width) if axis==2 else height,hug,resist))
        return result
    except (ValueError,TypeError):return ()
