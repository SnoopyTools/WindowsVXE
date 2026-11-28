"""XcodeGen project.yml support: spec reading, Studio selection, workflows and the Apple gate."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import yaml

from xcodegen_support import spec_info, specs
from cloud_build import candidates, check_selection
import apple_gate
from analysis_engine import WORKFLOW

SPEC = '''name: grepios
options:
  bundleIdPrefix: com.snoopytools
targets:
  grepios:
    type: application
    platform: iOS
    sources: [Sources]
    scheme: {}
  grepiosTests:
    type: bundle.unit-test
    platform: iOS
    sources: [Tests]
'''


class Spec(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / 'project'
        (self.root / 'Sources').mkdir(parents=True)
        (self.root / 'project.yml').write_text(SPEC)
        (self.root / 'Sources' / 'App.swift').write_text('import SwiftUI\nstruct A: View { var body: some View { Text("Hi") } }\n')

    def tearDown(self):
        self.tmp.cleanup()

    def test_reader(self):
        info = spec_info(self.root / 'project.yml')
        self.assertEqual(info['name'], 'grepios')
        self.assertEqual(info['apps'], ['grepios'])
        self.assertEqual(info['schemes'], ['grepios'])

    def test_studio_offers_and_accepts_spec(self):
        self.assertEqual(specs(self.root), ['project.yml'])
        self.assertIn(('project.yml', 'grepios', ['grepios']), candidates(self.root))
        check_selection(self.root, 'project.yml', 'grepios')
        with self.assertRaises(ValueError):
            check_selection(self.root, 'Sources/App.swift', 'grepios')

    def test_apple_gate_builds_generated_project_without_tripping_integrity(self):
        changes = {self.root / 'Sources' / 'App.swift': (
            (self.root / 'Sources' / 'App.swift').read_text(),
            'import SwiftUI\nstruct A: View { var body: some View { EmptyView() } }\n')}
        out = Path(self.tmp.name) / 'bundle'
        manifest, before, after = apple_gate.prepare(self.root, changes, 'project.yml', 'grepios')
        for folder, files in (('baseline', before), ('proposed', after)):
            for n, b in files.items():
                (out / folder / n).parent.mkdir(parents=True, exist_ok=True)
                (out / folder / n).write_bytes(b)
        (out / 'manifest.json').write_text(json.dumps(manifest))
        calls = []

        def fake_run(args, cwd=None, **kw):
            calls.append((args, Path(cwd)))
            if args[0] == 'xcodegen':                       # writes inside the snapshot, like the real tool
                (Path(cwd) / 'grepios.xcodeproj').mkdir(exist_ok=True)
                (Path(cwd) / 'grepios.xcodeproj' / 'project.pbxproj').write_text('generated')
            return SimpleNamespace(returncode=0)
        receipt = apple_gate.run_pair(out, run=fake_run)
        self.assertEqual((receipt['baseline'], receipt['proposed']), ('passed', 'passed'))
        builds = [a for a, _ in calls if a[0] == 'xcodebuild']
        self.assertEqual(len(builds), 2)
        self.assertTrue(all(b[1] == '-project' and b[2] == 'grepios.xcodeproj' for b in builds))


@unittest.skipIf(os.name == 'nt' or not shutil.which('bash'), 'needs bash')
class WorkflowStep(unittest.TestCase):
    def run_step(self, project):
        run = [s for j in yaml.safe_load(WORKFLOW)['jobs'].values() for s in j['steps']
               if s.get('name') == 'Generate Xcode project (XcodeGen)'][0]['run']
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / 'bin').mkdir()
            (d / 'repo' / 'ios').mkdir(parents=True)
            (d / 'repo' / 'ios' / 'project.yml').write_text(SPEC.replace('name: grepios', 'name: "My App"'))
            stub = d / 'bin' / 'xcodegen'
            stub.write_text('#!/bin/bash\nmkdir -p "My App.xcodeproj"\n')
            stub.chmod(0o755)
            env_file = d / 'env'
            env_file.write_text('')
            env = dict(os.environ, PATH=f'{d / "bin"}{os.pathsep}{os.environ["PATH"]}', PROJECT_PATH=project,
                       GITHUB_ENV=str(env_file))
            r = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', run], cwd=d / 'repo', env=env,
                               capture_output=True, text=True)
            return r.returncode, env_file.read_text()

    def test_generates_and_exports_project(self):
        code, env = self.run_step('ios/project.yml')
        self.assertEqual(code, 0)
        self.assertEqual(env.strip(), 'VXS_PROJECT=ios/My App.xcodeproj')

    def test_normal_project_untouched(self):
        self.assertEqual(self.run_step('App.xcodeproj'), (0, ''))

    def test_rejects_escaping_path(self):
        self.assertNotEqual(self.run_step('../x/project.yml')[0], 0)


class Publishing(unittest.TestCase):
    def test_build_job_read_only_publish_job_separate(self):
        for text in (WORKFLOW, (Path(__file__).resolve().parent / 'signed_workflow.yml').read_text()):
            d = yaml.safe_load(text)
            self.assertEqual(d['permissions'], {'contents': 'read'})
            jobs = d['jobs']
            self.assertEqual(jobs['publish']['permissions'], {'contents': 'write'})
            self.assertFalse(any('xcodebuild' in s.get('run', '') for s in jobs['publish']['steps']))
            self.assertIn('gh release create', jobs['publish']['steps'][-1]['run'])
            build = [k for k in jobs if k != 'publish'][0]
            self.assertNotIn('permissions', jobs[build])


if __name__ == '__main__':
    unittest.main()
