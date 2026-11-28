from studio import elements,end_group
from list_engine import expand,RowAction
from preview_engine import hierarchy

def records(s,state=None):
    n=elements(s);return expand(s,n,range(len(n)),end_group,(state or {}).get,interactive=True)

def test_nested_loop():
    r=records(r'VStack { ForEach(0..<2) { i in VStack { ForEach(0..<2) { j in Text("\(i):\(j)") } } } }')
    assert [n[3] for n,_,_ in r if n[2]=='Text']==['0:0','0:1','1:0','1:1']
    assert hierarchy([n for n,_,_ in r])[0]==[1,4]

def test_nested_actions():
    r=records('ForEach(0..<2) { i in VStack { ForEach(0..<2) { j in Button("Select") { selected = i + j } } } }')
    assert [f.locals for _,_,f in r if isinstance(f,RowAction)]==[{'i':0,'j':0},{'i':0,'j':1},{'i':1,'j':0},{'i':1,'j':1}]

def test_dependent_range_and_inner_condition():
    r=records(r'ForEach(0..<3) { i in VStack { ForEach(0..<i) { j in if j == 0 { Text("\(i):\(j)") } else { Text("Other") } } } }')
    assert [n[3] for n,_,_ in r if n[2]=='Text']==['1:0','2:0','Other']
