import tkinter as tk
from tkinter import ttk,messagebox
import threading,queue
from semantic_engine import inspect_module

def open_semantic(studio):
    if not studio.root:return messagebox.showinfo('Resolved references','Import a project first.')
    studio.save();root=studio.root
    files=sorted(root.rglob('*.swift'))
    win=tk.Toplevel(studio.r);win.title('Compiler-resolved references');win.geometry('1150x730')
    ttk.Label(win,text='Select files in one Swift module. Local type checking requires all imported modules; SwiftUI/UIKit require an Apple SDK.').pack(anchor='w')
    listing=tk.Listbox(win,selectmode='extended',height=7,exportselection=False);listing.pack(fill='x')
    for p in files:listing.insert('end',str(p.relative_to(root)))
    if studio.path in files:listing.selection_set(files.index(studio.path))
    status=tk.StringVar(value='Select files, then Analyse. Read-only; never removes code.')
    bar=ttk.Frame(win);bar.pack(fill='x');ttk.Button(bar,text='Select all',command=lambda:listing.selection_set(0,'end')).pack(side='left')
    ttk.Label(win,textvariable=status).pack(anchor='w')
    tabs=ttk.Notebook(win);tabs.pack(fill='both',expand=True)
    frame=ttk.Frame(tabs);tabs.add(frame,text='Resolved references')
    query=tk.StringVar();ttk.Entry(frame,textvariable=query).pack(fill='x')
    tree=ttk.Treeview(frame,columns=('symbol','source','target'),show='headings');tree.pack(fill='both',expand=True)
    for col,w in [('symbol',420),('source',330),('target',330)]:tree.heading(col,text=col.title());tree.column(col,width=w)
    diag=tk.Text(tabs,wrap='word');tabs.add(diag,text='Compiler output')
    results=[];snapshot={};q=queue.Queue();busy=False
    def fill(*_):
        tree.delete(*tree.get_children());needle=query.get().casefold()
        for i,r in enumerate(results):
            vals=(r.symbol,f'{r.source}:{r.line}:{r.column}',f'{r.target}:{r.target_line}:{r.target_column}')
            if needle in ' '.join(vals).casefold():tree.insert('','end',iid=str(i),values=vals)
    def jump(target=False):
        if not tree.selection():return
        r=results[int(tree.selection()[0])];name,line=(r.target,r.target_line) if target else (r.source,r.line)
        p=root/name
        try:
            if studio.root!=root or p.read_text(encoding='utf-8')!=snapshot[name] or (studio.path==p and studio.source()!=snapshot[name]):raise ValueError('Source has changed; analyse again.')
        except Exception as e:return messagebox.showinfo('Source changed',str(e),parent=win)
        studio.jump(p,line)
    ttk.Button(bar,text='Go to declaration',command=lambda:jump(True)).pack(side='left');tree.bind('<Double-1>',lambda _:jump())
    def poll():
        nonlocal busy
        if not win.winfo_exists():return
        try:ok,rows,output=q.get_nowait()
        except queue.Empty:win.after(100,poll);return
        busy=False;results[:]=rows;fill();diag.delete('1.0','end');diag.insert('1.0',output or 'No diagnostics.')
        status.set(f'{len(rows)} compiler-resolved local references. Missing references do not prove code is unused.' if ok else 'Type checking failed; no results published. See Compiler output.')
        if not ok:tabs.select(diag)
    def start():
        nonlocal busy
        if busy:return
        if studio.root!=root:return messagebox.showinfo('Project changed','Reopen this inspector.',parent=win)
        studio.save()
        try:src={str(files[i].relative_to(root)):files[i].read_text(encoding='utf-8') for i in listing.curselection()}
        except Exception as e:return messagebox.showerror('Source',str(e),parent=win)
        if not src:return messagebox.showinfo('Select files','Choose at least one source file.',parent=win)
        snapshot.clear();snapshot.update(src);results.clear();fill();busy=True;status.set('Type checking temporary copies…')
        def worker():
            try:q.put(inspect_module(src))
            except Exception as e:q.put((False,[],str(e)))
        threading.Thread(target=worker,daemon=True).start();win.after(100,poll)
    ttk.Button(bar,text='Analyse selected files',command=start).pack(side='left');query.trace_add('write',fill)
