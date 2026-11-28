from studio import elements,end_group
from list_engine import expand,RowAction
from button_state import simulate

def test_generated_actions():
    s='@State var total = 0\nVStack { ForEach(0..<3) { i in HStack { Text("Row") Button("Select") { total = i } } } }'
    n=elements(s);r=expand(s,n,list(range(len(n))),end_group,{}.get,interactive=True)
    actions=[f for _,_,f in r if isinstance(f,RowAction)]
    assert len(actions)==3
    assert [simulate(f,s,{}.get,end_group,f.locals) for f in actions]==[{'total':0.0},{'total':1.0},{'total':2.0}]

def test_row_local_not_mutable():
    assert simulate('Button("Go") { i = 2 }','@State var i = 0',{}.get,end_group,{'i':1}) is None

def test_atomic_unsupported_action():
    assert simulate('Button("Go") { total = i; unknown() }','@State var total = 0',{}.get,end_group,{'i':1}) is None
