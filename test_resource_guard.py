import tempfile,unittest
from pathlib import Path
from resource_guard import check_resources
class ResourceGuard(unittest.TestCase):
    def test_selector(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'Main.storyboard').write_text('<action selector="refresh:"/>')
            with self.assertRaisesRegex(ValueError,'refresh'):check_resources(root,['refresh'])
            check_resources(root,['refreshOther'])
    def test_objc(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'Controller.m').write_text('@selector(refresh:)')
            with self.assertRaisesRegex(ValueError,'Controller.m'):check_resources(root,['refresh'])
    def test_binary_resource_fails_closed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'Info.plist').write_bytes(b'\xff')
            with self.assertRaisesRegex(ValueError,'Cannot inspect'):check_resources(root,['refresh'])
    def test_binary_plist(self):
        import plistlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'Info.plist').write_bytes(plistlib.dumps({'nested':[{'class':'Screen'}]},fmt=plistlib.FMT_BINARY))
            with self.assertRaisesRegex(ValueError,'Screen'):check_resources(root,['Screen'])
            check_resources(root,['OtherScreen'])
    def test_utf16_strings(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'Localizable.strings').write_bytes('"name" = "Screen";'.encode('utf-16'))
            with self.assertRaisesRegex(ValueError,'Screen'):check_resources(root,['Screen'])
    def test_xml_entity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'Main.storyboard').write_text('<view customClass="Scr&#101;en"/>')
            with self.assertRaisesRegex(ValueError,'Screen'):check_resources(root,['Screen'])
    def test_core_data(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);model=root/'Model.xcdatamodel';model.mkdir();(model/'contents').write_text('<entity representedClassName="Screen"/>')
            with self.assertRaisesRegex(ValueError,'Screen'):check_resources(root,['Screen'])
    def test_openstep_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'Localizable.strings').write_text(r'"name" = "Scr\U0065en";')
            with self.assertRaisesRegex(ValueError,'Screen'):check_resources(root,['Screen'])
    def test_symlink_directory(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            root=Path(d);(root/'Resources').symlink_to(outside,target_is_directory=True)
            with self.assertRaisesRegex(ValueError,'outside working copy'):check_resources(root,['Screen'])
    def test_malformed_xml(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'Main.storyboard').write_text('<view>')
            with self.assertRaisesRegex(ValueError,'Cannot inspect'):check_resources(root,['Screen'])
