import tkinter as tk
from tkinter import ttk, messagebox
import threading, queue
from compiler_syntax import inspect_source, tree_rows


def open_syntax(studio):
    if not studio.path or studio.path.suffix.lower() != '.swift':
        return messagebox.showinfo('Swift syntax', 'Open a Swift source file first.')
    path, source = studio.path, studio.source()
    win = tk.Toplevel(studio.r); win.title('Compiler syntax • '+path.name); win.geometry('1050x650')
    status = tk.StringVar(value='Parsing a temporary source copy…')
    ttk.Label(win,textvariable=status).pack(fill='x')
    ttk.Label(win,text='Syntax only: no SDK, type checking, build or dependency resolution. Double-click a located node to jump.').pack(anchor='w')
    tabs=ttk.Notebook(win);tabs.pack(fill='both',expand=True)
    frame=ttk.Frame(tabs);tabs.add(frame,text='Syntax tree')
    tree=ttk.Treeview(frame,columns=('detail','line'));tree.heading('#0',text='Syntax node');tree.heading('detail',text='Compiler detail');tree.heading('line',text='Line');tree.column('#0',width=260);tree.column('detail',width=620);tree.column('line',width=60)
    scroll=ttk.Scrollbar(frame,orient='vertical',command=tree.yview);tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');tree.pack(fill='both',expand=True)
    raw=tk.Text(tabs,wrap='none');tabs.add(raw,text='Raw compiler tree')
    diag=tk.Text(tabs,wrap='word');tabs.add(diag,text='Diagnostics')
    locations={}; q=queue.Queue()
    def work():
        try:q.put((inspect_source(source),None))
        except Exception as exc:q.put((None,str(exc)))
    def poll():
        if not win.winfo_exists():return
        try:result,error=q.get_nowait()
        except queue.Empty:win.after(100,poll);return
        if error:status.set(error);diag.insert('1.0',error);tabs.select(diag);return
        raw.insert('1.0',result.tree);diag.insert('1.0',result.diagnostics or 'No compiler diagnostics.');raw.configure(state='disabled');diag.configure(state='disabled')
        stack=[]
        for indent,kind,detail,line in tree_rows(result.tree):
            while stack and stack[-1][0]>=indent:stack.pop()
            item=tree.insert(stack[-1][1] if stack else '', 'end',text=kind,values=(detail,line or ''),open=indent<5)
            stack.append((indent,item));locations[item]=line
        status.set('Syntax parse succeeded' if result.ok else 'Compiler reported errors; inspect Diagnostics')
        if not result.ok:tabs.select(diag)
    def jump(_):
        if not tree.selection():return
        line=locations.get(tree.selection()[0])
        if not line:return
        if studio.path!=path or studio.source()!=source:
            return messagebox.showinfo('Source changed','Reopen syntax inspection for the current source before jumping.',parent=win)
        studio.jump(path,line)
    tree.bind('<Double-1>',jump)
    threading.Thread(target=work,daemon=True).start();win.after(100,poll)
