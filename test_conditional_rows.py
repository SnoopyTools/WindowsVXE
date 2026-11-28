from studio import elements,end_group
from list_engine import expand,RowAction
from conditional_engine import visible_conditionals

def records(s,state):
    n=elements(s); ids=visible_conditionals(s,n,range(len(n)),None,state.get,advanced=True)
    return expand(s,n,ids,end_group,state.get,interactive=True)

def test_row_specific_condition():
    s='VStack { ForEach(0..<3) { i in HStack { if i == 1 { Text("Middle") } else { Text("Other") } } } }'
    assert [n[3] for n,_,_ in records(s,{'i':99}) if n[2]=='Text']==['Other','Middle','Other']

def test_row_condition_state():
    s='ForEach(0..<3) { i in if i < limit { Button("Select") { selected = i } } else { Text("Hidden") } }'
    r=records(s,{'limit':2});assert [f.locals for _,_,f in r if isinstance(f,RowAction)]==[{'i':0},{'i':1}]
    assert [n[3] for n,_,_ in r if n[2]=='Text']==['Hidden']

def test_outer_condition():
    s='VStack { if enabled { ForEach(0..<3) { i in if i == 1 { Text("Yes") } else { Text("No") } } } }'
    assert [n[2] for n,_,_ in records(s,{'enabled':False})]==['VStack']

def test_single_conditional():
    s='ForEach(0..<3) { i in if i == 2 { Text("Last") } }'
    assert [n[3] for n,_,_ in records(s,{})]==['Last']
