from studio import elements,end_group
from list_engine import expand
from preview_engine import hierarchy,layout

def records(s,state=None):
    n=elements(s);return expand(s,n,list(range(len(n))),end_group,(state or {}).get)

def test_nested_row_hierarchy():
    s=r'VStack { ForEach(0..<count) { i in HStack { Image("icon") VStack { Text("Row \(i)") Text("Value \(i * 2)") } } } Text("End") }'
    r=records(s,{'count':2});n=[x[0] for x in r];h=hierarchy(n)
    assert h[0]==[1,6,11]
    assert h[1]==[2,3] and h[3]==[4,5] and h[6]==[7,8]
    assert [x[3] for x in n if x[2]=='Text']==['Row 0','Value 0','Row 1','Value 2','End']
    assert all(x[1] is None for x in r[1:-1]);assert len(layout(n,300)[0])==len(n)

def test_empty_nested_rows():
    assert [x[0][2] for x in records('VStack { ForEach(0..<0) { i in HStack { Text(i) } } }')]==['VStack']

def test_unsupported_control_not_expanded():
    assert all(x[1] is not None for x in records('ForEach(0..<2) { i in HStack { Button("Go") {} } }'))

def test_literal_array_layout():
    s=r'ForEach(["A", "B"], id: \.self) { item in HStack { Text(item) Divider() } }'
    assert [x[0][3] for x in records(s) if x[0][2]=='Text']==['A','B']
