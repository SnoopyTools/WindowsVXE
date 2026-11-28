"""Run the actual packaged Tk app and verify bundled resources without credentials."""
import json
import sys
import tempfile
from pathlib import Path
import tkinter as tk


def run_selftest(report):
    from studio import Studio
    from workspace_store import WorkspaceStore
    from environment_check import inspect_tools
    result={'ok':False,'frozen':bool(getattr(sys,'frozen',False))}
    r=None
    try:
        base=Path(__file__).resolve().parent
        required=['source_buffer.py','apple_gate.py','apple_validation.yml','simulator_workflow.yml','remote_index_workflow.yml','signed_workflow.yml','remote_index.py','Demo/ContentView.swift','app.ico']
        for name in required:
            if not (base/name).is_file():raise RuntimeError('Missing bundled resource '+name)
        with tempfile.TemporaryDirectory(prefix='vxs-selftest-') as d:
            store=WorkspaceStore(d);store.acquire()
            try:
                r=tk.Tk();s=Studio(r,store);s.open_demo();r.update()
                if not s.root or not s.nodes:raise RuntimeError('Demo failed to load')
                s.draw();r.update()
                if not getattr(s,'ios_active',False) or s.ios.frame is None or not s.ios.frame.items:
                    raise RuntimeError('iOS preview engine failed: '+s.status.get())
                result['ios_preview_items']=len(s.ios.frame.items)
                if not store.list_projects():raise RuntimeError('Workspace not registered')
                p=s.path;old=p.read_bytes();s.editor.insert('end','\n// packaging smoke');s.save()
                if p.read_bytes()==old or (base/'Demo'/p.name).read_bytes()!=old:raise RuntimeError('Working-copy isolation failed')
                r.destroy();r=None
            finally:
                if r:r.destroy();r=None
                store.close()
        result.update(ok=True,resources=len(required),tools=[name for name,_,path,_ in inspect_tools() if path])
    except Exception as exc:result['error']=str(exc)
    report.write_text(json.dumps(result,indent=2),encoding='utf-8')
    return 0 if result['ok'] else 1
