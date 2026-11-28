from studio import elements,end_group
from conditional_engine import visible_conditionals
from list_engine import expand,values

def labels(s, state):
    n=elements(s); ids=visible_conditionals(s,n,range(len(n)),None,state.get,advanced=True)
    return [node[3] for node,_,_ in expand(s,n,ids,end_group,state.get)]

def test_chain():
    s='VStack { if count < 1 { Text("zero") } else if count < 3 { Text("few") } else { Text("many") } }'
    for v,label in [(0,'zero'),(2,'few'),(5,'many')]:assert labels(s,{'count':v})==['VStack',label]

def test_unknown_chain():
    s='VStack { if unknown { Text("a") } else if true { Text("b") } else { Text("c") } }'
    assert labels(s,{})==['VStack','a','b','c']

def test_dynamic_rows():
    s=r'VStack { ForEach(0..<count) { i in Text("Row \(i + 1)") } }'
    assert labels(s,{'count':3})==['VStack','Row 1','Row 2','Row 3']
    assert labels(s,{'count':0})==['VStack']

def test_bounds():
    assert values('0..<count',{'count':51}.get) is None
    assert values('0..<count',{'count':1.5}.get) is None
    assert values('1...count',{'count':3}.get)==[1,2,3]
