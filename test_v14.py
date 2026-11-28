import unittest,tempfile
from pathlib import Path
from expanded_preview import expand
from studio import mask,end_group
class ExpansionTests(unittest.TestCase):
    def test_cross_file(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d,'Card.swift').write_text('struct Card: View { var body: some View { Text("Hello") } }')
            self.assertIn('Text("Hello")',expand('Card()',d,mask,end_group))
            self.assertEqual(expand('Card(value: 1)',d,mask,end_group),'Card(value: 1)')
            self.assertEqual(expand('// Card()',d,mask,end_group),'// Card()')
    def test_recursion_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d,'Card.swift');p.write_text('struct Card: View { var body: some View { Card() } }')
            self.assertLess(len(expand('Card()',d,mask,end_group)),100)
            Path(d,'Other.swift').write_text(p.read_text())
            self.assertEqual(expand('Card()',d,mask,end_group),'Card()')
