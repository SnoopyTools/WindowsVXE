import pytest
from autolayout import preview, _feasible
from test_constraint_edit import SOURCE
from test_hierarchy_layout import SOURCE as HIERARCHY,c

@pytest.mark.parametrize('bad',['1:2:3','-1:-1','inf:inf','2','0:1'])
def test_invalid_standalone_multiplier(bad):
    root,w=preview(SOURCE.replace('id="w"',f'id="w" multiplier="{bad}"'),0,100,100)
    assert root.children[0].frame==(1,2,10,12)
    assert any('unsupported' in x for x in w)

@pytest.mark.parametrize('bad',['1:2:3','-1:-1','inf:inf'])
def test_invalid_hierarchy_multiplier(bad):
    root,w=preview(HIERARCHY.format(c('a','leading','b','leading',extra=f'multiplier="{bad}"')),0,100,100)
    assert root.children[0].children[0].frame==(1,2,10,12)
    assert any('unsupported' in x for x in w)

def test_placeholder_does_not_disable_local_layout():
    s=SOURCE.replace('id="w"','id="w" placeholder="YES" constant_unused="1"')
    root,w=preview(s,0,100,100)
    assert root.children[0].frame==(5,2,10,12)
    assert not any('unsupported' in x for x in w)

def test_placeholder_does_not_disable_hierarchy():
    s=HIERARCHY.format(c('a','leading','p','leadingMargin')+c('a','leading','b','leading',extra='placeholder="YES"'))
    root,w=preview(s,0,100,100)
    assert root.children[0].children[0].frame[0]==7
    assert not any('unsupported' in x for x in w)

def test_nonnegative_free_dimensions_without_explicit_inequalities():
    # width = height - 20; seed height 10 gives invalid width, but height 20 is feasible.
    values,_=_feasible([[0,0,1,-1,-20]],[],[0,0,10,10])
    assert values==pytest.approx([0,0,0,20])

def test_impossible_negative_required_width():
    values,_=_feasible([[0,0,1,0,-20]],[],[0,0,10,10])
    assert values is None

@pytest.mark.parametrize('width,height',[(320,568),(390,844),(430,932),(844,390)])
def test_account_fixture_resizes_and_navigates(width,height):
    from pathlib import Path
    from storyboard_tools import navigation_target
    path=Path(__file__).parent/'Demo'/'UIKitAccount.storyboard'
    original=path.read_bytes(); source=original.decode('utf-8')
    root,w=preview(source,1,width,height,safe_area=(44,0,34,0))
    panel,footer=root.children; heading,button=panel.children
    assert panel.frame==pytest.approx((16,64,width-32,200))
    assert heading.frame==pytest.approx((16,12,width-64,24))
    assert button.frame==pytest.approx((16,60,width-64,44))
    assert footer.frame==pytest.approx((32,284,width-64,20))
    assert navigation_target(source,button.segues)==2
    assert not any('unsupported' in x or 'conflicting' in x for x in w)
    assert path.read_bytes()==original

@pytest.mark.parametrize('initial,expected',[('nav',2),('tabs',2),('a',0),('missing',0)])
def test_initial_container_resolution(initial,expected):
    from storyboard_tools import initial_screen
    from test_tab_navigation import TABS
    assert initial_screen(TABS.replace('<document>',f'<document initialViewController="{initial}">'))==expected

def test_invalid_initial_container_remains_inspectable():
    from storyboard_tools import initial_screen
    from test_priority_navigation import NAV
    s=NAV.replace('<document>','<document initialViewController="nav">').replace('destination="c" kind="relationship"','destination="nav" kind="relationship"')
    assert initial_screen(s)==1
