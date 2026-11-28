"""Exercise actual Tk storyboard inspector navigation and safe-area controls."""
import tkinter as tk
from tkinter import ttk
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from storyboard_window import open_storyboards
from test_priority_navigation import NAV
from test_constraint_edit import SOURCE

def main():
    r=tk.Tk()
    try:
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/'Main.storyboard';p.write_text(NAV,encoding='utf-8')
            studio=SimpleNamespace(root=Path(tmp),r=r,save=lambda:None)
            open_storyboards(studio);r.update()
            def widgets(w):
                yield w
                for c in w.winfo_children():yield from widgets(c)
            ws=list(widgets(r));scene=[w for w in ws if isinstance(w,ttk.Combobox)][1]
            tree=next(w for w in ws if isinstance(w,ttk.Treeview))
            controls={w.cget('text'):w for w in ws if isinstance(w,(ttk.Button,ttk.Checkbutton))}
            tree.selection_set(tree.get_children(tree.get_children()[0])[0]);r.update()
            controls['Follow selected segue'].invoke();r.update();assert scene.current()==2
            controls['Back in preview'].invoke();r.update();assert scene.current()==0
            entry=next(w for w in ws if isinstance(w,ttk.Entry) and not isinstance(w,ttk.Combobox))
            entry.insert(0,'10, 0, 5, 0');controls['Approximate Auto Layout'].invoke();controls['Apply insets'].invoke();r.update()
            info=next(w for w in ws if isinstance(w,tk.Text));assert 'Layout unavailable' not in info.get('1.0','end')
            assert p.read_text(encoding='utf-8')==NAV
            # Reload a separate fixture through the actual inspector file selector.
            original=SOURCE.replace('<constraint firstAttribute="width" constant="10" id="w"/>','')
            p.write_text(original,encoding='utf-8')
            file_choice=next(w for w in ws if isinstance(w,ttk.Combobox))
            file_choice.event_generate('<<ComboboxSelected>>');r.update()
            controls['Estimate intrinsic sizes'].invoke();r.update()
            tree.selection_set(tree.get_children(tree.get_children()[0])[0]);r.update()
            assert '(5.0, 2.0, 47.0, 21.0)' in info.get('1.0','end'),info.get('1.0','end')
            controls['Estimate intrinsic sizes'].invoke();r.update()
            tree.selection_set(tree.get_children(tree.get_children()[0])[0]);r.update()
            assert '(5.0, 2.0, 10.0, 12.0)' in info.get('1.0','end'),info.get('1.0','end')
            assert p.read_text(encoding='utf-8')==original
            from test_hierarchy_layout import SOURCE as HIERARCHY,c
            original=HIERARCHY.format(c('p','leading','root','leading',10)+c('a','leading','m','leading')+c('a','trailing','m','trailing')+'<constraint firstItem="p" firstAttribute="width" constant="50"/> ')
            p.write_text(original,encoding='utf-8')
            file_choice.event_generate('<<ComboboxSelected>>');r.update()
            parent=tree.get_children(tree.get_children()[0])[0]
            tree.selection_set(tree.get_children(parent)[0]);r.update()
            assert '(7.0, 2.0, 34.0, 12.0)' in info.get('1.0','end'),info.get('1.0','end')
            assert p.read_text(encoding='utf-8')==original
            from test_priority_tiers import nested
            original=nested()
            p.write_text(original,encoding='utf-8');file_choice.event_generate('<<ComboboxSelected>>');r.update()
            entry.delete(0,'end');entry.insert(0,'20, 30, 0, 0');controls['Apply insets'].invoke();r.update()
            parent=tree.get_children(tree.get_children()[0])[0]
            tree.selection_set(tree.get_children(parent)[0]);r.update()
            assert '(20.0, 15.0,' in info.get('1.0','end'),info.get('1.0','end')
            assert p.read_text(encoding='utf-8')==original
            from test_tab_navigation import TABS
            p.write_text(TABS,encoding='utf-8');file_choice.event_generate('<<ComboboxSelected>>');r.update()
            tree.selection_set(tree.get_children(tree.get_children()[0])[0]);r.update()
            controls['Follow selected segue'].invoke();r.update()
            destination=next(w for w in widgets(r) if isinstance(w,ttk.Button) and w.cget('text')=='show: viewController [c]')
            destination.invoke();r.update();assert scene.current()==2
            controls['Back in preview'].invoke();r.update();assert scene.current()==0
            assert p.read_text(encoding='utf-8')==TABS
            fixture=(Path(__file__).parent/'Demo'/'UIKitAccount.storyboard').read_bytes()
            p.write_bytes(fixture);file_choice.event_generate('<<ComboboxSelected>>');r.update()
            assert scene.current()==1
            entry.delete(0,'end');entry.insert(0,'44, 0, 34, 0');controls['Apply insets'].invoke();r.update()
            parent=tree.get_children(tree.get_children()[0])[0]
            tree.selection_set(tree.get_children(parent)[1]);r.update()
            assert '(16.0, 60.0, 326.0, 44.0)' in info.get('1.0','end'),info.get('1.0','end')
            controls['Follow selected segue'].invoke();r.update();assert scene.current()==2
            controls['Back in preview'].invoke();r.update();assert scene.current()==1
            assert p.read_bytes()==fixture
            print('UIKit inspector navigation, insets and intrinsic sizing GUI smoke passed')
    finally:r.destroy()
if __name__=='__main__':main()
