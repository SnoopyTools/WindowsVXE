import io, tempfile, unittest, zipfile
from pathlib import Path
from project_tools import safe_extract, working_copy

class ImportSafety(unittest.TestCase):
    def check_archive(self, names, valid=False):
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            for name in names:
                info=zipfile.ZipInfo('placeholder');info.filename=name   # keep raw '\\' (Windows would rewrite it)
                z.writestr(info,'data' if not name.endswith('/') else '')
        with tempfile.TemporaryDirectory() as d, zipfile.ZipFile(data) as z:
            root=Path(d)/'out'
            if valid:
                safe_extract(z,root)
                self.assertEqual((root/'App'/'View.swift').read_text(),'data')
            else:
                with self.assertRaises(ValueError):safe_extract(z,root)
                self.assertFalse(root.exists())
    def test_windows_names(self):
        for name in ['NUL.swift','AUX.txt','COM1/a','app./file','app /file','a:b','a?b','a\\b','/absolute','a//b']:
            with self.subTest(name=name):self.check_archive(['safe.swift',name])
    def test_directory_case_collision(self):self.check_archive(['App/A.swift','app/B.swift'])
    def test_file_directory_collision(self):self.check_archive(['App','App/A.swift'])
    def test_valid_nested(self):self.check_archive(['App/','App/View.swift'],True)
    def test_copy_isolation(self):
        import shutil
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'View.swift';source.write_text('original');copy=working_copy(source)
            try:
                (copy/source.name).write_text('edited');self.assertEqual(source.read_text(),'original')
            finally:shutil.rmtree(copy.parent)
