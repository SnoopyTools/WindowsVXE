"""GitHub Actions controls via locally installed and authenticated gh CLI."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import subprocess, threading, queue, shutil, re, datetime
from publish_engine import inventory, publish, diagnostics
from project_tools import discover, release_args
from build_pipeline import pipeline

def open_panel(root, studio=None):
    win=tk.Toplevel(root);win.title('GitHub Actions');win.geometry('1000x650')
    fields={}
    for name,default in [('Repository (owner/name)',''),('Branch','main'),('Project or workspace path',''),('Shared scheme',''),('Bundle identifier',''),('Run ID','')]:
        row=ttk.Frame(win);row.pack(fill='x');ttk.Label(row,text=name,width=31).pack(side='left');v=tk.StringVar(value=default);fields[name]=v;ttk.Entry(row,textvariable=v).pack(side='left',fill='x',expand=True)
    if studio and studio.root:
        projects,schemes=discover(studio.root)
        if len(projects)==1:fields['Project or workspace path'].set(projects[0])
        if len(schemes)==1:fields['Shared scheme'].set(schemes[0])
    ttk.Label(win,text='Install GitHub CLI (cli.github.com), then run gh auth login in a terminal.\nPublish a reviewed snapshot to a new branch. Workflow must also exist on the default branch.').pack(anchor='w')
    output=tk.Text(win,wrap='word',height=15);output.pack(side='bottom',fill='both',expand=True)
    q=queue.Queue();busy=False
    def launch(args):
        nonlocal busy
        if busy:return
        gh=shutil.which('gh')
        if not gh:messagebox.showerror('GitHub CLI','gh executable not found on PATH.',parent=win);return
        busy=True;output.delete('1.0','end');output.insert('end','Running GitHub CLI...\n')
        def worker():
            try:
                p=subprocess.run([gh]+args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf-8',errors='replace',timeout=1800 if args[:2]==['run','watch'] else 180)
                q.put((p.returncode,p.stdout))
            except Exception as exc:q.put((-1,str(exc)))
        threading.Thread(target=worker,daemon=True).start();win.after(100,poll)
    def poll():
        nonlocal busy
        try:code,txt=q.get_nowait()
        except queue.Empty:win.after(100,poll);return
        if code is None:
            output.insert('end',txt+'\n');output.see('end');win.after(100,poll);return
        busy=False;output.insert('end',txt+'\nExit code: '+str(code))
    def publish_ui():
        nonlocal busy
        if busy:return
        if not studio or not studio.root:return messagebox.showerror('Publish','Import a project first.',parent=win)
        repo=fields['Repository (owner/name)'].get().strip()
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):return messagebox.showerror('Publish','Enter owner/name.',parent=win)
        studio.save(); project=studio.root
        files,blocked=inventory(project)
        if not files:return messagebox.showerror('Publish','No files to publish.',parent=win)
        branch='visual-xcode/'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
        review=tk.Toplevel(win);review.title('Review upload');review.geometry('750x500')
        ttk.Label(review,text=f'Upload {len(files)} files to {repo}, NEW branch {branch}.\nReview files for secrets, licenses and personal data. Filename filtering is not a secret scan.').pack(anchor='w')
        listing=tk.Text(review);listing.pack(fill='both',expand=True);listing.insert('end','FILES TO UPLOAD\n'+'\n'.join(map(str,files))+'\n\nEXCLUDED\n'+'\n'.join(blocked));listing.configure(state='disabled')
        def confirm():
            nonlocal busy
            if busy:return
            if not messagebox.askyesno('Confirm upload','Publish this snapshot to the specified GitHub repository? Repository visibility determines who can see it.',parent=review):return
            # Freeze the reviewed file contents before starting the worker.
            import tempfile
            from pathlib import Path
            snapshot=tempfile.TemporaryDirectory(prefix='vxs-frozen-')
            try:
                for rel in files:
                    dest=Path(snapshot.name)/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(project/rel,dest)
            except Exception as exc:
                snapshot.cleanup();return messagebox.showerror('Snapshot',str(exc),parent=review)
            review.destroy();busy=True;output.delete('1.0','end');output.insert('end','Publishing new branch '+branch+'...\n')
            def worker():
                try:q.put((0,publish(snapshot.name,repo,branch,files)))
                except Exception as exc:q.put((-1,str(exc)))
                finally:snapshot.cleanup()
            fields['Branch'].set(branch);threading.Thread(target=worker,daemon=True).start();win.after(100,poll)
        ttk.Button(review,text='Confirm publish',command=confirm).pack()
    def show_diagnostics():
        rows=diagnostics(output.get('1.0','end'));d=tk.Toplevel(win);d.title('Build diagnostics');d.geometry('1000x400')
        tree=ttk.Treeview(d,columns=('severity','file','line','column','message'),show='headings');tree.pack(fill='both',expand=True)
        for name,w in [('severity',75),('file',270),('line',60),('column',60),('message',450)]:tree.heading(name,text=name);tree.column(name,width=w)
        for i,row in enumerate(rows):tree.insert('','end',iid=str(i),values=row)
        ttk.Label(d,text=f'{len(rows)} recognised diagnostics. Double-click to jump to a uniquely matching local filename.').pack(anchor='w')
        def jump(e):
            if not studio or not studio.root or not tree.selection():return
            row=rows[int(tree.selection()[0])];name=row[1].replace('\\','/').split('/')[-1];matches=list(studio.root.rglob(name))
            if len(matches)==1:studio.jump(matches[0],row[2])
            else:messagebox.showinfo('Source','No unique local source match.',parent=d)
        tree.bind('<Double-1>',jump)
    def invoke(kind):
        repo=fields['Repository (owner/name)'].get().strip();rid=fields['Run ID'].get().strip()
        if kind=='auth':return launch(['auth','status'])
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):return messagebox.showerror('Repository','Enter owner/name.',parent=win)
        base=['--repo',repo]
        if kind in ('dispatch','simulator','signed','index'):
            project=fields['Project or workspace path'].get().strip();scheme=fields['Shared scheme'].get().strip();branch=fields['Branch'].get().strip()
            if not all((project,scheme,branch)):return messagebox.showerror('Build','Enter branch, project path and scheme.',parent=win)
            workflow={'dispatch':'visual-xcode-build.yml','simulator':'visual-xcode-simulator.yml','signed':'visual-xcode-signed.yml','index':'visual-xcode-index.yml'}[kind]
            args=['workflow','run',workflow,*base,'--ref',branch,'-f','project_path='+project,'-f','scheme='+scheme]
            if kind=='signed':
                bundle=fields['Bundle identifier'].get().strip()
                if not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',bundle):return messagebox.showerror('Signing','Enter explicit bundle identifier.',parent=win)
                args+=['-f','bundle_id='+bundle]
            if messagebox.askyesno('Dispatch build',f'Run {workflow} in {repo} on {branch}? GitHub Actions usage may incur charges. Only sign trusted source.',parent=win):launch(args)
        elif kind=='list':launch(['run','list',*base,'--limit','15'])
        else:
            if not rid.isdigit():return messagebox.showerror('Run ID','Enter numeric run ID from List runs.',parent=win)
            if kind=='watch':launch(['run','watch',rid,*base,'--exit-status','--interval','10'])
            elif kind=='status':launch(['run','view',rid,*base,'--json','status,conclusion,url,headSha'])
            elif kind=='log':launch(['run','view',rid,*base,'--log'])
            elif kind=='download':
                d=filedialog.askdirectory(parent=win)
                if d:launch(['run','download',rid,*base,'--dir',d])
    bar=ttk.Frame(win);bar.pack(fill='x')
    for label,kind in [('Check login','auth'),('Start build','dispatch'),('Simulator screenshot','simulator'),('List runs','list'),('Build status','status'),('Watch build','watch'),('View log','log'),('Download artifacts','download')]:ttk.Button(bar,text=label,command=lambda k=kind:invoke(k)).pack(side='left')

    ttk.Button(win,text='Build remote semantic index',command=lambda:invoke('index')).pack(anchor='w')
    ttk.Button(win,text='Start signed IPA build',command=lambda:invoke('signed')).pack(anchor='w')
    ttk.Button(bar,text='Publish snapshot',command=publish_ui).pack(side='left')
    ttk.Button(bar,text='Build diagnostics',command=show_diagnostics).pack(side='left')

    def integrated_build():
        nonlocal busy
        if busy:return
        from tkinter.simpledialog import askstring
        gh=shutil.which('gh')
        if not gh:return messagebox.showerror('Build','Install and authenticate GitHub CLI first.',parent=win)
        kind=askstring('Build and retrieve','Build type: unsigned, signed, simulator or index',initialvalue='unsigned',parent=win)
        if kind not in ('unsigned','signed','simulator','index'):return
        destination=filedialog.askdirectory(parent=win,title='Select build output directory')
        if not destination:return
        repo,branch,project,scheme,bundle=[fields[k].get().strip() for k in ('Repository (owner/name)','Branch','Project or workspace path','Shared scheme','Bundle identifier')]
        if not messagebox.askyesno('Confirm remote build',f'Build {kind} on {repo}, branch {branch}? Requires updated workflows on GitHub. Usage may incur charges. Only sign trusted code.',parent=win):return
        busy=True;output.delete('1.0','end')
        def worker():
            try:
                rid,status,folder=pipeline(repo,branch,project,scheme,kind,destination,bundle,gh=gh,notify=lambda s:q.put((None,s)))
                q.put((0 if status.get('conclusion')=='success' and status.get('artifact_verified') else 1,f"Run {rid}: {status.get('conclusion')}\n{status.get('url','')}\nArtifact structure verified: {status.get('artifact_verified',False)}\nOutput: {folder}"))
            except Exception as exc:q.put((-1,str(exc)))
        threading.Thread(target=worker,daemon=True).start();win.after(100,poll)
    ttk.Button(win,text='Build, monitor and retrieve artifacts',command=integrated_build).pack(anchor='w')
    from cloud_build_window import open_cloud_build
    ttk.Button(win,text='Guided cloud build and IPA export',command=lambda:open_cloud_build(win,studio,fields['Repository (owner/name)'].get())).pack(anchor='w')

    def release_ui():
        if busy:return
        from tkinter.simpledialog import askstring
        repo=fields['Repository (owner/name)'].get().strip()
        tag=askstring('Draft release','Existing Git tag (create it on the intended commit first):',parent=win)
        if not tag:return
        f=filedialog.askopenfilename(parent=win,filetypes=[('IPA','*.ipa')])
        if not f:return
        try:args=release_args(repo,tag,f)
        except Exception as exc:return messagebox.showerror('Release',str(exc),parent=win)
        if messagebox.askyesno('Draft release',f'Upload {f} to a new draft release for existing tag {tag} in {repo}? Signing status is not verified.',parent=win):launch(args)
    ttk.Button(win,text='Create draft GitHub release from IPA',command=release_ui).pack(anchor='w')
