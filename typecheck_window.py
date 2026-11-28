"""Nonblocking strict compiler check for a reviewed edit."""
import tkinter as tk
from tkinter import ttk, messagebox
import threading, queue
from typecheck_gate import validate

def open_check(parent, root, changes, on_pass):
    win=tk.Toplevel(parent);win.title('Strict Swift module validation');win.geometry('820x480');win.transient(parent);win.grab_set()
    ttk.Label(win,text='Checks baseline and proposed Swift module on temporary copies. No Apple SDK coverage is assumed.').pack(anchor='w')
    status=tk.StringVar(value='Running compiler…');ttk.Label(win,textvariable=status).pack(anchor='w')
    output=tk.Text(win,wrap='word');output.pack(fill='both',expand=True)
    q=queue.Queue()
    def worker():
        try:q.put(validate(root,changes))
        except Exception as e:q.put(e)
    def close():
        win.destroy()
        if parent.winfo_exists():parent.grab_set()
    def apply():
        close();on_pass()
    button=ttk.Button(win,text='Apply compiler-checked edit',command=apply,state='disabled');button.pack(fill='x')
    ttk.Button(win,text='Close without applying',command=close).pack(fill='x');win.protocol('WM_DELETE_WINDOW',close)
    def poll():
        try:r=q.get_nowait()
        except queue.Empty:win.after(100,poll);return
        if isinstance(r,Exception):status.set('Validation unavailable');output.insert('end',str(r));return
        status.set(r.status);output.insert('end',r.diagnostics or 'No compiler diagnostics.')
        if r.status=='passed':button.configure(state='normal')
    threading.Thread(target=worker,daemon=True).start();win.after(100,poll)
