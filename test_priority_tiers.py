import pytest
from autolayout import preview
from test_constraint_edit import SOURCE
from test_hierarchy_layout import SOURCE as HIERARCHY,c


def tied(reverse=False):
    choices=['<constraint firstAttribute="width" constant="20" priority="750" id="a1"/>','<constraint firstAttribute="width" constant="60" priority="750" id="a2"/>']
    if reverse:choices.reverse()
    return SOURCE.replace('<constraint firstAttribute="width" constant="10" id="w"/>',''.join(choices)+'<constraint firstAttribute="width" constant="80" priority="250" id="low"/>')

@pytest.mark.parametrize('reverse',[False,True])
def test_tied_width_compromise(reverse):
    root,w=preview(tied(reverse),0,100,100)
    assert root.children[0].frame[2]==pytest.approx(40,abs=1e-4)
    assert any('tied constraints relaxed' in x for x in w)

def nested(extra=''):
    return HIERARCHY.replace('<viewLayoutGuide key="layoutMargins" id="m"/>','<viewLayoutGuide key="safeArea" id="safe"/>').format(c('p','leading','root','leading',10)+c('p','top','root','top',5)+c('p','width','root','width',-50)+c('p','height','root','height',-50)+c('a','leading','safe','leading')+c('a','top','safe','top')+c('a','width','safe','width')+extra)

def test_nested_safe_area():
    root,w=preview(nested(),0,100,100,safe_area=(20,30,0,0))
    assert root.children[0].children[0].frame==pytest.approx((20,15,30,12))
    assert not any('unsupported' in x for x in w)

def test_nested_safe_area_reclassifies():
    s=nested().replace('constant="10"','constant="40"',1)
    root,w=preview(s,0,100,100,safe_area=(20,30,0,0))
    assert root.children[0].children[0].frame==pytest.approx((0,15,50,12))

def test_invalid_root_safe_area():
    with pytest.raises(ValueError):preview(nested(),0,100,100,safe_area=(80,0,30,0))

def test_whole_tree_tied_priority():
    s=nested('<constraint firstItem="b" firstAttribute="width" constant="20" priority="750" id="w1"/><constraint firstItem="b" firstAttribute="width" constant="60" priority="750" id="w2"/>')
    root,w=preview(s,0,100,100,safe_area=(20,30,0,0))
    assert root.children[1].frame[2]==pytest.approx(40,abs=1e-4)
    assert any('tied constraints relaxed' in x for x in w)

def test_nested_safe_area_fully_excluded():
    root,w=preview(nested(),0,100,100,safe_area=(60,70,0,0))
    assert root.children[0].children[0].frame==pytest.approx((50,50,0,12))
