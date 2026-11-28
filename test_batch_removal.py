import pytest
from batch_removal import plan
from test_semantic_protection import fixture


def setup(root):
    a='func feature() {}\nfunc keep() {}\n'; b='feature()\nkeep()\n'
    idx=fixture(root,{'A.swift':a,'B.swift':b},[('a','feature()','A.swift',1,6,2),('a','feature()','B.swift',1,1,4),('b','keep()','A.swift',2,6,2),('b','keep()','B.swift',2,1,4)])
    return idx

def test_multi_file(tmp_path):
    idx=setup(tmp_path);changes,count=plan(tmp_path,[('A.swift',1,1),('B.swift',1,1)],idx)
    assert count==1 and len(changes)==2
    assert changes[tmp_path/'A.swift'][1]=='func keep() {}\n'
    assert (tmp_path/'A.swift').read_text()==changes[tmp_path/'A.swift'][0]

def test_surviving_reference(tmp_path):
    idx=setup(tmp_path)
    with pytest.raises(ValueError,match='surviving'):plan(tmp_path,[('A.swift',1,1)],idx)

@pytest.mark.parametrize('ranges',[[('A.swift',0,1)],[('A.swift',1,3)],[('A.swift',1,2),('A.swift',2,2)],[('../A.swift',1,1)],[]])
def test_invalid_ranges(tmp_path,ranges):
    idx=setup(tmp_path)
    with pytest.raises(ValueError):plan(tmp_path,ranges,idx)

def test_stale(tmp_path):
    idx=setup(tmp_path);(tmp_path/'B.swift').write_text('changed')
    with pytest.raises(ValueError,match='stale'):plan(tmp_path,[('A.swift',1,1)],idx)
