"""Local dependency discovery. Never reads credentials or invokes authentication."""
import shutil
import sys
import tkinter as tk

TOOLS = [('git', 'Git project publication', 'https://git-scm.com/download/win'),
         ('gh', 'GitHub build and authentication', 'https://cli.github.com/'),
         ('ssh', 'Remote simulator', 'https://learn.microsoft.com/windows-server/administration/openssh/openssh_install_firstuse'),
         ('scp', 'Remote project transfer', 'https://learn.microsoft.com/windows-server/administration/openssh/openssh_install_firstuse'),
         ('swiftc', 'Optional local Swift syntax/typechecking', 'https://www.swift.org/install/windows/')]


def inspect_tools():
    return [(name, purpose, shutil.which(name), url) for name, purpose, url in TOOLS]


def show_tools(parent):
    from tkinter import ttk
    import webbrowser
    w = tk.Toplevel(parent); w.title('Environment and dependencies'); w.geometry('850x350')
    ttk.Label(w, text='Editor runtime: '+('bundled' if getattr(sys, 'frozen', False) else 'Python '+sys.version.split()[0])).pack(anchor='w', padx=8, pady=8)
    body = ttk.Frame(w); body.pack(fill='both', expand=True, padx=8)
    def refresh():
        for child in body.winfo_children(): child.destroy()
        for name, purpose, path, url in inspect_tools():
            row = ttk.Frame(body); row.pack(fill='x', pady=4)
            ttk.Label(row, text=f'{name}: {"found" if path else "not found"} — {purpose}').pack(side='left')
            ttk.Button(row, text='Install instructions', command=lambda u=url:webbrowser.open(u)).pack(side='right')
        ttk.Label(body, text='Restart Studio after changing Windows PATH. Xcode is required on a Mac for Apple SDK builds.').pack(anchor='w', pady=8)
    ttk.Button(w, text='Refresh', command=refresh).pack(anchor='e', padx=8, pady=5); refresh()
    return w
