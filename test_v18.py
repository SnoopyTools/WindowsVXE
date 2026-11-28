import unittest, shutil
from pathlib import Path
from syntax_guard import check_changes
from compiler_syntax import SyntaxResult

class GuardTests(unittest.TestCase):
    def test_new_error(self):
        def parse(s): return SyntaxResult(s=='ok','','bad')
        rows=check_changes({Path('a.swift'):('ok','bad')},parse)
        self.assertEqual(rows[0][1],'failed')
    def test_baseline_error(self):
        self.assertEqual(check_changes({Path('a.swift'):('bad','worse')},lambda s:SyntaxResult(False,'','error'))[0][1],'baseline-invalid')
    def test_failure(self):
        def parse(s): raise TimeoutError('timeout')
        self.assertEqual(check_changes({Path('a.swift'):('a','b')},parse)[0][1],'unavailable')
    def test_skips(self):
        self.assertEqual(check_changes({Path('a.xml'):('a','b'),Path('b.swift'):('a','a')},None),[])
    @unittest.skipUnless(shutil.which('swiftc'),'Swift unavailable')
    def test_real(self):
        p=Path('a.swift')
        self.assertEqual(check_changes({p:('func a() {}','func a( {')})[0][1],'failed')
        self.assertEqual(check_changes({p:('func a() {}','func b() {}')})[0][1],'passed')
