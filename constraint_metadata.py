"""Shared literal Interface Builder constraint metadata validation."""
import math


def metadata(c):
    relation=c.get('relation','equal')
    priority=float(c.get('priority','1000'))
    if relation not in ('equal','lessThanOrEqual','greaterThanOrEqual') or not 1<=priority<=1000:
        raise ValueError('invalid relation or priority')
    parts=c.get('multiplier','1').split(':')
    if len(parts) not in (1,2):raise ValueError('invalid multiplier')
    numbers=[float(p) for p in parts]
    if not all(math.isfinite(v) and v>0 for v in numbers):raise ValueError('invalid multiplier')
    m=numbers[0]/numbers[1] if len(numbers)==2 else numbers[0]
    constant=float(c.get('constant','0'))
    if not math.isfinite(m) or m<=0 or not math.isfinite(constant):raise ValueError('invalid coefficient')
    if not c.get('secondItem') and m!=1:raise ValueError('multiplier requires second item')
    return relation,priority,m,constant
