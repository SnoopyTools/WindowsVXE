"""Inspect downloaded compiler index JSON, with stale-source protection."""
import json, hashlib
from pathlib import Path, PurePosixPath
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

def load_index(path, root):
    path=Path(path); root=Path(root).resolve()
    if path.stat().st_size>100*1024*1024:raise ValueError('Index exceeds 100 MB.')
    data=json.loads(path.read_text(encoding='utf-8'))
    if data.get('version')!=1 or not isinstance(data.get('files'),dict) or not isinstance(data.get('occurrences'),list):raise ValueError('Unsupported index format.')
    valid={}
    for name,digest in data['files'].items():
        p=PurePosixPath(name)
        if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:raise ValueError('Invalid relative index path.')
        dest=(root/name).resolve()
        if not dest.is_relative_to(root):raise ValueError('Index path outside project.')
        valid[name]=dest.is_file() and hashlib.sha256(dest.read_bytes()).hexdigest()==digest
    rows=[]
    for r in data['occurrences']:
        if not isinstance(r,dict) or not r.get('usr') or not r.get('name') or r.get('file') not in valid or not all(isinstance(r.get(k),str) for k in ('usr','name')) or not all(type(r.get(k)) is int and r[k]>0 for k in ('line','column','roles')):raise ValueError('Invalid occurrence.')
        rows.append(r)
    return data['files'],valid,rows

def open_remote_index(studio):
    if not studio.root:return messagebox.showinfo('Remote index','Import a project first.')
    studio.save();root=studio.root
    file=filedialog.askopenfilename(filetypes=[('Compiler index JSON','*.json')]);
    if not file:return
    try:hashes,valid,rows=load_index(file,root)
    except Exception as e:return messagebox.showerror('Remote index',str(e))
    win=tk.Toplevel(studio.r);win.title('Remote Apple SDK semantic index');win.geometry('1150x700')
    ttk.Label(win,text=f'{len(rows)} indexed occurrences; {sum(valid.values())}/{len(valid)} indexed files match. Read-only; absence of a reference does not prove unused code.').pack(anchor='w')
    q=tk.StringVar();ttk.Entry(win,textvariable=q).pack(fill='x')
    tree=ttk.Treeview(win,columns=('name','kind','location','usr'),show='headings');tree.pack(fill='both',expand=True)
    for col,w in [('name',220),('kind',100),('location',330),('usr',450)]:tree.heading(col,text=col.title());tree.column(col,width=w)
    selected_usr=None
    def fill(*_):
        tree.delete(*tree.get_children());needle=q.get().casefold();count=0
        for i,r in enumerate(rows):
            if selected_usr is not None and r['usr']!=selected_usr:continue
            kind='Definition' if r['roles']&2 else 'Declaration' if r['roles']&1 else 'Reference'
            loc=f"{r['file']}:{r['line']}:{r['column']}"+(' [stale]' if not valid[r['file']] else '')
            vals=(r['name'],kind,loc,r['usr'])
            if needle in ' '.join(vals).casefold():
                tree.insert('','end',iid=str(i),values=vals);count+=1
                if count>=5000:break
        status.set(f'{count} visible occurrences (maximum 5000; filter for more).')
    def group():
        nonlocal selected_usr
        if tree.selection():selected_usr=rows[int(tree.selection()[0])]['usr'];q.set('');fill()
    def reset():
        nonlocal selected_usr
        selected_usr=None;q.set('');fill()
    def jump(_):
        if not tree.selection():return
        r=rows[int(tree.selection()[0])];p=root/r['file']
        try:
            studio.save()
            if studio.root!=root or not p.resolve().is_relative_to(root.resolve()) or hashlib.sha256(p.read_bytes()).hexdigest()!=hashes[r['file']]:raise ValueError('Source does not match the compiled snapshot. Rebuild the index.')
            studio.jump(p,r['line'])
        except Exception as e:messagebox.showerror('Remote index',str(e),parent=win)
    bar=ttk.Frame(win);bar.pack(fill='x');ttk.Button(bar,text='Show same symbol (USR)',command=group).pack(side='left');ttk.Button(bar,text='Show all',command=reset).pack(side='left');status=tk.StringVar();ttk.Label(bar,textvariable=status).pack(side='left');tree.bind('<Double-1>',jump);q.trace_add('write',fill);fill()
