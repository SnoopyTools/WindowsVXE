import unittest, tempfile, zipfile, json
from pathlib import Path
from project_tools import discover, asset, release_args, safe_extract
class ReleaseCandidate(unittest.TestCase):
    def test_discovery(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'A.xcodeproj'/'xcshareddata'/'xcschemes';p.mkdir(parents=True);(p/'A.xcscheme').touch()
            (Path(d)/'A.xcodeproj'/'project.xcworkspace').mkdir()
            self.assertEqual(discover(d),(['A.xcodeproj'],['A']))
    def test_asset(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'Assets.xcassets'/'Logo.imageset';p.mkdir(parents=True);(p/'logo.png').touch();(p/'Contents.json').write_text(json.dumps({'images':[{'filename':'logo.png'}]}));self.assertEqual(asset(d,'Logo'),p/'logo.png');self.assertIsNone(asset(d,'../Logo'))
    def test_release(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'A.ipa'
            with zipfile.ZipFile(p,'w') as z:z.writestr('Payload/A.app/Info.plist','test')
            a=release_args('owner/repo','v1.0',p);self.assertIn('--draft',a);self.assertIn('--verify-tag',a)
            with self.assertRaises(ValueError):release_args('owner/repo','--bad',p)
    def test_zip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'bad.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('../escape','test')
            with zipfile.ZipFile(p) as z:
                with self.assertRaises(ValueError):safe_extract(z,Path(d)/'out')
    def test_workflow(self):
        s=Path(__file__).with_name('simulator_workflow.yml').read_text();self.assertIn('xcrun simctl launch',s);self.assertIn('screenshot',s)
