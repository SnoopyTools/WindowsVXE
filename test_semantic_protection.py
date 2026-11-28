import json,hashlib,pytest
from semantic_removal import verify

def fixture(root, sources, rows):
    for name,source in sources.items(): (root/name).write_text(source,encoding='utf-8')
    index=root/'index.json'
    index.write_text(json.dumps({'version':1,'files':{n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in sources},'occurrences':[dict(usr=u,name=n,file=f,line=l,column=c,roles=r) for u,n,f,l,c,r in rows]}))
    return index

def test_indexed_class_storyboard(tmp_path):
    old='class AccountController {}\n'; idx=fixture(tmp_path,{'A.swift':old},[('a','AccountController','A.swift',1,7,2)])
    (tmp_path/'Main.storyboard').write_text('<viewController customClass="AccountController"/>')
    with pytest.raises(ValueError,match='non-Swift'):verify(tmp_path,idx,{tmp_path/'A.swift':(old,'')})

def test_partial_reference_rejected(tmp_path):
    a='func refresh() {}\n'; b='refresh()\n'; idx=fixture(tmp_path,{'A.swift':a,'B.swift':b},[('a','refresh()','A.swift',1,6,2),('a','refresh()','B.swift',1,1,4)])
    with pytest.raises(ValueError,match='partial'):verify(tmp_path,idx,{tmp_path/'A.swift':(a,''),tmp_path/'B.swift':(b,'fresh()\n')})

def test_overload_distinct_usr(tmp_path):
    a='func refresh() {}\n'; b='refresh(1)\n'; idx=fixture(tmp_path,{'A.swift':a,'B.swift':b},[('a','refresh()','A.swift',1,6,2),('b','refresh(_:)','B.swift',1,1,4)])
    assert verify(tmp_path,idx,{tmp_path/'A.swift':(a,'')})==1

def test_unicode_partial_declaration(tmp_path):
    a='func café() {}\n'; idx=fixture(tmp_path,{'A.swift':a},[('a','café()','A.swift',1,6,2)])
    with pytest.raises(ValueError,match='partial'):verify(tmp_path,idx,{tmp_path/'A.swift':(a,'func caf() {}\n')})

@pytest.mark.parametrize('usr,name',[('','refresh()'),('a','')])
def test_empty_identity(tmp_path,usr,name):
    a='func refresh() {}\n'; idx=fixture(tmp_path,{'A.swift':a},[(usr,name,'A.swift',1,6,2)])
    with pytest.raises(ValueError,match='Invalid occurrence'):verify(tmp_path,idx,{tmp_path/'A.swift':(a,'')})
