"""Repeatable acceptance exercise; local preparation is NOT Apple build evidence."""
import argparse, json, os, platform, shutil, subprocess, zipfile
from pathlib import Path
from analysis_engine import WORKFLOW, index_project
from apple_gate import export_bundle, run_pair, snapshot, verify_receipt
from cascade_engine import plan_feature
from cloud_build import candidates
from ipa_verify import inspect_ipa
from removal_engine import apply
from source_tools import mask, end_group

BASE=Path(__file__).resolve().parent
PROJECT='AcceptanceApp.xcodeproj'
SCHEME='AcceptanceApp'
BUNDLE='org.visualxcodestudio.acceptance'


def prepare(output):
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=True)
    root=output/'working';shutil.copytree(BASE/'acceptance',root)
    originals=snapshot(root)
    if candidates(root)!=[(PROJECT,SCHEME,[SCHEME])]:raise RuntimeError('Scheme detection failed')
    p=root/'AcceptanceApp.swift';old=p.read_text(encoding='utf-8');files,_=index_project(root,mask)
    start=old.index('Button("Optional feature")');end=end_group(mask(old),old.index('{',start))
    changes,names=plan_feature(files,p,start,end,mask,end_group)
    if [name for _,name in names]!=['optionalFeature']:raise RuntimeError('Feature cascade failed')
    if 'optionalFeature' in changes[p][1] or 'Increment' not in changes[p][1] or 'UIKitLabel()' not in changes[p][1]:raise RuntimeError('Incorrect feature edit')
    good=export_bundle(output/'valid.zip',root,changes,PROJECT,SCHEME)
    start=old.index('    private func optionalFeature()');end=end_group(mask(old),old.index('{',start))
    bad_changes={p:(old,old[:start]+old[end:])}
    bad=export_bundle(output/'invalid.zip',root,bad_changes,PROJECT,SCHEME)
    for name in ('valid','invalid'):
        with zipfile.ZipFile(output/(name+'.zip')) as z:
            if z.testzip():raise RuntimeError('Corrupt validation ZIP')
            z.extractall(output/name) # Only archives generated directly above.
    saved=apply(changes)
    if snapshot(root)!={n:(output/'valid'/'proposed'/n).read_bytes() for n in good['after']}:raise RuntimeError('Reviewed and applied bytes differ')
    apply({p:(new,old) for p,(old,new) in changes.items()},exact={p:(after,before) for p,(before,after) in saved.items()})
    if snapshot(root)!=originals or snapshot(BASE/'acceptance')!=originals:raise RuntimeError('Original bytes changed')
    return root,changes,good,bad_changes,bad


def production_steps(template, names, cwd, env, logs):
    import yaml
    data=yaml.safe_load(template)
    steps=[s for j in data['jobs'].values() for s in j['steps'] if s.get('name') in names]
    if [s['name'] for s in steps]!=names:raise RuntimeError('Production workflow steps changed')
    for i,step in enumerate(steps):
        with (logs/f'production-{i}.log').open('w',encoding='utf-8') as f:
            subprocess.run(['bash','-e','-o','pipefail','-c',step['run']],cwd=cwd,env=env,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=1500)


def execute(output, live=False):
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=True)
    report={'mode':'apple-sdk' if live else 'local-preparation','host':platform.platform(),'commit':os.environ.get('GITHUB_SHA',''),'run_id':os.environ.get('GITHUB_RUN_ID',''),'checks':{},'signed_ipa':'not-run','native_windows':'not-run','remote_interactive_simulator':'not-run'}
    try:
        root,changes,good,bad_changes,bad=prepare(output)
        report['checks']['prepare_review_apply_undo']='passed'
        if not live:return report
        if platform.system()!='Darwin' or not shutil.which('xcodebuild'):raise RuntimeError('Live mode requires macOS with Xcode')
        if not report['commit'] or not report['run_id']:raise RuntimeError('Run live acceptance through GitHub Actions for correlated evidence')
        report['xcode']=subprocess.check_output(['xcodebuild','-version'],text=True).strip()
        receipt=run_pair(output/'valid')
        verify_receipt(root,changes,good,receipt)
        report['checks']['paired_apple_validation']='passed'
        receipt=run_pair(output/'invalid')
        negative_log=(output/'invalid'/'proposed.log').read_text(encoding='utf-8',errors='replace') if (output/'invalid'/'proposed.log').exists() else ''
        if receipt['baseline']!='passed' or receipt['proposed']!='failed' or 'optionalFeature' not in negative_log or 'error:' not in negative_log:raise RuntimeError('Negative build did not fail for the expected missing function')
        try:verify_receipt(root,bad_changes,bad,receipt)
        except ValueError:report['checks']['invalid_removal_rejected']='passed'
        else:raise RuntimeError('Failed receipt accepted')
        # Run the exact same shell steps used by Studio's generated unsigned workflow.
        build=output/'unsigned';build.mkdir();env={**os.environ,'RUNNER_TEMP':str(build),'PROJECT_PATH':PROJECT,'SCHEME':SCHEME,'XCODE_VERSION':'default'}
        production_steps(WORKFLOW,['Generate Xcode project (XcodeGen)','Select Xcode and resolve packages','Build unsigned device app','Package unsigned IPA files'],output/'valid'/'proposed',env,build)
        ipas=list((build/'vxs-ipa').glob('*.ipa'))
        if len(ipas)!=1:raise RuntimeError('Expected one unsigned IPA')
        report['ipa']=inspect_ipa(ipas[0],BUNDLE)
        if report['ipa']['signature_files_present'] or report['ipa']['embedded_profile_present']:raise RuntimeError('Unexpected signing markers in unsigned IPA')
        report['checks']['unsigned_device_ipa']='passed'
        return report
    except Exception as e:
        report['error']=str(e);raise
    finally:
        (output/'acceptance-report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);parser.add_argument('--live',action='store_true');args=parser.parse_args()
    print(json.dumps(execute(args.output,args.live),indent=2))
