"""Actual Tk editor: import, file switch, source conflict, edit and export."""
import tempfile, tkinter as tk, zipfile
from pathlib import Path
from unittest.mock import patch
from studio import Studio
from workspace_store import WorkspaceStore


def main():
    with tempfile.TemporaryDirectory() as tmp:
        base=Path(tmp);original=base/'original';original.mkdir()
        a=b'import SwiftUI\r\nstruct A: View { var body: some View { Text("Alpha") } }\r\n'
        b=b'import SwiftUI\nstruct B: View { var body: some View { Text("Beta") } }\n'
        (original/'A.swift').write_bytes(a);(original/'B.swift').write_bytes(b)
        store=WorkspaceStore(base/'data');store.acquire();r=tk.Tk()
        try:
            s=Studio(r,store);s.ios_enabled.set(False);s.import_project(original);r.update();assert s.path.name=='A.swift'
            s.editor.insert('end','// draft\n');s.save();assert b'\r\n// draft\r\n' in s.path.read_bytes()
            p=s.path;s.jump(s.root/'B.swift',1);r.update();assert s.path.name=='B.swift'
            try:s.editor.edit_undo()
            except tk.TclError:pass
            else:raise AssertionError('Undo history leaked from A.swift into B.swift')
            assert s.source()==b.decode()
            # The visual edit and undo now use the same reviewed transaction path.
            assert s.change(s.source().replace('Beta','New'));assert b'New' in s.path.read_bytes();s.undo();assert s.path.read_bytes()==b
            assert s.change(s.source().replace('Beta','New'))
            s.editor.insert('end','// unsaved');s.path.write_bytes(b'// external\n')
            with patch('studio.messagebox.showerror') as error:s.save_dialog();assert error.called
            assert s.path.read_bytes()==b'// external\n'
            with patch('studio.messagebox.askyesno',return_value=True):s.reload_source()
            assert s.source()=='// external\n'
            s.jump(p,1);r.update();assert s.path==p and '// draft' in s.source()
            out=base/'result.zip'
            with patch('studio.filedialog.asksaveasfilename',return_value=str(out)):s.export()
            with zipfile.ZipFile(out) as z:
                assert z.testzip() is None and z.read('B.swift')==b'// external\n' and z.read('A.swift')==p.read_bytes()
            outside=base/'private';outside.mkdir();(outside/'secret.txt').write_text('not part of project')
            try:(s.root/'link').symlink_to(outside,target_is_directory=True)
            except OSError:pass
            else:
                blocked=base/'blocked.zip'
                with patch('studio.filedialog.asksaveasfilename',return_value=str(blocked)),patch('studio.messagebox.showerror') as error:s.export();assert error.called
                assert not blocked.exists();(s.root/'link').unlink()
                (s.root/'.github').symlink_to(outside,target_is_directory=True)
                with patch('studio.messagebox.showerror') as error:s.build_setup();assert error.called
                assert not (outside/'workflows').exists();(s.root/'.github').unlink()
            assert (original/'A.swift').read_bytes()==a and (original/'B.swift').read_bytes()==b
            print('Compatibility GUI smoke passed')
        finally:r.destroy();store.close()

if __name__=='__main__':main()
