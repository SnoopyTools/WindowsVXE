import tkinter as tk
from studio import Studio,mask
from analysis_engine import index_project
from pathlib import Path

def main():
    r=tk.Tk()
    try:
        s=Studio(r);s.ios_enabled.set(False);s.open_demo();p=s.root/'ContentView.swift';s.jump(p,1);s.component_mode.set(False);s.set_mode(True)
        _,symbols=index_project(s.root,mask);s.scope_screen(next(v[3] for v in symbols if v[1]=='ContentView' and v[2]==p));r.update()
        i=next(i for i,n in enumerate(s.nodes) if n[2]=='NavigationLink');s.preview_click(i);r.update()
        assert s.path.name=='DisassemblyView.swift';s.preview_back();r.update();assert s.path==p
        assert p.read_bytes()==(Path(__file__).resolve().parent/'Demo'/'ContentView.swift').read_bytes()
        print('GUI navigation and back smoke passed')
    finally:r.destroy()
if __name__=='__main__':main()
