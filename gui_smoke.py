"""Launch the real editor, exercise a working-copy preview and verify its source is unchanged."""
import tkinter as tk
from pathlib import Path
from studio import Studio, mask
from analysis_engine import index_project

def main():
    r=tk.Tk()
    try:
        s=Studio(r);s.ios_enabled.set(False);s.open_demo();p=s.root/'IndependentCards.swift';s.jump(p,1)
        s.component_mode.set(True);s.set_mode(True)
        _,syms=index_project(s.root,mask)
        s.scope_screen(next(v[3] for v in syms if v[1]=='IndependentCards' and v[2]==p));r.update()
        ids=[i for i,n in enumerate(s.component_model.nodes) if n[3]=='Show rows'];assert len(ids)==2
        s.component_click(ids[0]);r.update();m=s.component_model
        assert [m.control(i,s.runtime)[1] for i in ids]==[True,False]
        labels=[s.preview.itemcget(i,'text') for i in s.preview.find_all() if s.preview.type(i)=='text']
        assert all(labels.count('Row '+str(n))==1 for n in range(3)),labels
        assert p.read_bytes()==(Path(__file__).resolve().parent/'Demo'/'IndependentCards.swift').read_bytes()
        print('GUI smoke passed')
    finally:r.destroy()
if __name__=='__main__':main()
