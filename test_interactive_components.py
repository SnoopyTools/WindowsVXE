import unittest,tempfile
from pathlib import Path
from studio import mask,end_group,elements
from interactive_components import ComponentPreview

class InteractiveComponents(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.child=self.root/'Card.swift';self.child.write_text('struct Card: View {\n @Binding var enabled: Bool\n var body: some View { VStack { Toggle("Child", isOn: $enabled)\n if enabled { Text("Visible") } else { Text("Hidden") }\n Button("Flip") { enabled.toggle() } } }\n}')
        self.path=self.root/'Parent.swift';self.source='struct Parent: View {\n @State var on = true\n var body: some View { VStack { Card(enabled: $on)\n Card(enabled: $on)\n Card(enabled: .constant(false))\n Toggle("Parent", isOn: $on) } }\n}';self.path.write_text(self.source)
    def model(self,source=None):return ComponentPreview(source or self.source,self.root,self.path,None,mask,end_group,elements)
    def test_shared_state(self):
        m=self.model();ids=[i for i,n in enumerate(m.nodes) if n[2]=='Toggle'];self.assertEqual(len(ids),4)
        keys=[m.control(i,{})[0] for i in ids];self.assertEqual(keys[0],keys[1]);self.assertEqual(keys[0],keys[3]);self.assertIsNone(keys[2]);self.assertEqual([m.control(i,{keys[0]:False})[1] for i in ids],[False]*4)
    def test_conditional(self):
        m=self.model();labels=lambda r:[m.nodes[i][3] for i in m.visible(r,{})[0]]
        self.assertEqual(labels({}).count('Visible'),2);self.assertEqual(labels({m.key('on'):False}).count('Visible'),0)
    def test_button(self):
        m=self.model();i=next(i for i,n in enumerate(m.nodes) if n[2]=='Button');self.assertEqual(m.button(i,{}),{m.key('on'):False})
    def test_nested(self):
        (self.root/'Wrapper.swift').write_text('struct Wrapper: View {\n @Binding var flag: Bool\n var body: some View { Card(enabled: $flag) }\n}');m=self.model(self.source.replace('Card(enabled: $on)','Wrapper(flag: $on)'));self.assertEqual(sum(n[2]=='Toggle' for n in m.nodes),4)
        self.assertEqual(m.control(next(i for i,n in enumerate(m.nodes) if n[2]=='Toggle'),{})[0],m.key('on'))
    def test_source_mapping(self):
        m=self.model();i=next(i for i,n in enumerate(m.nodes) if n[2]=='Toggle');self.assertEqual(m.origin(i)[0],self.child)
    def test_no_disk_mutation(self):
        before=self.path.read_bytes();self.model(self.source.replace('true','false'));self.assertEqual(self.path.read_bytes(),before)
    def test_unsaved_initial(self):
        m=self.model(self.source.replace('true','false'));i=next(i for i,n in enumerate(m.nodes) if n[2]=='Toggle');self.assertFalse(m.control(i,{})[1])
