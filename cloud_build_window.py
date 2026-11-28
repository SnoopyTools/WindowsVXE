"""Reviewed, guided cloud build UI. All network work happens in a worker thread."""
import json, queue, re, shutil, subprocess, threading, tkinter as tk
from pathlib import Path
from tkinter import ttk, filedialog, messagebox, simpledialog
from cloud_build import candidates, reviewed_files, freeze, submit, GitHub, RUNNERS, options, check_selection
from publish_engine import diagnostics
from ipa_verify import inspect_ipa
from build_pipeline import retrieve_run


def open_cloud_build(parent, studio, initial_repo=''):
    win=tk.Toplevel(parent);win.title('Cloud build and IPA export');win.geometry('970x700')
    values={}; choices=candidates(studio.root) if studio and studio.root else []
    def field(name,default='',options=None):
        row=ttk.Frame(win);row.pack(fill='x',padx=8,pady=2);ttk.Label(row,text=name,width=28).pack(side='left')
        v=tk.StringVar(value=default);values[name]=v
        widget=ttk.Entry(row,textvariable=v) if options is None else ttk.Combobox(row,textvariable=v,values=options,state='readonly')
        widget.pack(side='left',fill='x',expand=True);return widget
    field('Repository (owner/name)',initial_repo);field('Repository mode','Existing',('Existing','Create private'))
    choice=field('Detected shared schemes','',tuple(f'{p} | {s} | {", ".join(t)}' for p,s,t in choices))
    field('Project/workspace');field('Scheme');field('Build type','unsigned',('unsigned','signed'))
    field('Bundle ID (signed)');field('Runner','macos-latest',RUNNERS);field('Xcode version','default')
    def select(event=None):
        i=choice.current()
        if i>=0:
            p,s,_=choices[i];values['Project/workspace'].set(p);values['Scheme'].set(s)
    choice.bind('<<ComboboxSelected>>',select)
    if len(choices)==1:choice.current(0);select()
    ttk.Label(win,text='Only reviewed working-copy files are uploaded. Existing default-branch workflow files are never overwritten.\nUse a dedicated private repo for trusted projects. Unsigned IPAs are not installable without signing.',wraplength=920).pack(anchor='w',padx=8)
    bar=ttk.Frame(win);bar.pack(fill='x',padx=8,pady=5)
    output=tk.Text(win,wrap='word',height=16);output.pack(fill='both',expand=True,padx=8,pady=5)
    q=queue.Queue();busy=False;latest=None;buttons=[]
    def display(text):output.insert('end',str(text)+'\n');output.see('end')
    def poll():
        nonlocal busy,latest
        try:
            while True:
                kind,data=q.get_nowait()
                if kind=='progress':display(data);continue
                busy=False
                for b in buttons:b.configure(state='normal')
                if kind=='result':
                    rid,status,folder=data;latest=Path(folder);display(f'Run {rid}: {status.get("conclusion")}\nArtifact checks passed: {status.get("artifact_verified",False)}\n{folder}')
                    log=latest/'build.log'
                    if log.exists():display(f'{len(diagnostics(log.read_text(encoding="utf-8",errors="replace")))} recognised compiler diagnostics. Use View diagnostics.')
                else:display(data)
                return
        except queue.Empty:win.after(100,poll)
    def start(task):
        nonlocal busy
        if busy:return
        busy=True
        for b in buttons:b.configure(state='disabled')
        def worker():
            try:
                result=task();q.put(('result' if isinstance(result,tuple) else 'done',result))
            except Exception as exc:q.put(('error',str(exc)))
        threading.Thread(target=worker,daemon=True).start();win.after(100,poll)
    def gh_path():
        p=shutil.which('gh')
        if not p:messagebox.showerror('GitHub CLI','Install GitHub CLI from cli.github.com and restart Studio.',parent=win)
        return p
    def login():
        gh=gh_path()
        if not gh:return
        # gh owns OAuth and credential storage; no token is requested or printed by Studio.
        import os
        if os.name=='nt':
            try:subprocess.Popen([gh,'auth','login','--hostname','github.com','--web','--git-protocol','https','--scopes','workflow'],creationflags=subprocess.CREATE_NEW_CONSOLE)
            except OSError as e:display(str(e))
            else:display('Complete GitHub login in the opened console/browser, then use Check login.')
        else:display('Run gh auth login --hostname github.com --web --git-protocol https --scopes workflow in a terminal, then Check login.')
    def auth():
        gh=gh_path()
        if gh:start(lambda:GitHub(gh).cmd(['auth','status','--hostname','github.com']))
    def upload_secrets():
        gh=gh_path();repo=values['Repository (owner/name)'].get().strip()
        if not gh:return
        cert=filedialog.askopenfilename(parent=win,title='Select certificate',filetypes=[('PKCS12','*.p12 *.pfx')])
        if not cert:return
        profile=filedialog.askopenfilename(parent=win,title='Select provisioning profile',filetypes=[('Provisioning profile','*.mobileprovision')])
        if not profile:return
        extensions=()
        if messagebox.askyesno('App extensions','Does this app include extensions (widget, share, notification, watch app…)?\n\nEach one needs its own ad hoc provisioning profile.',parent=win):
            extensions=filedialog.askopenfilenames(parent=win,title='Select the extension provisioning profiles',filetypes=[('Provisioning profile','*.mobileprovision')])
            if not extensions:return
        password=simpledialog.askstring('Certificate password','Password (not stored by Studio):',show='*',parent=win)
        if password is None:return
        if not messagebox.askyesno('Update secrets',f'Replace the signing secrets in {repo}/ios-signing? Earlier values cannot be recovered. Use a dedicated private repo with a protected environment.',parent=win):return
        def work():GitHub(gh).signing_secrets(repo,cert,profile,password,tuple(extensions));return 'Signing secrets updated'+(f' (with {len(extensions)} extension profile(s))' if extensions else '')+'. Actual certificate/profile validity is checked on macOS.'
        start(work)
    def build():
        gh=gh_path()
        if not gh:return
        if not studio or not studio.root:return messagebox.showerror('Build','Import an iOS project first.',parent=win)
        repo,mode,project,scheme,kind,bundle,runner,xcode=[values[k].get().strip() for k in ('Repository (owner/name)','Repository mode','Project/workspace','Scheme','Build type','Bundle ID (signed)','Runner','Xcode version')]
        try:
            options(runner,xcode);check_selection(studio.root,project,scheme)
            if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',repo):raise ValueError('Enter repository owner/name')
            if kind=='signed' and not re.fullmatch(r'[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+',bundle):raise ValueError('Enter exact bundle identifier')
            if not shutil.which('git'):raise ValueError('Install Git for Windows first')
            studio.save();files,blocked=reviewed_files(studio.root);snapshot,all_files=freeze(studio.root,files,kind)
        except Exception as exc:return messagebox.showerror('Build settings',str(exc),parent=win)
        dest=filedialog.askdirectory(parent=win,title='Export folder for logs and IPA')
        if not dest:snapshot.cleanup();return
        review=tk.Toplevel(win);review.title('Review frozen snapshot');review.geometry('800x550');review.transient(win);review.grab_set()
        ttk.Label(review,text=f'{mode}: {repo}\nRegister generated workflow on default branch; upload a new source branch and dispatch {kind}.\nReview for credentials and licensing. Other imported GitHub workflows are excluded.\nExisting public repositories expose uploaded code. Remote usage may incur charges. Signing executes trusted source with signing credentials.',wraplength=760).pack(anchor='w')
        text=tk.Text(review);text.pack(fill='both',expand=True);text.insert('end','UPLOAD\n'+'\n'.join(map(str,all_files))+'\n\nEXCLUDED\n'+'\n'.join(blocked));text.configure(state='disabled')
        def cancel():snapshot.cleanup();review.destroy()
        def confirm():
            review.destroy();output.delete('1.0','end');display('Submitting reviewed frozen snapshot...')
            def work():
                try:return submit(snapshot.name,all_files,repo,project,scheme,kind,dest,bundle,runner,xcode,mode=='Create private',gh,notify=lambda s:q.put(('progress',s)))
                finally:snapshot.cleanup()
            start(work)
        review.protocol('WM_DELETE_WINDOW',cancel);ttk.Button(review,text='Cancel',command=cancel).pack(side='right');ttk.Button(review,text='Confirm upload and build',command=confirm).pack(side='right')
    def view_diagnostics():
        if not latest:return messagebox.showinfo('Diagnostics','No downloaded run yet.',parent=win)
        logs=[latest/'build.log',*latest.glob('artifacts/**/*.log')];rows=[]
        for log in logs:
            if log.is_file():
                for row in diagnostics(log.read_text(encoding='utf-8',errors='replace')):
                    if row not in rows:rows.append(row)
        d=tk.Toplevel(win);d.title('Downloaded compiler diagnostics');d.geometry('950x400');tree=ttk.Treeview(d,columns=('severity','file','line','column','message'),show='headings');tree.pack(fill='both',expand=True)
        for key,width in zip(('severity','file','line','column','message'),(70,250,55,55,450)):tree.heading(key,text=key);tree.column(key,width=width)
        for i,r in enumerate(rows):tree.insert('','end',iid=str(i),values=r)
        def jump(event):
            if not tree.selection() or not studio or not studio.root:return
            r=rows[int(tree.selection()[0])];remote=r[1].replace('\\','/');matches=[p for p in studio.root.rglob(remote.split('/')[-1]) if p.is_file()]
            exact=[p for p in matches if remote.endswith('/'+p.relative_to(studio.root).as_posix())]
            if len(exact)==1:studio.jump(exact[0],r[2])
            elif len(matches)==1:studio.jump(matches[0],r[2])
            else:messagebox.showinfo('Source','No unique source match in current working copy.',parent=d)
        tree.bind('<Double-1>',jump)
    def resume():
        gh=gh_path()
        if not gh:return
        repo=values['Repository (owner/name)'].get().strip();kind=values['Build type'].get();bundle=values['Bundle ID (signed)'].get().strip()
        rid=simpledialog.askstring('Retrieve previous run','Run ID from previous output:',parent=win)
        if not rid:return
        branch=simpledialog.askstring('Retrieve previous run','Snapshot branch from previous output:',parent=win)
        if not branch:return
        sha=simpledialog.askstring('Retrieve previous run','Snapshot commit (40 character SHA) from previous output:',parent=win)
        if not sha:return
        dest=filedialog.askdirectory(parent=win,title='Select export directory')
        if dest:start(lambda:retrieve_run(repo,branch,rid,kind,dest,bundle,gh=gh,expected_sha=sha,notify=lambda s:q.put(('progress',s))))
    def inspect():
        path=filedialog.askopenfilename(parent=win,filetypes=[('IPA','*.ipa')]);
        if not path:return
        def work():return json.dumps(inspect_ipa(path),indent=2)
        start(work)
    for label,cmd in [('GitHub login',login),('Check login',auth),('Upload signing secrets',upload_secrets),('Review and build',build),('View diagnostics',view_diagnostics),('Retrieve previous run',resume),('Inspect IPA',inspect)]:
        b=ttk.Button(bar,text=label,command=cmd);b.pack(side='left');buttons.append(b)
    def close():
        if busy:messagebox.showinfo('Build','A local task is running. Closing Studio will not cancel a submitted remote build.',parent=win);return
        win.destroy()
    win.protocol('WM_DELETE_WINDOW',close)
    return win
