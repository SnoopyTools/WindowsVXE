"""Fetch paired validation evidence using authenticated GitHub CLI.
Trust requires a reviewed workflow and a trusted private repository.
"""
import json, re, subprocess, tempfile
from pathlib import Path
from apple_gate import verify_receipt


def fetch_receipt(repo, run_id, commit, root, changes, manifest, run=subprocess.run):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Invalid repository')
    if not re.fullmatch(r'[0-9]+', run_id) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Expected numeric run ID and full commit SHA')
    def gh(*args):
        result=run(['gh', *args], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
        if result.returncode:
            raise RuntimeError(result.stderr or 'GitHub CLI failed')
        return result.stdout
    def check_run():
        data=json.loads(gh('api', f'repos/{repo}/actions/runs/{run_id}'))
        if (str(data.get('id')) != run_id or data.get('head_sha') != commit
            or data.get('status') != 'completed' or data.get('conclusion') != 'success'
            or data.get('event') != 'workflow_dispatch'
            or data.get('path') != '.github/workflows/validation.yml'
            or data.get('head_repository', {}).get('full_name','').lower() != repo.lower()):
            raise ValueError('Run identity, workflow, commit or successful completion could not be verified')
        return data.get('run_attempt')
    attempt=check_run()
    if not isinstance(attempt,int) or attempt < 1:
        raise ValueError('Missing run attempt')
    with tempfile.TemporaryDirectory(prefix='vxs-receipt-') as tmp:
        gh('run','download',run_id,'--repo',repo,'--name','paired-validation','--dir',tmp)
        path=Path(tmp)/'validation-receipt.json'
        if not path.is_file() or path.stat().st_size > 16*1024*1024:
            raise ValueError('Missing or oversized receipt')
        receipt=json.loads(path.read_text(encoding='utf-8'))
    if check_run()!=attempt or str(receipt.get('run_id'))!=run_id or receipt.get('commit')!=commit or str(receipt.get('run_attempt'))!=str(attempt):
        raise ValueError('Receipt run, commit or attempt mismatch')
    verify_receipt(root,changes,manifest,receipt)
    return receipt
