"""Real desktop startup, dependency window, persistent import and reopen."""
import tempfile
from pathlib import Path
import tkinter as tk
from studio import Studio
from workspace_store import WorkspaceStore
from environment_check import show_tools


def main():
    with tempfile.TemporaryDirectory() as d:
        store=WorkspaceStore(Path(d)/'data');store.acquire();r=tk.Tk()
        try:
            s=Studio(r,store);s.ios_enabled.set(False);s.open_demo();r.update();root=s.root;p=s.path;old=p.read_bytes()
            s.editor.insert('end','\n// persistent smoke');s.save();assert p.read_bytes()!=old
            assert (Path(__file__).parent/'Demo'/p.name).read_bytes()==old
            w=show_tools(r);r.update();assert w.winfo_exists();w.destroy()
            s.open_demo();assert s.root!=root
            s.open_saved();r.update()
            w=next(c for c in r.winfo_children() if isinstance(c,tk.Toplevel) and c.title()=='Saved working copies')
            tree=next(c for c in w.winfo_children() if c.winfo_class()=='Treeview')
            i=next(i for i,row in enumerate(store.list_projects()) if row[1]==root)
            tree.selection_set(str(i));next(c for c in w.winfo_children() if c.winfo_class()=='TButton').invoke();r.update()
            assert s.root==root and '// persistent smoke' in s.source()
            s.syntax_guard.set(True);s.close();assert store.settings()['validate']
            print('Workspace GUI smoke passed')
        finally:
            try:r.destroy()
            except tk.TclError:pass
            store.close()

if __name__=='__main__':main()
