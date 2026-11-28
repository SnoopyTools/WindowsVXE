"""Interactive native screenshots via SSH/idb, all Tk calls on main thread."""
import queue
import tempfile
from pathlib import Path, PurePosixPath
import threading
import tkinter as tk
from tkinter import ttk, messagebox
from simulator_session import Target, Frame, refresh, checked, deploy_command, snapshot_archive, upload_snapshot


def open_session(parent, host='', device='', project='', scheme='', bundle='', studio=None):
    w = tk.Toplevel(parent); w.title('Interactive remote iOS simulator'); w.geometry('950x850')
    form = ttk.Frame(w); form.pack(fill='x', padx=8, pady=5)
    values = {}
    for i, (key, label, initial) in enumerate((('host','SSH host',host),('device','Simulator UUID',device),('scale','Confirmed pixel scale',''),('project','Remote project/workspace',project),('scheme','Shared scheme',scheme),('bundle','Bundle identifier',bundle))):
        ttk.Label(form,text=label).grid(row=i,column=0,sticky='w'); var=tk.StringVar(value=initial); values[key]=var
        widget=ttk.Combobox(form,textvariable=var,values=('1','2','3'),state='readonly') if key=='scale' else ttk.Entry(form,textvariable=var)
        widget.grid(row=i,column=1,sticky='ew',padx=5,pady=1)
    form.columnconfigure(1,weight=1)
    ttk.Label(w,text='Requires an authorised Mac, booted simulator and idb on the SSH PATH. Confirm the device scale before input.',wraplength=880).pack(anchor='w',padx=8)
    controls=ttk.Frame(w);controls.pack(fill='x',padx=8,pady=4)
    textrow=ttk.Frame(w);textrow.pack(fill='x',padx=8)
    typed=tk.StringVar();ttk.Entry(textrow,textvariable=typed).pack(side='left',fill='x',expand=True)
    status=tk.StringVar(value='Connect to capture a native screenshot.');ttk.Label(w,textvariable=status,wraplength=880).pack(fill='x',padx=8,pady=3)
    image_area=tk.Label(w,anchor='nw',bd=0,highlightthickness=0,padx=0,pady=0);image_area.pack(expand=True,anchor='n')
    log=tk.Text(w,height=5,wrap='word');log.pack(fill='x',padx=8,pady=4)
    results=queue.Queue(); state={'target':None,'busy':False,'closed':False,'frame':None,'image':None,'start':None}
    auto=tk.BooleanVar(value=False)
    def note(s):
        status.set(s.splitlines()[-1][:240]);log.insert('end',s+'\n');log.see('end')
    def selection():return Target(values['host'].get().strip(),values['device'].get().strip(),int(values['scale'].get() or '0'))
    def invalidate(*_):
        state['target']=None;state['frame']=None;state['start']=None;state['image']=None;image_area.configure(image='');auto.set(False);status.set('Connection settings changed. Connect again.')
    for key in ('host','device','scale'):values[key].trace_add('write',invalidate)
    def start(target,action=None,connect=False,deploy=None,upload=None):
        if state['busy']:return
        state['busy']=True;state['frame']=None;state['start']=None
        status.set('Building, installing and launching…' if deploy else 'Uploading reviewed snapshot…' if upload else 'Connecting / refreshing native screenshot…')
        def work():
            try:
                msg=''
                if connect:
                    checked(target.command('idb','ui','tap','--help'))
                if deploy:msg=checked(deploy,timeout=1800)
                remote=None
                if upload:
                    tmp,digest,relative=upload
                    try:remote=str(PurePosixPath(upload_snapshot(target,Path(tmp.name)/'snapshot.tar.gz',digest))/relative)
                    finally:tmp.cleanup()
                frame=refresh(target,action) if not upload else None
                results.put((target,frame,msg,None,remote))
            except Exception as exc:results.put((target,None,'',str(exc),None))
        threading.Thread(target=work,daemon=True).start()
    def connect():
        try:target=selection()
        except Exception as e:return note(str(e))
        if state['busy']:return
        state['target']=target;start(target,connect=True)
    def current():
        if state['target'] is None:raise ValueError('Connect first')
        return state['target']
    def safe(fn):
        def invoke():
            try:fn()
            except Exception as exc:note(str(exc))
        return invoke
    def deploy():
        target=current()
        if state['busy']:return
        cmd=deploy_command(target,*(values[k].get().strip() for k in ('project','scheme','bundle')))
        if messagebox.askyesno('Remote build','Build scripts will execute on your authorised Mac. Install and launch the selected app on this simulator?',parent=w):start(target,deploy=cmd)
    def upload():
        target=current()
        if state['busy']:return
        if studio is None or not studio.root:raise ValueError('Import a project and open this panel from Studio’s Build menu')
        relative=values['project'].get().strip();scheme=values['scheme'].get().strip()
        if Path(relative).is_absolute():raise ValueError('For upload, enter the relative project/workspace path in the working copy')
        auto.set(False);studio.save();tmp=tempfile.TemporaryDirectory(prefix='vxs-remote-')
        try:
            files,blocked,digest=snapshot_archive(studio.root,relative,scheme,Path(tmp.name)/'snapshot.tar.gz')
            review=tk.Toplevel(w);review.title('Review remote snapshot');review.geometry('750x500')
            ttk.Label(review,text=f'Upload {len(files)} files to {target.host}? Only the frozen working copy will be transferred.').pack(anchor='w',padx=8)
            listing=tk.Text(review,wrap='none');listing.pack(fill='both',expand=True,padx=8,pady=4)
            listing.insert('end','SHA-256: '+digest+'\n\n'+'\n'.join(files)+'\n\nExcluded:\n'+'\n'.join(blocked));listing.configure(state='disabled')
            def cancel():tmp.cleanup();review.destroy()
            def confirm():
                if state['busy'] or state['target']!=target:cancel();note('Session changed; review a new snapshot.');return
                review.destroy();start(target,upload=(tmp,digest,relative))
            ttk.Button(review,text='Confirm upload',command=confirm).pack(side='left',padx=8,pady=5)
            ttk.Button(review,text='Cancel',command=cancel).pack(side='left');review.protocol('WM_DELETE_WINDOW',cancel)
        except Exception:tmp.cleanup();raise
    def send_text():
        target=current()
        if state['busy'] or state['frame'] is None:return
        value=typed.get();target.input('text',value);typed.set('');start(target,('text',value))
    def press(e):
        if not state['busy'] and state['frame']:
            try:state['frame'].point(e.x,e.y);state['start']=(e.x,e.y)
            except ValueError:pass
    def release(e):
        a=state['start'];state['start']=None
        if a is not None and not state['busy'] and state['frame']:
            try:start(current(),state['frame'].gesture(a,(e.x,e.y)))
            except ValueError as exc:note(str(exc))
    image_area.bind('<ButtonPress-1>',press);image_area.bind('<ButtonRelease-1>',release)
    def poll():
        if state['closed']:return
        try:
            target,frame,msg,error,remote=results.get_nowait();state['busy']=False
            if target==state['target']:
                if error:auto.set(False);note(error)
                elif remote:
                    values['project'].set(remote);note('Uploaded snapshot: '+remote+' (retained on remote host). Refresh or build next.')
                else:
                    try:
                        data,width,height=frame
                        factor=max(1,(width+499)//500,(height+499)//500)
                        image=tk.PhotoImage(data=data,format='png').subsample(factor,factor)
                        mapping=Frame(width,height,target.scale,image.width(),image.height())
                        state.update(image=image,frame=mapping);image_area.configure(image=image)
                        status.set(f'Native screenshot {width}×{height} px; {width//target.scale}×{height//target.scale} pt. Click or drag to interact.')
                        if msg:log.insert('end',msg[-3000:]+'\n')
                    except Exception as exc:auto.set(False);note(str(exc))
        except queue.Empty:pass
        w.after(75,poll)
    def tick():
        if state['closed']:return
        if auto.get() and state['target'] and not state['busy'] and state['start'] is None:start(state['target'])
        w.after(1800,tick)
    for label,fn in [('Connect',connect),('Refresh',lambda:start(current())),('Build / install / launch',deploy),('Upload working copy',upload)]:ttk.Button(controls,text=label,command=safe(fn)).pack(side='left',padx=3)
    ttk.Checkbutton(controls,text='Auto-refresh',variable=auto).pack(side='left',padx=5)
    ttk.Button(textrow,text='Send non-secret text',command=safe(send_text)).pack(side='left',padx=4)
    def close():
        if state['busy'] and not messagebox.askyesno('Remote command','A remote command may continue after closing. Close anyway?',parent=w):return
        state['closed']=True;w.destroy()
    w.protocol('WM_DELETE_WINDOW',close);w.after(75,poll);w.after(1800,tick)
    return w
