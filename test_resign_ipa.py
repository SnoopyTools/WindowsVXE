import datetime
import plistlib
import sys
import tempfile
import unittest
from pathlib import Path

import resign_ipa as R

FUTURE = datetime.datetime(2099, 1, 1)


def profile(bundle, team='TEAM123456', **kw):
    p = {'Name': bundle + ' AdHoc', 'TeamIdentifier': [team], 'ExpirationDate': FUTURE,
         'ProvisionedDevices': ['00008110-000'], 'Entitlements': {
             'application-identifier': f'{team}.{bundle}', 'com.apple.developer.team-identifier': team,
             'get-task-allow': False, 'com.apple.security.application-groups': ['group.x']}}
    p.update(kw)
    return p


def bundle(path, bid):
    path.mkdir(parents=True)
    (path / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': bid}))
    return path


class Resign(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.app = bundle(base / 'Demo.app', 'com.x.demo')
        bundle(self.app / 'PlugIns' / 'Widget.appex', 'com.x.demo.widget')
        bundle(self.app / 'PlugIns' / 'Share.appex', 'com.x.demo.share')
        (self.app / 'Frameworks' / 'Kit.framework').mkdir(parents=True)
        (self.app / 'Frameworks' / 'libswiftX.dylib').write_bytes(b'')
        self.files = {}
        for bid in ('com.x.demo', 'com.x.demo.widget', 'com.x.demo.share'):
            f = base / (bid + '.mobileprovision')
            f.write_bytes(b'profile-bytes-' + bid.encode())
            self.files[f] = profile(bid)

    def tearDown(self):
        self.tmp.cleanup()

    def run_sign(self, files=None):
        calls = []

        def runner(cmd, **kw):
            calls.append((cmd, kw))
            if cmd[0] == 'codesign' and '--entitlements' in cmd:
                ent = plistlib.loads(Path(cmd[cmd.index('--entitlements') + 1]).read_bytes())
                calls[-1] = (cmd, dict(kw, ent=ent))

            class R_:
                stdout = b''
            return R_()
        files = files or self.files
        steps = R.sign(self.app, list(files), 'Apple Distribution', Path(self.tmp.name) / 'out' / 'App.ipa',
                       runner=runner, decoder=lambda p: files[Path(p)])
        return steps, calls

    def test_inside_out_with_matching_profiles(self):
        steps, calls = self.run_sign()
        signs = [c for c, kw in calls if c[0] == 'codesign' and '--verify' not in c]
        names = [Path(c[-1]).name for c in signs]
        self.assertEqual(names[-1], 'Demo.app')
        self.assertLess(names.index('Kit.framework'), names.index('Demo.app'))
        self.assertLess(names.index('Widget.appex'), names.index('Demo.app'))
        self.assertIn('libswiftX.dylib', names)
        self.assertEqual((self.app / 'PlugIns/Widget.appex/embedded.mobileprovision').read_bytes(),
                         b'profile-bytes-com.x.demo.widget')
        self.assertEqual((self.app / 'embedded.mobileprovision').read_bytes(), b'profile-bytes-com.x.demo')
        ents = [kw['ent'] for c, kw in calls if 'ent' in kw]
        self.assertTrue(all(e['get-task-allow'] is False for e in ents))
        self.assertEqual({e['application-identifier'] for e in ents},
                         {'TEAM123456.com.x.demo', 'TEAM123456.com.x.demo.widget', 'TEAM123456.com.x.demo.share'})
        fw = next(c for c, kw in calls if c[-1].endswith('Kit.framework'))
        self.assertNotIn('--entitlements', fw)
        self.assertTrue(any(c[:2] == ['codesign', '--verify'] for c, kw in calls))
        zipcmd = calls[-1]
        self.assertEqual(zipcmd[0][:3], ['ditto', '-c', '-k'])

    def test_missing_extension_profile(self):
        files = {f: p for f, p in self.files.items() if 'share' not in f.name}
        with self.assertRaisesRegex(R.SigningError, 'Share.appex'):
            self.run_sign(files)

    def test_rejects_wildcard_expired_development_and_mixed_team(self):
        f = next(iter(self.files))
        for bad, msg in ((profile('com.x.*'), 'wildcard'),
                         (profile('com.x.demo', ExpirationDate=datetime.datetime(2000, 1, 1)), 'expired'),
                         (profile('com.x.demo', ProvisionedDevices=None), 'ad hoc')):
            files = dict(self.files)
            files[f] = bad
            with self.assertRaisesRegex(R.SigningError, msg):
                self.run_sign(files)
        files = dict(self.files)
        files[f] = profile('com.x.demo', team='OTHER00000')
        with self.assertRaises(R.SigningError):
            self.run_sign(files)

    def test_workflow_embeds_identical_script(self):
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'tools'))
        from embed_resign import embedded
        base = Path(__file__).resolve().parent
        wf = (base / 'signed_workflow.yml').read_text()
        self.assertEqual(embedded(wf), (base / 'resign_ipa.py').read_text())
        self.assertLess(wf.index('unset CERTIFICATE CERT_PASSWORD PROFILE EXTRA_PROFILES'), wf.index('CODE_SIGNING_ALLOWED=NO'))


if __name__ == '__main__':
    unittest.main()
