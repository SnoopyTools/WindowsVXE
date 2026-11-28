from storyboard_tools import add_constraint,remove_constraint,constraints
from autolayout import preview
from test_constraint_edit import SOURCE
import pytest

def test_fixed_height():
    new=add_constraint(SOURCE,'a','height',constant=44)
    assert preview(new,0,100,100)[0].children[0].frame==(5,2,10,44)
    row=next(r for r in constraints(new,'a') if r['first_attribute']=='height')
    assert preview(remove_constraint(new,row['id']),0,100,100)[0].children[0].frame==(5,2,10,12)

def test_parent_alignment():
    new=add_constraint(SOURCE,'a','top',second='root',second_attribute='top',constant=20)
    assert preview(new,0,100,100)[0].children[0].frame==(5,20,10,12)

@pytest.mark.parametrize('kwargs',[dict(attribute='top'),dict(attribute='width',constant=-1),dict(attribute='top',second='root',second_attribute='width'),dict(attribute='width',second='a',second_attribute='width')])
def test_invalid_creation(kwargs):
    with pytest.raises(ValueError):add_constraint(SOURCE,'a',**kwargs)

def test_removal_external_reference():
    with pytest.raises(ValueError):remove_constraint(SOURCE.replace('</document>','<reference ref="w"/></document>'),'w')

def test_comment_preserved():
    source=SOURCE.replace('<objects>','<!-- keep --><objects>')
    assert '<!-- keep -->' in remove_constraint(add_constraint(source,'a','height',constant=20),'w')
