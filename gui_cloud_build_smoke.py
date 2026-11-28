"""Real Tk widgets; remote commands simulated deliberately."""
import tempfile, tkinter as tk, time
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import patch
from cloud_build_window import open_cloud_build

with tempfile.TemporaryDirectory() as folder:
    project=Path(folder)/'project';project.mkdir();out=Path(folder)/'out';out.mkdir()
    schemes=project/'App.xcodeproj/xcshareddata/xcschemes';schemes.mkdir(parents=True)
    (schemes/'App.xcscheme').write_text('<Scheme><BuildableReference BlueprintName="App"/></Scheme>')
    (project/'App.swift').write_text('original')
    root=tk.Tk();root.withdraw();saved=[];studio=SimpleNamespace(root=project,save=lambda:saved.append(True))
    win=open_cloud_build(root,studio,'example/repo');root.update()
    def walk(widget):
        for child in widget.winfo_children():
            yield child;yield from walk(child)
    def button(widget,name):return next(w for w in walk(widget) if isinstance(w,ttk.Button) and w.cget('text')==name)
    assert any(isinstance(w,ttk.Entry) and w.get()=='App.xcodeproj' for w in walk(win))
    assert any(isinstance(w,ttk.Entry) and w.get()=='App' for w in walk(win))
    seen=[]
    def submit(snapshot,files,repo,project_path,scheme,kind,dest,*args,**kwargs):
        assert Path(snapshot,'App.swift').read_text()=='original';assert repo=='example/repo' and scheme=='App' and project_path=='App.xcodeproj'
        seen.append(files);kwargs['notify']('Synthetic build progress');return ('42',{'conclusion':'success','artifact_verified':False},str(out))
    with patch('cloud_build_window.shutil.which',return_value='/fake/tool'),patch('cloud_build_window.filedialog.askdirectory',return_value=str(out)),patch('cloud_build_window.submit',side_effect=submit):
        button(win,'Review and build').invoke();root.update()
        review=next(w for w in walk(win) if isinstance(w,tk.Toplevel) and w.title()=='Review frozen snapshot')
        (project/'App.swift').write_text('changed after review')
        button(review,'Confirm upload and build').invoke()
        end=time.monotonic()+5
        while time.monotonic()<end:
            root.update();text=next(w for w in walk(win) if isinstance(w,tk.Text)).get('1.0','end')
            if 'Run 42:' in text:break
            time.sleep(.02)
        assert seen and saved and 'Synthetic build progress' in text and 'Artifact checks passed: False' in text,text
        assert (project/'App.swift').read_text()=='changed after review'
    root.destroy()
print('Cloud build GUI smoke passed (mocked GitHub)')
