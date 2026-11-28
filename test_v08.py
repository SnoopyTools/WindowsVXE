import unittest,tempfile,subprocess,shutil
from pathlib import Path
from publish_engine import inventory,publish,diagnostics
class PublishTests(unittest.TestCase):
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'Main.swift').write_text('import SwiftUI');(p/'.env').write_text('secret');(p/'cert.p12').touch()
            files,blocked=inventory(p);self.assertEqual(files,[Path('Main.swift')]);self.assertEqual(set(blocked),{'.env','cert.p12'})
    def test_diagnostics(self):
        log='Build\t2026-01-01T00:00:00Z\t/Users/runner/Main.swift:12:5: error: cannot find x\n'
        self.assertEqual(diagnostics(log)[0],('error','/Users/runner/Main.swift',12,5,'cannot find x'))
    @unittest.skipUnless(shutil.which('git'),'git required')
    def test_publish_local(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);remote=p/'remote.git';subprocess.run(['git','init','--bare',str(remote)],capture_output=True,check=True)
            root=p/'src';root.mkdir();(root/'Main.swift').write_text('import SwiftUI')
            def runner(args,**kwargs):
                return subprocess.run([str(remote) if a=='https://github.com/example/repo.git' else a for a in args],**kwargs)
            publish(root,'example/repo','visual-xcode/test',[Path('Main.swift')],runner)
            self.assertIn('import SwiftUI',subprocess.check_output(['git','--git-dir='+str(remote),'show','visual-xcode/test:Main.swift'],text=True))
            with self.assertRaisesRegex(RuntimeError,'already exists'):publish(root,'example/repo','visual-xcode/test',[Path('Main.swift')],runner)
