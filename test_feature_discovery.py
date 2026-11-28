import pytest
from feature_discovery import discover
from test_semantic_protection import fixture


def test_discovery(tmp_path):
    idx=fixture(tmp_path,{'A.swift':'func feature() {}\nfunc helper() {}\nfunc shared() {}\n','B.swift':'feature()\nhelper()\nshared()\n','C.swift':'shared()\n'},[('f','feature()','A.swift',1,6,2),('f','feature()','B.swift',1,1,4),('h','helper()','A.swift',2,6,2),('h','helper()','B.swift',2,1,4),('s','shared()','A.swift',3,6,2),('s','shared()','B.swift',3,1,4),('s','shared()','C.swift',1,1,4)])
    rows=discover(tmp_path,idx,[('A.swift',1,1),('B.swift',2,3)])
    assert ('Surviving occurrence','feature()','B.swift',1,1,'f') in rows
    assert ('Potential orphan (review only)','helper()','A.swift',2,6,'h') in rows
    assert ('Shared dependency','shared()','C.swift',1,1,'s') in rows
    assert (tmp_path/'A.swift').read_text().startswith('func feature()')
    (tmp_path/'C.swift').write_text('changed')
    with pytest.raises(ValueError,match='stale'):discover(tmp_path,idx,[('A.swift',1,1)])

@pytest.mark.parametrize('selection',[[],[('A.swift',0,1)],[('A.swift',1,2)],[('B.swift',1,1)]])
def test_invalid(tmp_path,selection):
    idx=fixture(tmp_path,{'A.swift':'func f() {}\n'},[('f','f()','A.swift',1,6,2)])
    with pytest.raises(ValueError):discover(tmp_path,idx,selection)

def test_missing_coverage(tmp_path):
    idx=fixture(tmp_path,{'A.swift':'func f() {}\n'},[('f','f()','A.swift',1,6,2)])
    (tmp_path/'Other.swift').write_text('f()')
    with pytest.raises(ValueError,match='Incomplete'):discover(tmp_path,idx,[('A.swift',1,1)])
