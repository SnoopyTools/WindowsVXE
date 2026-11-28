import unittest,tempfile
from pathlib import Path
from expanded_preview import expand_mapped,origin_at
from studio import mask,end_group,elements

class ComponentArgumentsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def file(self,name,source):
        p=self.root/name;p.write_text(source);return p
    def render(self,source):
        p=self.file('Caller.swift',source);return expand_mapped(source,self.root,mask,end_group,path=p)
    def card(self):
        return self.file('Card.swift','struct Card: View {\n let title: String\n var size: Double = 18\n var body: some View { Text(title).font(.system(size: size)) }\n}')
    def test_literals_defaults_and_provenance(self):
        p=self.card();out,spans,_=self.render('Card(title: "Hello")');self.assertIn('Text("Hello").font(.system(size: 18))',out)
        self.assertEqual(origin_at(spans,out.index('Text')),(p,p.read_text().index('Text'),False));self.assertTrue(origin_at(spans,out.index('"Hello"'))[2]);self.assertEqual(elements(out)[1][3],'Hello')
    def test_multiple_instances(self):
        self.card();out,_,_=self.render('Card(title: "One")\nCard(title: "Two", size: 22)');self.assertIn('Text("One")',out);self.assertIn('Text("Two").font(.system(size: 22))',out)
    def test_nested_forwarding(self):
        self.card();self.file('Outer.swift','struct Outer: View {\n let name: String\n var body: some View { Card(title: name) }\n}');out,_,_=self.render('Outer(name: "Nested")');self.assertIn('Text("Nested")',out)
    def test_binding(self):
        self.file('Switch.swift','struct Switch: View {\n @Binding var enabled: Bool\n var body: some View { Toggle("Enabled", isOn: $enabled) }\n}');out,_,_=self.render('@State var on = true\nSwitch(enabled: $on)');self.assertIn('Toggle("Enabled", isOn: .constant(true))',out)
    def test_constant(self):
        self.file('Switch.swift','struct Switch: View {\n @Binding var enabled: Bool\n var body: some View { Toggle("Enabled", isOn: $enabled) }\n}');out,_,_=self.render('Switch(enabled: .constant(false))');self.assertIn('isOn: .constant(false)',out)
    def test_unsupported(self):
        self.card()
        for source in ['Card(title: model.name)','Card(title: "Hi", size: false)','Card(title: "Hi", title: "Again")','Card()','Card(title: "Hi") { Text("Trailing") }','Card(title: "Hi", unknown: 1)']:
            with self.subTest(source=source):self.assertEqual(self.render(source)[0],source)
    def test_commas_in_strings(self):
        self.card();self.assertIn('Text("A, B")',self.render('Card(title: "A, B")')[0])
    def test_custom_initializer(self):
        self.file('Card.swift','struct Card: View {\n let title: String\n var body: some View { Text(title) }\n init(title: String) { self.title = title }\n}');self.assertEqual(self.render('Card(title: "Hi")')[0],'Card(title: "Hi")')
    def test_no_mutation(self):
        p=self.card();old=p.read_bytes();self.render('Card(title: "Hi")');self.assertEqual(p.read_bytes(),old)
    def test_legacy_local_state_view(self):
        self.file('StateCard.swift','struct StateCard: View {\n @State var enabled = true\n var body: some View { Toggle("Enabled", isOn: $enabled) }\n}');self.assertIn('Toggle("Enabled"',self.render('StateCard()')[0])
    def test_shadowed_parameter(self):
        self.file('Card.swift','struct Card: View {\n let title: String\n var body: some View { let title = "Local"; Text(title) }\n}');self.assertEqual(self.render('Card(title: "Hi")')[0],'Card(title: "Hi")')
