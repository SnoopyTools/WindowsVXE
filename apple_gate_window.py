"""Manual GitHub handoff: no claim of authenticated remote results."""
import json
import threading, queue
from github_receipt import fetch_receipt
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from apple_gate import export_bundle,verify_receipt

def open_apple_gate(parent,root,changes,on_pass):
    win=tk.Toplevel(parent);win.title('Paired Apple SDK build review');win.geometry('760x560');win.transient(parent);win.grab_set()
    def close():
        win.destroy();parent.grab_set()
    win.protocol('WM_DELETE_WINDOW',close)
    ttk.Label(win,text='Export two isolated snapshots. Run the included workflow in a private GitHub repository.\nDownload its paired-validation artifact. Only import a receipt from your trusted run.',wraplength=710).pack(anchor='w')
    project=tk.StringVar();scheme=tk.StringVar();manifest=None
    for label,var in [('Relative .xcodeproj / .xcworkspace',project),('Shared scheme',scheme)]:
        ttk.Label(win,text=label).pack(anchor='w');ttk.Entry(win,textvariable=var).pack(fill='x')
    status=tk.StringVar(value='No validation bundle exported.');ttk.Label(win,textvariable=status,wraplength=700).pack(fill='x')
    def export():
        nonlocal manifest
        dest=filedialog.asksaveasfilename(parent=win,defaultextension='.zip',filetypes=[('ZIP','*.zip')])
        if not dest:return
        try:manifest=export_bundle(dest,root,changes,project.get(),scheme.get());status.set('Bundle exported. Extract into a separate private validation repository and run the workflow.')
        except Exception as e:messagebox.showerror('Export',str(e),parent=win)
    def accept():
        if manifest is None:return messagebox.showerror('Validation','Export a bundle first.',parent=win)
        path=filedialog.askopenfilename(parent=win,filetypes=[('Receipt JSON','*.json')])
        if not path:return
        try:
            with open(path,encoding='utf-8') as f:receipt=json.load(f)
            verify_receipt(root,changes,manifest,receipt)
        except Exception as e:return messagebox.showerror('Validation rejected',str(e),parent=win)
        if messagebox.askyesno('Confirm trusted receipt','Both builds are reported passed for these exact snapshots. This receipt is not cryptographically authenticated. Did you obtain it from your own trusted GitHub run?',parent=win):close();on_pass(lambda:verify_receipt(root,changes,manifest,receipt))
    repo=tk.StringVar();run_id=tk.StringVar();commit=tk.StringVar()
    for label,var in [('Trusted repository (owner/name)',repo),('Completed GitHub run ID',run_id),('Reviewed snapshot commit SHA (40 hex digits)',commit)]:
        ttk.Label(win,text=label).pack(anchor='w');ttk.Entry(win,textvariable=var).pack(fill='x')
    def remote():
        if manifest is None:return messagebox.showerror('Validation','Export a bundle first.',parent=win)
        if not messagebox.askyesno('Trust workflow','Only use a repository and commit whose workflow and build scripts you trust. Verify the run through GitHub CLI?',parent=win):return
        frozen=manifest;args=(repo.get().strip(),run_id.get().strip(),commit.get().strip(),root,dict(changes),frozen)
        q=queue.Queue();remote_button.configure(state='disabled');status.set('Checking GitHub run and artifact...')
        def worker():
            try:q.put((True,fetch_receipt(*args)))
            except Exception as e:q.put((False,str(e)))
        def poll():
            try:ok,result=q.get_nowait()
            except queue.Empty:win.after(100,poll);return
            remote_button.configure(state='normal')
            if not ok:status.set('GitHub validation rejected.');return messagebox.showerror('Validation rejected',result,parent=win)
            if manifest!=frozen:status.set('Bundle changed; validate again.');return
            status.set('GitHub run and exact snapshots matched.')
            if messagebox.askyesno('Apply reviewed changes','Apply the validated changes now?',parent=win):
                close();on_pass(lambda:verify_receipt(root,changes,frozen,result))
        threading.Thread(target=worker,daemon=True).start();win.after(100,poll)
    remote_button=ttk.Button(win,text='Verify GitHub run and apply',command=remote);remote_button.pack(fill='x')
    ttk.Button(win,text='Export paired validation ZIP',command=export).pack(fill='x')
    ttk.Button(win,text='Import trusted receipt and apply',command=accept).pack(fill='x')
    ttk.Button(win,text='Cancel without applying',command=close).pack(fill='x')
