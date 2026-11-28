"""Real Tk event handling with synthetic screenshots and remote responses."""
import base64, struct, tempfile, time, tkinter as tk, zlib
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import patch
from simulator_session_window import open_session


def png(w,h):
    def chunk(name,data):return struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data)&0xffffffff)
    raw=(b'\0'+b'\x34\x56\x78'*w)*h
    return base64.b64encode(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b'')).decode()


def main():
    with tempfile.TemporaryDirectory() as folder:
        rootdir=Path(folder);(rootdir/'App.xcodeproj').mkdir();(rootdir/'App.xcodeproj'/'project.pbxproj').write_text('project');(rootdir/'App.swift').write_text('original')
        root=tk.Tk();root.withdraw();seen=[];uploads=[];saved=[]
        studio=SimpleNamespace(root=rootdir,save=lambda:saved.append(True))
        win=open_session(root,'mac','12345678-1234-1234-1234-123456789abc','App.xcodeproj','App','com.example.app',studio);root.update()
        def walk(w):
            for child in w.winfo_children():yield child;yield from walk(child)
        def button(w,name):return next(x for x in walk(w) if isinstance(x,ttk.Button) and x.cget('text')==name)
        def wait(fn):
            deadline=time.monotonic()+5
            while time.monotonic()<deadline:
                root.update()
                if fn():return
                time.sleep(.02)
            raise AssertionError('Timed out waiting for GUI response')
        combo=next(x for x in walk(win) if isinstance(x,ttk.Combobox));combo.set('3')
        area=next(x for x in walk(win) if isinstance(x,tk.Label));data=png(300,600)
        def refresh(target,action):seen.append((target,action));return data,300,600
        def upload(target,archive,digest):
            import tarfile,hashlib
            assert hashlib.sha256(archive.read_bytes()).hexdigest()==digest
            with tarfile.open(archive) as t:assert t.extractfile('App.swift').read()==b'original'
            uploads.append(target);return '/tmp/vxs-src.abc/project'
        with patch('simulator_session_window.refresh',side_effect=refresh),patch('simulator_session_window.checked',return_value='ok'),patch('simulator_session_window.upload_snapshot',side_effect=upload):
            button(win,'Connect').invoke();wait(lambda:bool(area.cget('image')))
            area.event_generate('<ButtonPress-1>',x=20,y=30);area.event_generate('<ButtonRelease-1>',x=20,y=30);wait(lambda:len(seen)==2)
            assert seen[-1][1]==('tap',13,20),seen
            wait(lambda:any('Click or drag' in str(x.cget('text')) for x in walk(win) if isinstance(x,ttk.Label)))
            area.event_generate('<ButtonPress-1>',x=20,y=30);area.event_generate('<ButtonRelease-1>',x=80,y=150);wait(lambda:len(seen)==3)
            assert seen[-1][1]==('swipe',13,20,53,100)
            wait(lambda:any('Click or drag' in str(x.cget('text')) for x in walk(win) if isinstance(x,ttk.Label)))
            text=next(x for x in walk(win) if isinstance(x,ttk.Entry) and not x.get());text.insert(0,'Hello simulator');button(win,'Send non-secret text').invoke();wait(lambda:len(seen)==4)
            assert seen[-1][1]==('text','Hello simulator') and not text.get()
            wait(lambda:any('Click or drag' in str(x.cget('text')) for x in walk(win) if isinstance(x,ttk.Label)))
            button(win,'Upload working copy').invoke();root.update();review=next(x for x in walk(win) if isinstance(x,tk.Toplevel) and x.title()=='Review remote snapshot')
            (rootdir/'App.swift').write_text('changed after review');button(review,'Confirm upload').invoke()
            wait(lambda:any(isinstance(x,ttk.Entry) and x.get()=='/tmp/vxs-src.abc/project/App.xcodeproj' for x in walk(win)))
            assert uploads and saved and (rootdir/'App.swift').read_text()=='changed after review'
            combo.set('2');root.update();assert not area.cget('image')
            area.event_generate('<ButtonPress-1>',x=10,y=10);area.event_generate('<ButtonRelease-1>',x=10,y=10);root.update();assert len(seen)==4
        root.destroy()
    print('Interactive remote simulator GUI smoke passed (synthetic remote responses)')

if __name__=='__main__':main()
