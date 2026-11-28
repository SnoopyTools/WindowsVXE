import os
import base64, json, plistlib, shutil, subprocess, tempfile, unittest, zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from cloud_build import GitHub, candidates, check_selection, freeze, reviewed_files, options, signing_values, submit, template, CLOUD_WORKFLOWS
from build_pipeline import retrieve_run, pipeline
from ipa_verify import inspect_ipa, sha256

SHA='a'*40

def make_ipa(path, signed=False, bundle='com.example.test', extra=(), executable=True):
    with zipfile.ZipFile(path,'w') as z:
        z.writestr('Payload/Test.app/Info.plist',plistlib.dumps({'CFBundleIdentifier':bundle,'CFBundleExecutable':'Test','CFBundleVersion':'12','CFBundleShortVersionString':'1.2'}))
        if executable:z.writestr('Payload/Test.app/Test',bytes.fromhex('cffaedfe')+b'fixture')
        if signed:
            z.writestr('Payload/Test.app/_CodeSignature/CodeResources','synthetic')
            z.writestr('Payload/Test.app/embedded.mobileprovision','synthetic')
        for name,data in extra:z.writestr(name,data)

class CloudTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        p=self.root/'A.xcodeproj/xcshareddata/xcschemes';p.mkdir(parents=True)
        (p/'A.xcscheme').write_text('<Scheme><BuildAction><BuildableReference BlueprintName="App"/></BuildAction></Scheme>')
    def test_project_scheme_and_target(self):self.assertEqual(candidates(self.root),[('A.xcodeproj','A',['App'])])
    def test_workspace_scheme(self):
        p=self.root/'A.xcworkspace';p.mkdir();(p/'contents.xcworkspacedata').write_text('<Workspace><FileRef location="group:A.xcodeproj"/></Workspace>')
        self.assertIn(('A.xcworkspace','A',['App']),candidates(self.root))
    def test_invalid_project(self):
        with self.assertRaises(ValueError):check_selection(self.root,'../A.xcodeproj','A')
    def test_options(self):
        self.assertEqual(options('macos-15','26.3'),('macos-15','26.3'))
        for r,x in [('linux','default'),('macos-15','$(whoami)'),('macos-15','../Xcode')]:
            with self.assertRaises(ValueError):options(r,x)
    def test_frozen_review(self):
        (self.root/'Main.swift').write_text('old');(self.root/'secret.p12').write_text('secret');d=self.root/'.github/workflows';d.mkdir(parents=True);(d/'untrusted.yml').write_text('evil')
        files,blocked=reviewed_files(self.root);snap,rows=freeze(self.root,files,'unsigned');self.addCleanup(snap.cleanup)
        (self.root/'Main.swift').write_text('new');self.assertEqual((Path(snap.name)/'Main.swift').read_text(),'old')
        self.assertIn('secret.p12',blocked);self.assertIn('.github/workflows/untrusted.yml',blocked)
        self.assertFalse((Path(snap.name)/'secret.p12').exists());self.assertEqual(len(list((Path(snap.name)/'.github/workflows').glob('*'))),1)
        self.assertEqual((Path(snap.name)/rows[-1]).read_text(),template('unsigned'))
    def test_register_missing(self):
        api=GitHub();api.cmd=Mock(side_effect=[json.dumps({'tree':[]}), '{}']);api.install('a/b','main','unsigned')
        args,body=api.cmd.call_args.args;self.assertIn('PUT',args);self.assertEqual(base64.b64decode(json.loads(body)['content']).decode(),template('unsigned'));self.assertNotIn('sha',json.loads(body))
    def test_register_existing_identical(self):
        path='.github/workflows/'+CLOUD_WORKFLOWS['unsigned'];api=GitHub();api.cmd=Mock(side_effect=[json.dumps({'tree':[{'path':path}]}),json.dumps({'content':base64.b64encode(template('unsigned').encode()).decode()})]);api.install('a/b','main','unsigned');self.assertEqual(api.cmd.call_count,2)
    def test_register_conflict(self):
        path='.github/workflows/'+CLOUD_WORKFLOWS['unsigned'];api=GitHub();api.cmd=Mock(side_effect=[json.dumps({'tree':[{'path':path}]}),json.dumps({'content':'WA=='})]);
        with self.assertRaisesRegex(RuntimeError,'refusing'):api.install('a/b','main','unsigned')
        self.assertEqual(api.cmd.call_count,2)
    def test_truncated_tree(self):
        api=GitHub();api.cmd=Mock(return_value=json.dumps({'truncated':True}));
        with self.assertRaisesRegex(RuntimeError,'truncated'):api.install('a/b','main','unsigned')
    def test_new_private_repository(self):
        api=GitHub();api.cmd=Mock(side_effect=['ok','ok',json.dumps({'defaultBranchRef':{'name':'main'},'isPrivate':True,'nameWithOwner':'a/b'})]);_,branch=api.repo_info('a/b',True);self.assertEqual(branch,'main');self.assertIn('--private',api.cmd.call_args_list[1].args[0]);self.assertIn('--add-readme',api.cmd.call_args_list[1].args[0])
    def test_empty_existing_repository(self):
        api=GitHub();api.cmd=Mock(side_effect=['ok',json.dumps({'defaultBranchRef':None,'nameWithOwner':'a/b','isPrivate':True})]);
        with self.assertRaisesRegex(RuntimeError,'Empty'):api.repo_info('a/b')
    def test_secret_stdin(self):
        cert=self.root/'a.p12';prof=self.root/'b.mobileprovision';cert.write_bytes(b'certificate');prof.write_bytes(b'profile');calls=[]
        def run(args,**kwargs):
            calls.append((args,kwargs));return SimpleNamespace(returncode=0,stdout='',stderr='')
        api=GitHub(run=run);api.repo_info=Mock(return_value=({'isPrivate':True},'main'));api.signing_secrets('a/b',cert,prof,'private password')
        secret_calls=calls[1:4];self.assertEqual(len(calls),5)
        self.assertEqual(calls[4][0][1:4],['secret','delete','IOS_EXTENSION_PROFILES_BASE64'])   # stale extension profiles cleared
        self.assertEqual(secret_calls[1][1]['input'],'private password');self.assertNotIn('private password',secret_calls[1][0]);self.assertIn('--env',secret_calls[1][0]);self.assertEqual(secret_calls[0][1]['input'],base64.b64encode(b'certificate').decode())
    def test_extension_profiles_secret(self):
        import io,zipfile
        cert=self.root/'a.p12';prof=self.root/'main.mobileprovision';cert.write_bytes(b'certificate');prof.write_bytes(b'profile')
        exts=[self.root/'widget.mobileprovision',self.root/'share.mobileprovision']
        for e in exts:e.write_bytes(b'ext-'+e.name.encode())
        values=signing_values(cert,prof,'p',exts)
        z=zipfile.ZipFile(io.BytesIO(base64.b64decode(values['IOS_EXTENSION_PROFILES_BASE64'])))
        self.assertEqual(sorted(z.namelist()),['share.mobileprovision','widget.mobileprovision'])
        with self.assertRaises(ValueError):signing_values(cert,prof,'p',[prof])
        big=self.root/'big.mobileprovision';big.write_bytes(os.urandom(60000))
        with self.assertRaises(ValueError):signing_values(cert,prof,'p',[big])
    def test_secret_public_rejected(self):
        api=GitHub();api.repo_info=Mock(return_value=({'isPrivate':False},'main'));api.cmd=Mock()
        with self.assertRaises(ValueError):api.signing_secrets('a/b','a','b','secret')
        api.cmd.assert_not_called()
    def test_secret_size(self):
        cert=self.root/'a.p12';cert.write_bytes(b'x'*40000);prof=self.root/'a.mobileprovision';prof.write_bytes(b'p')
        with self.assertRaises(ValueError):signing_values(cert,prof,'p')
    def test_secret_error_does_not_leak(self):
        api=GitHub(run=lambda *a,**k:SimpleNamespace(returncode=1,stdout='SECRET',stderr='SECRET'))
        with self.assertRaisesRegex(RuntimeError,'details withheld') as e:api.cmd(['secret','set','X'],'SECRET',secret=True)
        self.assertNotIn('SECRET',str(e.exception))
    def test_submission(self):
        api=Mock();api.repo_info.return_value=({'isPrivate':True},'main');api.cmd.return_value=SHA;pub=Mock(return_value=SHA);build=Mock(return_value=('42',{},'path'))
        result=submit(self.root,[],'a/b','A.xcodeproj','A','unsigned',self.root,runner='macos-15',xcode='26.3',client=api,publisher=pub,builder=build)
        self.assertEqual(result[0],'42');api.install.assert_called_once_with('a/b','main','unsigned');self.assertTrue(pub.call_args.kwargs['gh_auth']);self.assertTrue(pub.call_args.kwargs['return_sha']);self.assertEqual(build.call_args.kwargs['expected_sha'],SHA);self.assertEqual(build.call_args.kwargs['xcode'],'26.3');self.assertTrue(build.call_args.args[1].startswith('visual-xcode/'))
    @unittest.skipUnless(shutil.which('git'),'git required')
    def test_real_git_snapshot_commit(self):
        from publish_engine import publish
        remote=self.root/'remote.git';subprocess.run(['git','init','--bare',str(remote)],capture_output=True,check=True)
        source=self.root/'source';source.mkdir();(source/'App.xcodeproj').mkdir();(source/'App.xcodeproj'/'project.pbxproj').write_text('fixture');(source/'App.swift').write_text('original')
        files,_=reviewed_files(source);snap,rows=freeze(source,files,'unsigned');self.addCleanup(snap.cleanup)
        (source/'App.swift').write_text('modified after freeze')
        def git_runner(args,**kwargs):return subprocess.run([str(remote) if a=='https://github.com/a/b.git' else a for a in args],**kwargs)
        def pub(*args,**kwargs):return publish(*args,run=git_runner,**kwargs)
        api=Mock();api.repo_info.return_value=({'isPrivate':True},'main')
        def head(args):
            ref=args[1].split('/git/ref/heads/')[1]
            return subprocess.check_output(['git','--git-dir='+str(remote),'rev-parse','refs/heads/'+ref],text=True)
        api.cmd.side_effect=head;builder=Mock(return_value=('42',{},'output'))
        submit(snap.name,rows,'a/b','App.xcodeproj','App','unsigned',self.root,client=api,publisher=pub,builder=builder)
        sha=builder.call_args.kwargs['expected_sha'];self.assertEqual(len(sha),40)
        result=subprocess.check_output(['git','--git-dir='+str(remote),'show',sha+':App.swift'],text=True)
        self.assertEqual(result,'original');self.assertEqual((source/'App.swift').read_text(),'modified after freeze')
    def test_submission_commit_mismatch(self):
        api=Mock();api.repo_info.return_value=({'isPrivate':True},'main');api.cmd.return_value='b'*40;build=Mock()
        with self.assertRaisesRegex(RuntimeError,'does not match'):submit(self.root,[],'a/b','A.xcodeproj','A','unsigned',self.root,client=api,publisher=Mock(return_value=SHA),builder=build)
        build.assert_not_called()
    def test_signed_public_rejected(self):
        api=Mock();api.repo_info.return_value=({'isPrivate':False},'main');pub=Mock()
        with self.assertRaises(ValueError):submit(self.root,[],'a/b','A.xcodeproj','A','signed',self.root,'com.example.app',client=api,publisher=pub)
        pub.assert_not_called();api.install.assert_not_called()
    def test_ipa_metadata(self):
        p=self.root/'a.ipa';make_ipa(p);info=inspect_ipa(p);self.assertEqual(info['version'],'1.2');self.assertEqual(info['sha256'],sha256(p));self.assertFalse(info['signature_verified_locally'])
    def test_ipa_missing_executable(self):
        p=self.root/'a.ipa';make_ipa(p,executable=False)
        with self.assertRaisesRegex(ValueError,'Missing app executable'):inspect_ipa(p)
    def test_ipa_wrong_bundle(self):
        p=self.root/'a.ipa';make_ipa(p)
        with self.assertRaisesRegex(ValueError,'Unexpected'):inspect_ipa(p,'com.other.app')
    def test_ipa_unsafe_path(self):
        p=self.root/'a.ipa';make_ipa(p,extra=[('../escape','x')])
        with self.assertRaisesRegex(ValueError,'Unsafe'):inspect_ipa(p)
    def test_ipa_signature_markers_not_verification(self):
        p=self.root/'a.ipa';make_ipa(p,True);i=inspect_ipa(p);self.assertTrue(i['signature_files_present']);self.assertFalse(i['signature_verified_locally'])
    def run_retrieval(self, receipt='valid', remote_sha=SHA, conclusion='success'):
        calls=[]
        def run(args,**kwargs):
            calls.append(args);out=''
            if args[1:3]==['run','view']:
                out='file.swift:12:3: error: example' if '--log' in args else json.dumps({'status':'completed','conclusion':conclusion,'headSha':remote_sha,'headBranch':'visual-xcode/test','jobs':[]})
            if args[1:3]==['run','download']:
                d=Path(args[args.index('--dir')+1]);d.mkdir();p=d/'test.ipa';make_ipa(p,True)
                if receipt!='missing':(d/'signature-verification.json').write_text(json.dumps({'sha256':sha256(p) if receipt=='valid' else 'wrong','commit':SHA,'run_id':'42','bundle_id':'com.example.test','codesign_verified':True}))
            return SimpleNamespace(returncode=0,stdout=out,stderr='')
        result=retrieve_run('a/b','visual-xcode/test','42','signed',self.root,'com.example.test',expected_sha=SHA,run=run,sleep=lambda _:None)
        return result,calls
    def test_signed_receipt_matching(self):
        (_,status,folder),calls=self.run_retrieval();self.assertTrue(status['artifact_verified']);p=json.loads((Path(folder)/'build-result.json').read_text())['products'][0];self.assertTrue(p['remote_codesign_report_matched']);self.assertFalse(p['signature_verified_locally']);self.assertFalse(any(a[1:3]==['workflow','run'] for a in calls))
    def test_signed_receipt_missing(self):self.assertFalse(self.run_retrieval('missing')[0][1]['artifact_verified'])
    def test_signed_receipt_mismatch(self):self.assertFalse(self.run_retrieval('mismatch')[0][1]['artifact_verified'])
    def test_run_commit_mismatch(self):
        with self.assertRaisesRegex(RuntimeError,'commit differs'):self.run_retrieval(remote_sha='b'*40)
    def test_failed_remote_not_accepted(self):self.assertFalse(self.run_retrieval(conclusion='failure')[0][1]['artifact_verified'])
    def test_retry_does_not_overwrite(self):
        first=self.run_retrieval()[0][2];second=self.run_retrieval()[0][2];self.assertNotEqual(first,second);self.assertTrue(Path(first).exists())
    def test_workflows_static(self):
        for kind in CLOUD_WORKFLOWS:
            t=template(kind);self.assertIn('inputs.runner',t);self.assertIn('-resolvePackageDependencies',t);self.assertIn('persist-credentials: false',t);self.assertIn('contents: read',t)
        self.assertIn('codesign --verify --deep --strict',template('signed'))

if __name__=='__main__':unittest.main()
