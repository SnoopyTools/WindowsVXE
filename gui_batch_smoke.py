import tkinter as tk
import json
from apple_gate import prepare
from tkinter import ttk
from unittest.mock import patch
from studio import Studio
from batch_removal_window import open_batch
from test_semantic_protection import fixture
from tempfile import TemporaryDirectory
from pathlib import Path

def main():
    r=tk.Tk()
    try:
        s=Studio(r);s.ios_enabled.set(False);s.open_demo();r.update()
        with TemporaryDirectory() as tmp:
            root=Path(tmp);idx=fixture(root,{'A.swift':'func feature() { helper() }\nprivate func helper() {}\n','B.swift':'feature()\nScreen()\nprivate struct Screen: View {}\n'},[('a','feature()','A.swift',1,6,2),('a','feature()','B.swift',1,1,4),('h','helper()','A.swift',1,18,4),('h','helper()','A.swift',2,14,2),('s','Screen','B.swift',2,1,4),('s','Screen','B.swift',3,16,2)])
            s.root=root;s.path=None
            project=root/'App.xcodeproj';project.mkdir();(project/'project.pbxproj').write_text('fixture')
            with patch('batch_removal_window.filedialog.askopenfilename',return_value=str(idx)):
                open_batch(s)
            r.update();win=next(w for w in r.winfo_children() if isinstance(w,tk.Toplevel) and w.title()=='Multi-file feature removal')
            bar=next(w for w in win.winfo_children() if isinstance(w,ttk.Frame));combo=next(w for w in bar.winfo_children() if isinstance(w,ttk.Combobox)); entries=[w for w in bar.winfo_children() if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox)];add=next(w for w in bar.winfo_children() if isinstance(w,ttk.Button))
            for name in ('A.swift','B.swift'):
                combo.set(name);combo.event_generate('<<ComboboxSelected>>');r.update()
                for e in entries:e.delete(0,'end');e.insert(0,'1')
                if name=='B.swift':entries[1].delete(0,'end');entries[1].insert(0,'2')
                add.invoke()
            next(w for w in win.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Discover indexed feature impact').invoke();r.update()
            impact=next(w for w in win.winfo_children() if isinstance(w,tk.Toplevel) and w.title()=='Indexed feature impact')
            tree=next(w for w in impact.winfo_children() if isinstance(w,ttk.Treeview));assert tree.get_children()
            assert any(tree.item(i,'values')[0]=='Selected symbol' for i in tree.get_children())
            impact.destroy()
            next(w for w in win.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Suggest recursive private-function ranges').invoke();r.update()
            suggestion=next(w for w in win.winfo_children() if isinstance(w,tk.Toplevel) and w.title()=='Recursive private-function suggestions')
            assert 'private func helper()' in next(w for w in suggestion.winfo_children() if isinstance(w,tk.Text)).get('1.0','end')
            next(w for w in suggestion.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Add suggested ranges for review').invoke();r.update()
            next(w for w in win.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Suggest private screens and functions').invoke();r.update()
            screen=next(w for w in win.winfo_children() if isinstance(w,tk.Toplevel) and w.title()=='Recursive screen and function suggestions')
            assert 'private struct Screen: View' in next(w for w in screen.winfo_children() if isinstance(w,tk.Text)).get('1.0','end')
            next(w for w in screen.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Add suggested ranges for review').invoke();r.update()
            next(w for w in win.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Review selected ranges').invoke();r.update()
            d=next(w for w in win.winfo_children() if isinstance(w,tk.Toplevel));text=next(w for w in d.winfo_children() if isinstance(w,tk.Text)).get('1.0','end');assert '-func feature() { helper() }' in text and '-feature()' in text
            assert not any(w.cget('text')=='Apply reviewed changes' for w in d.winfo_children() if isinstance(w,ttk.Button))
            originals={p:p.read_bytes() for p in root.glob('*.swift')}
            next(w for w in d.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')=='Paired Apple SDK builds then apply').invoke();r.update()
            gate=next(w for w in d.winfo_children() if isinstance(w,tk.Toplevel))
            fields=[w for w in gate.winfo_children() if isinstance(w,ttk.Entry)]
            fields[0].insert(0,'App.xcodeproj');fields[1].insert(0,'App')
            def button(label):return next(w for w in gate.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')==label)
            with TemporaryDirectory() as artifacts:
                bundle=Path(artifacts)/'bundle.zip';receipt=Path(artifacts)/'receipt.json'
                with patch('apple_gate_window.filedialog.asksaveasfilename',return_value=str(bundle)):
                    button('Export paired validation ZIP').invoke()
                import zipfile
                with zipfile.ZipFile(bundle) as z:manifest=json.loads(z.read('manifest.json'))
                data=dict(version=1,manifest=manifest,baseline='passed',proposed='failed',run_id='fixture',commit='fixture')
                receipt.write_text(json.dumps(data))
                with patch('apple_gate_window.filedialog.askopenfilename',return_value=str(receipt)),patch('apple_gate_window.messagebox.showerror') as error:
                    button('Import trusted receipt and apply').invoke();assert error.called
                assert all(p.read_bytes()==b for p,b in originals.items())
                data['proposed']='passed';receipt.write_text(json.dumps(data))
                with patch('apple_gate_window.filedialog.askopenfilename',return_value=str(receipt)),patch('apple_gate_window.messagebox.askyesno',return_value=True),patch('batch_removal_window.messagebox.showerror') as error:
                    button('Import trusted receipt and apply').invoke();assert not error.called
                assert all(p.read_bytes()==b'' for p in originals)
                assert s.history;s.undo();assert all(p.read_bytes()==b for p,b in originals.items())
        print('Batch GUI review passed')
    finally:r.destroy()
if __name__=='__main__':main()
