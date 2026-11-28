from studio import elements,end_group,mask
from list_engine import expand,RowAction
from interactive_components import ComponentPreview


def model(tmp_path):
    child=tmp_path/'Card.swift'
    child.write_text('struct Card: View {\n @Binding var enabled: Bool\n @State var selected = 0\n var body: some View { VStack { ForEach(0..<3) { i in Button("Select") { selected = i } } } }\n}')
    p=tmp_path/'Parent.swift';s='struct Parent: View {\n @State var on = true\n var body: some View { VStack { Card(enabled: $on) Card(enabled: $on) } }\n}';p.write_text(s)
    return ComponentPreview(s,tmp_path,p,None,mask,end_group,elements)


def test_independent_generated_state(tmp_path):
    m=model(tmp_path);ids,_=m.visible({},{});r=expand(m.text,m.nodes,ids,end_group,lambda n:m.lookup(n,{}),interactive=True)
    actions=[f for _,_,f in r if isinstance(f,RowAction)]
    assert len(actions)==6
    a=m.button(actions[2].origin,{},actions[2].locals);b=m.button(actions[5].origin,{},actions[5].locals)
    assert list(a.values())==list(b.values())==[2.0]
    assert set(a).isdisjoint(b)


def test_unforwarded_parent_state(tmp_path):
    m=model(tmp_path);p=tmp_path/'Card.swift';p.write_text(p.read_text().replace('selected = i','on = true'))
    m=ComponentPreview(m.source,tmp_path,m.path,None,mask,end_group,elements)
    ids,_=m.visible({},{});actions=[f for _,_,f in expand(m.text,m.nodes,ids,end_group,lambda n:m.lookup(n,{}),interactive=True) if isinstance(f,RowAction)]
    assert actions and all(m.button(f.origin,{},f.locals) is None for f in actions)


def test_single_button_rows():
    s='ForEach(0..<3) { i in Button("Select") { selected = i } }';n=elements(s)
    assert len([f for _,_,f in expand(s,n,range(len(n)),end_group,{}.get,interactive=True) if isinstance(f,RowAction)])==3
