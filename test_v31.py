import unittest
from pathlib import Path
from ide_shell import screen_rows,file_matches
class WorkspaceTests(unittest.TestCase):
    def test_screens(self):
        root=Path('/project'); symbols=[('screen','Home',root/'Views/Home.swift',0,1),('func','home',root/'Other.swift',0,1)]
        self.assertEqual(screen_rows(symbols,root,'views'),symbols[:1]); self.assertEqual(screen_rows(symbols,root,'missing'),[])
    def test_files(self):
        root=Path('/project'); mapping={'1':root/'Views/A.swift','2':root/'Assets/B.png'}
        self.assertEqual(file_matches(mapping,root,'A.SWIFT'),[('1',mapping['1'])])
