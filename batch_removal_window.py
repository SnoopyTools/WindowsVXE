"""Explicit feature-wide deletion review with a mandatory paired build gate."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from batch_removal import plan
from feature_discovery import discover
from recursive_discovery import suggest
from apple_gate_window import open_apple_gate
import removal_engine as removal


def open_batch(studio):
    if not studio.root or studio.job: return
    studio.save(); root = studio.root
    index = filedialog.askopenfilename(filetypes=[('Compiler index JSON','*.json')])
    if not index: return
    win = tk.Toplevel(studio.r); win.title('Multi-file feature removal'); win.geometry('1000x720'); win.transient(studio.r); win.grab_set()
    files = sorted(p.relative_to(root).as_posix() for p in root.rglob('*.swift') if p.is_file())
    ttk.Label(win,text='Select explicit inclusive line ranges across Swift files. Review the diff; paired Apple builds are required before applying.').pack(anchor='w')
    bar=ttk.Frame(win); bar.pack(fill='x'); name=tk.StringVar(); first=tk.StringVar(); last=tk.StringVar()
    chooser=ttk.Combobox(bar,textvariable=name,values=files,state='readonly',width=55); chooser.pack(side='left')
    for label,var in [('First line',first),('Last line',last)]:
        ttk.Label(bar,text=label).pack(side='left'); ttk.Entry(bar,textvariable=var,width=7).pack(side='left')
    source=tk.Text(win,height=12,wrap='none');source.pack(fill='both',expand=True)
    def show(*_):
        source.configure(state='normal');source.delete('1.0','end')
        if name.get():
            for i,line in enumerate((root/name.get()).read_text(encoding='utf-8').splitlines(),1):source.insert('end',f'{i:5}  {line}\n')
        source.configure(state='disabled')
    chooser.bind('<<ComboboxSelected>>',show)
    selections=[]; listing=tk.Listbox(win,height=6);listing.pack(fill='x')
    def add():
        try:
            row=(name.get(),int(first.get()),int(last.get()))
            if row[0] not in files or not 1<=row[1]<=row[2]:raise ValueError('Select a file and valid line range')
            selections.append(row);listing.insert('end',f'{row[0]}: {row[1]}–{row[2]}')
        except ValueError as e:messagebox.showerror('Range',str(e),parent=win)
    def drop():
        for i in reversed(listing.curselection()):del selections[i];listing.delete(i)
    ttk.Button(bar,text='Add range',command=add).pack(side='left');ttk.Button(win,text='Remove selected range',command=drop).pack(fill='x')
    def review():
        frozen=tuple(selections)
        try:changes,count=plan(root,frozen,index)
        except Exception as e:return messagebox.showerror('Dependency check',str(e),parent=win)
        d=tk.Toplevel(win);d.title('Review multi-file deletion');d.geometry('1000x650');d.transient(win);d.grab_set()
        ttk.Label(d,text=f'{len(changes)} files; {count} indexed symbols removed. Index coverage is not proof of runtime safety.').pack(anchor='w')
        txt=tk.Text(d,wrap='none');txt.pack(fill='both',expand=True);txt.insert('1.0',removal.diff(changes));txt.configure(state='disabled')
        def close():d.destroy();win.grab_set()
        def commit(validation):
            try:
                if studio.root!=root or (studio.path and studio.source()!=studio.path.read_text(encoding='utf-8')):raise ValueError('Project or editor changed')
                current,_=plan(root,frozen,index)
                if current!=changes:raise ValueError('Reviewed ranges changed')
                validation();recorded=studio.apply_changes(changes)
            except Exception as e:return messagebox.showerror('Apply rejected',str(e),parent=d)
            studio.history.append(recorded)
            if studio.path in changes:
                studio.set_buffer(changes[studio.path][1])
            studio.refresh();d.destroy();win.destroy();studio.status.set('Validated feature removal applied; Undo edit restores all changed files.')
        ttk.Button(d,text='Paired Apple SDK builds then apply',command=lambda:open_apple_gate(d,root,changes,commit)).pack(fill='x')
        ttk.Button(d,text='Cancel',command=close).pack(fill='x');d.protocol('WM_DELETE_WINDOW',close)
    def impact():
        try: rows=discover(root,index,tuple(selections))
        except Exception as e:return messagebox.showerror('Feature discovery',str(e),parent=win)
        d=tk.Toplevel(win);d.title('Indexed feature impact');d.geometry('1050x550');d.transient(win)
        ttk.Label(d,text='Suggestions only: runtime references and unindexed targets may be missing. No code is changed.').pack(anchor='w')
        tree=ttk.Treeview(d,columns=('kind','symbol','file','line','column','usr'),show='headings');tree.pack(fill='both',expand=True)
        for c,w in [('kind',240),('symbol',170),('file',240),('line',55),('column',55),('usr',260)]:
            tree.heading(c,text=c.title());tree.column(c,width=w)
        for row in rows:tree.insert('','end',values=row)
        def locate(_):
            if not tree.selection():return
            vals=tree.item(tree.selection()[0],'values')
            if vals[2] not in files:return
            name.set(vals[2]);first.set(vals[3]);last.set(vals[3]);show();source.see(f'{vals[3]}.0');d.destroy()
        tree.bind('<Double-1>',locate)
        ttk.Label(d,text='Double-click a result to locate its line. Review and choose full ranges yourself.').pack(anchor='w')
    def recursive(include_screens=False):
        try: candidates=suggest(root,index,tuple(selections),include_screens=include_screens)
        except Exception as e:return messagebox.showerror('Recursive discovery',str(e),parent=win)
        if not candidates:return messagebox.showinfo('Recursive discovery','No additional conservative declaration suggestions.',parent=win)
        d=tk.Toplevel(win);d.title('Recursive screen and function suggestions' if include_screens else 'Recursive private-function suggestions');d.geometry('850x420');d.transient(win);d.grab_set()
        ttk.Label(d,text='Review suggested ranges in dependency order. Shared or ambiguous declarations are not suggested.').pack(anchor='w')
        text=tk.Text(d);text.pack(fill='both',expand=True)
        for f,a,b in candidates:
            text.insert('end',f'{f}: {a}–{b}\n'+''.join((root/f).read_text(encoding='utf-8').splitlines(keepends=True)[a-1:b])+'\n')
        text.configure(state='disabled')
        def close():d.destroy();win.grab_set()
        def accept():
            for row in candidates:
                selections.append(row);listing.insert('end',f'{row[0]}: {row[1]}–{row[2]}')
            close()
        ttk.Button(d,text='Add suggested ranges for review',command=accept).pack(fill='x')
        ttk.Button(d,text='Cancel',command=close).pack(fill='x');d.protocol('WM_DELETE_WINDOW',close)
    ttk.Button(win,text='Suggest recursive private-function ranges',command=recursive).pack(fill='x')
    ttk.Button(win,text='Suggest private screens and functions',command=lambda:recursive(True)).pack(fill='x')
    ttk.Button(win,text='Discover indexed feature impact',command=impact).pack(fill='x')
    ttk.Button(win,text='Review selected ranges',command=review).pack(fill='x')
