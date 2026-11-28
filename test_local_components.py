import unittest
import test_interactive_components as base
from interactive_components import ComponentPreview

class LocalComponents(unittest.TestCase):
    setUp=base.InteractiveComponents.setUp
    model=base.InteractiveComponents.model
    def test_independent_local_state(self):
        self.child.write_text('struct Card: View {\n @Binding var enabled: Bool\n @State private var local = false\n var body: some View { VStack { Toggle("Local", isOn: $local)\n Button("Flip") { local.toggle() }\n if local { Text("Shown") } } }\n}')
        m=self.model(); ids=[i for i,n in enumerate(m.nodes) if n[3]=='Local'];self.assertEqual(len(ids),3)
        keys=[m.control(i,{})[0] for i in ids]; self.assertTrue(all(keys));self.assertEqual(len(set(keys)),3)
        runtime={keys[0]:True};self.assertEqual([m.control(i,runtime)[1] for i in ids],[True,False,False]);self.assertEqual(sum(m.nodes[i][3]=='Shown' for i in m.visible(runtime,{})[0]),1)
        b=next(i for i,n in enumerate(m.nodes) if n[2]=='Button');self.assertEqual(m.button(b,runtime),{keys[0]:False})
    def test_nested_local_forwarding(self):
        (self.root/'Wrapper.swift').write_text('struct Wrapper: View {\n @State var flag = false\n var body: some View { Card(enabled: $flag) }\n}')
        m=self.model(self.source.replace('Card(enabled: $on)','Wrapper()')); ids=[i for i,n in enumerate(m.nodes) if n[3]=='Child'];keys=[m.control(i,{})[0] for i in ids];self.assertTrue(keys[0]);self.assertNotEqual(keys[0],keys[1]);self.assertIsNone(keys[2]);self.assertTrue(m.control(ids[0],{keys[0]:True})[1])
