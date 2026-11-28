import unittest
from pathlib import Path
from cascade_engine import plan_feature
from source_tools import mask
from studio import end_group
class CascadeTests(unittest.TestCase):
 def run_plan(self, extra=''):
    p=Path('A.swift');q=Path('B.swift');a='Button("A") { first() }\nprivate func first() { second() }\nprivate func unrelated() {}\n'+extra;b='private func second() {}\n';files={p:(a,mask(a)),q:(b,mask(b))};return plan_feature(files,p,0,a.index('\n'),mask,end_group)
 def test_chain(self):
    changes,names=self.run_plan();self.assertEqual({n for p,n in names},{'first','second'});self.assertIn('unrelated',changes[Path('A.swift')][1]);self.assertEqual(len(changes),2)
 def test_shared(self):
    changes,names=self.run_plan('func keep() { first() }\n');self.assertEqual(names,[]);self.assertEqual(len(changes),1)
 def test_string_reference(self):
    changes,names=self.run_plan('let name = "second"\n');self.assertEqual([n for p,n in names],['first'])
