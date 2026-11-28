"""Correlated GitHub workflow dispatch, monitoring and artifact retrieval."""
import json, re, subprocess, time, uuid, hashlib, zipfile
from pathlib import Path
from ipa_verify import inspect_ipa

WORKFLOWS={'unsigned':'visual-xcode-build.yml','signed':'visual-xcode-signed.yml','simulator':'visual-xcode-simulator.yml','index':'visual-xcode-index.yml'}

def correlate_template(text):
    return text.replace('\non:\n', '\nrun-name: Visual Xcode Studio ${{ inputs.request_id }}\non:\n',1).replace('    inputs:\n','    inputs:\n      request_id:\n        description: Optional Visual Xcode Studio build correlation ID\n        required: false\n        type: string\n',1)

def pipeline(repo, branch, project, scheme, kind, destination, bundle='', gh='gh', run=subprocess.run, sleep=time.sleep, notify=lambda _:None, timeout=3600, workflow_override=None, runner=None, xcode=None, expected_sha=None):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo): raise ValueError('Invalid repository')
    if kind not in WORKFLOWS or not branch or not scheme or not project.endswith(('.xcodeproj','.xcworkspace','project.yml','project.yaml')): raise ValueError('Invalid build settings')
    if kind=='signed' and not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',bundle): raise ValueError('Invalid bundle identifier')
    token=uuid.uuid4().hex; title='Visual Xcode Studio '+token; workflow=workflow_override or WORKFLOWS[kind]; base=['--repo',repo]
    def cmd(args, limit=120):
        p=run([gh,*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=limit)
        if p.returncode: raise RuntimeError(p.stderr or p.stdout or 'GitHub CLI failed')
        return p.stdout
    args=['workflow','run',workflow,*base,'--ref',branch,'-f','project_path='+project,'-f','scheme='+scheme,'-f','request_id='+token]
    if runner is not None:args+=['-f','runner='+runner,'-f','xcode='+xcode]
    if kind=='signed':args+=['-f','bundle_id='+bundle]
    notify('Dispatching '+workflow+' on '+branch);cmd(args)
    rid=None
    for _ in range(60):
        rows=json.loads(cmd(['run','list',*base,'--workflow',workflow,'--branch',branch,'--event','workflow_dispatch','--limit','100','--json','databaseId,displayTitle,headBranch']))
        matches=[r for r in rows if r.get('displayTitle')==title and r.get('headBranch')==branch]
        if len(matches)>1:raise RuntimeError('Ambiguous build correlation; no artifacts downloaded')
        if matches:rid=str(matches[0]['databaseId']);break
        sleep(5)
    if not rid:raise RuntimeError('Could not identify dispatched run. Check Actions manually; request ID '+token)
    return retrieve_run(repo,branch,rid,kind,destination,bundle,gh=gh,run=run,sleep=sleep,notify=notify,timeout=timeout,expected_sha=expected_sha,token=token)


def retrieve_run(repo,branch,rid,kind,destination,bundle='',gh='gh',run=subprocess.run,sleep=time.sleep,notify=lambda _:None,timeout=3600,expected_sha=None,token=None):
    """Resume monitoring and download a known run without dispatching another build."""
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo) or not re.fullmatch(r'[0-9]+',str(rid)) or kind not in WORKFLOWS:raise ValueError('Invalid recovery settings')
    rid=str(rid);base=['--repo',repo]
    if expected_sha and not re.fullmatch(r'[0-9a-f]{40}',expected_sha):raise ValueError('Invalid expected commit SHA')
    if kind=='signed' and not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',bundle):raise ValueError('Explicit bundle identifier required')
    def cmd(args,limit=120):
        p=run([gh,*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=limit)
        if p.returncode:raise RuntimeError(p.stderr or p.stdout or 'GitHub CLI failed')
        return p.stdout
    notify('Identified run '+rid);deadline=time.monotonic()+timeout
    while True:
        status=json.loads(cmd(['run','view',rid,*base,'--json','status,conclusion,url,headSha,headBranch,jobs']))
        if expected_sha and status.get('headSha')!=expected_sha:raise RuntimeError('Remote run commit differs from reviewed snapshot; refusing artifacts')
        if status.get('headBranch') and status['headBranch']!=branch:raise RuntimeError('Remote run branch differs from selected snapshot')
        notify('Run '+rid+': '+status['status'])
        for job in status.get('jobs') or []:
            active=[step.get('name','') for step in (job.get('steps') or []) if step.get('status')=='in_progress']
            notify('  '+job.get('name','Job')+': '+job.get('status','unknown')+(' — '+', '.join(active) if active else ''))
        if status['status']=='completed':break
        if time.monotonic()>=deadline:raise RuntimeError('Monitoring timed out; remote run '+rid+' may still be running')
        sleep(10)
    dest=Path(destination)/('run-'+rid)
    if dest.exists():dest=Path(destination)/('run-'+rid+'-retry-'+uuid.uuid4().hex[:8])
    dest.mkdir(parents=True,exist_ok=False)
    try:(dest/'build.log').write_text(cmd(['run','view',rid,*base,'--log'],180),encoding='utf-8')
    except Exception as exc:notify('Log retrieval failed: '+str(exc))
    artifacts=dest/'artifacts'
    retrieval_error=None
    try:cmd(['run','download',rid,*base,'--dir',str(artifacts)],300)
    except Exception as exc:
        retrieval_error=str(exc);notify('Artifact retrieval failed: '+retrieval_error)
    files=[]
    for p in sorted(artifacts.rglob('*')):
        if not p.is_file() or p.is_symlink():continue
        digest=hashlib.sha256()
        with p.open('rb') as stream:
            for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
        files.append({'path':p.relative_to(artifacts).as_posix(),'size':p.stat().st_size,'sha256':digest.hexdigest()})
    products=[]
    if kind in ('signed','unsigned'):
        for f in files:
            path=artifacts/f['path']
            if path.suffix.lower()!='.ipa':continue
            try:
                info=inspect_ipa(path,bundle if kind=='signed' else '')
                info['path']=f['path'];info['remote_codesign_report_matched']=False
                if kind=='signed':
                    for row in files:
                        if Path(row['path']).name!='signature-verification.json':continue
                        try:
                            receipt=json.loads((artifacts/row['path']).read_text(encoding='utf-8'))
                            if receipt.get('sha256')==info['sha256'] and receipt.get('commit')==status.get('headSha') and receipt.get('run_id')==rid and receipt.get('codesign_verified') is True and receipt.get('bundle_id')==info['bundle_id']:
                                info['remote_codesign_report_matched']=True
                        except (OSError,ValueError,AttributeError):pass
                info['accepted']=kind=='unsigned' or (info['signature_files_present'] and info['embedded_profile_present'] and info['remote_codesign_report_matched'])
                products.append(info)
            except Exception as exc:products.append({'path':f['path'],'accepted':False,'error':str(exc)})
        valid=any(p['accepted'] for p in products)
    else:valid=any(valid_product(artifacts/f['path'],kind) for f in files)
    report={'run_id':rid,'repository':repo,'branch':branch,'kind':kind,'request_id':token,'expected_commit':expected_sha,'remote_status':status.copy(),'retrieval_error':retrieval_error,'expected_product_found':valid,'files':files,'products':products}
    (dest/'build-result.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    status['artifact_verified']=valid and retrieval_error is None and status.get('conclusion')=='success'
    if status.get('conclusion')=='success' and not status['artifact_verified']:
        notify('Remote build succeeded but expected output could not be verified. See '+str(dest/'build-result.json'))
    return rid,status,str(dest)


def valid_product(path,kind):
    try:
        if kind in ('signed','unsigned') and path.suffix.lower()=='.ipa':
            info=inspect_ipa(path)
            return kind=='unsigned' or (info['signature_files_present'] and info['embedded_profile_present'])
        if kind=='simulator' and path.name=='app-screenshot.png':
            with path.open('rb') as f:return f.read(8)==b'\x89PNG\r\n\x1a\n' and path.stat().st_size>8
        if kind=='index' and path.name=='semantic-index.json':
            data=json.loads(path.read_text(encoding='utf-8'));return data.get('version')==1 and isinstance(data.get('files'),dict) and isinstance(data.get('occurrences'),list)
    except Exception:pass
    return False
