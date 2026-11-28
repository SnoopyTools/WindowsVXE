import pytest
from recursive_discovery import suggest,boundary
from test_semantic_protection import fixture


def test_recursive(tmp_path):
    sources={'A.swift':'func feature() { helper() }\n','B.swift':'private func helper() {\n    leaf()\n}\n','C.swift':'private func leaf() {}\n'}
    idx=fixture(tmp_path,sources,[('f','feature()','A.swift',1,6,2),('h','helper()','A.swift',1,18,4),('h','helper()','B.swift',1,14,2),('l','leaf()','B.swift',2,5,4),('l','leaf()','C.swift',1,14,2)])
    assert suggest(tmp_path,idx,[('A.swift',1,1)])==[('B.swift',1,3),('C.swift',1,1)]
    assert (tmp_path/'B.swift').read_text()==sources['B.swift']
    (tmp_path/'D.swift').write_text('leaf()')
    with pytest.raises(ValueError):suggest(tmp_path,idx,[('A.swift',1,1)])

@pytest.mark.parametrize('source,expected',[('private func f() {\n if true { print("}") }\n}\n',(1,3)),('func f() {}',None),('private func f() {} ; func g() {}',None),('private func f() {',None),('private func f() { /x/ }',None),('private func f() {}\n#if DEBUG\n#endif',None)])
def test_boundary(source,expected):assert boundary(source,1,'f')==expected

def test_shared_preserved(tmp_path):
    src='func feature() { helper() }\nprivate func helper() {}\nfunc other() { helper() }\n'
    idx=fixture(tmp_path,{'A.swift':src},[('h','helper()','A.swift',1,18,4),('h','helper()','A.swift',2,14,2),('h','helper()','A.swift',3,16,4)])
    assert suggest(tmp_path,idx,[('A.swift',1,1)])==[]
