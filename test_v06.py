import unittest, tempfile
from pathlib import Path
from studio import mask, elements
from feature_engine import review, binding_destinations, button_destination
from analysis_engine import index_project
class Test(unittest.TestCase):
    def test_sheet(self):
        s='Button("Open") { show = true }.sheet(isPresented: $show) { SettingsView() }'
        self.assertEqual(button_destination(mask(s),binding_destinations(s,mask(s)),['SettingsView']),'SettingsView')
    def test_ambiguous(self):
        self.assertIsNone(button_destination('a = true; b = true',[('a','A'),('b','B')],['A','B']))
    def test_review(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'A.swift'; s='Button("Run") { run() }\nfunc run() {}\nfunc other() { run() }';p.write_text(s)
            files,syms=index_project(Path(d),mask);a,b,*_=elements(s)[0]; rows=review(files,syms,p,a,b,mask(s));self.assertEqual(rows[0][1],'run');self.assertEqual(rows[0][4],2)
if __name__=='__main__':unittest.main()
