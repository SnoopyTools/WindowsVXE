import atexit, subprocess, threading, tkinter as tk
import queue
from simulator_capture import devices_command, parse_devices, capture_command, decode_capture
from tkinter import ttk, messagebox
from remote_mac import ssh_command,tunnel_command,launch_command,build_command


def open_remote_mac(parent):
    w=tk.Toplevel(parent); w.title('Remote Mac • genuine iOS simulator'); w.geometry('900x650')
    fields={}
    for key,label,default in [('host','SSH alias or user@hostname',''),('device','Simulator UUID',''),('bundle','Installed app bundle identifier',''),('project','Absolute Mac Xcode project/workspace path',''),('scheme','Shared scheme',''),('app','Absolute Mac compiled .app path',''),('port','Local VNC port','15900')]:
        row=ttk.Frame(w);row.pack(fill='x',padx=8,pady=2);ttk.Label(row,text=label,width=43).pack(side='left');v=tk.StringVar(value=default);fields[key]=v;ttk.Entry(row,textvariable=v).pack(side='left',fill='x',expand=True)
    ttk.Label(w,text='Requires your own reachable Mac, Xcode, Remote Login, Screen Sharing and a Windows VNC viewer.').pack(anchor='w',padx=8)
    out=tk.Text(w,wrap='word',height=16);out.pack(fill='both',expand=True,padx=8,pady=6)
    tunnel=[None]; busy=[False];closed=[False]
    def log(s):
        if not closed[0]:out.insert('end',s+'\n');out.see('end')
    def execute(cmd,timeout=120):
        if busy[0]:return log('Another remote command is running.')
        busy[0]=True;log('Running remote command…')
        def work():
            try:
                p=subprocess.run(cmd,capture_output=True,text=True,timeout=timeout);msg=f'Exit {p.returncode}\n{p.stdout}\n{p.stderr}'
            except Exception as e:msg=str(e)
            try:w.after(0,lambda:finish(msg))
            except (RuntimeError,tk.TclError):pass
        def finish(msg):busy[0]=False;log(msg)
        threading.Thread(target=work,daemon=True).start()
    def val(k):return fields[k].get().strip()
    def guarded(fn):
        def invoke():
            try:fn()
            except Exception as e:log(str(e))
        return invoke
    def command(*args,timeout=120):execute(ssh_command(val('host'),list(args)),timeout)
    def device():
        import uuid
        return str(uuid.UUID(val('device')))
    def install():
        path=val('app')
        if not path.startswith('/') or not path.endswith('.app'):raise ValueError('Enter absolute compiled .app path on Mac')
        command('xcrun','simctl','install',device(),path)
    def start():
        if tunnel[0] and tunnel[0].poll() is None:return log('Tunnel already running.')
        tunnel[0]=subprocess.Popen(tunnel_command(val('host'),val('port')),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        def check():
            if tunnel[0] and tunnel[0].poll() is None:log('SSH tunnel process running. Open VNC viewer at 127.0.0.1:'+val('port')+' (some viewers use host::port). Authenticate to the Mac. If connection fails, check Screen Sharing and SSH forwarding.')
            else:log('Tunnel exited. Check SSH authentication, host reachability and port availability.')
        w.after(1200,check)
    def cleanup():
        if tunnel[0] and tunnel[0].poll() is None:tunnel[0].terminate()
    atexit.register(cleanup)
    def stop():
        if tunnel[0] and tunnel[0].poll() is None:tunnel[0].terminate()
        tunnel[0]=None;log('Tunnel stopped.')
    for actions in [[('Check Xcode',lambda:command('xcodebuild','-version')),('List simulators',lambda:command('xcrun','simctl','list','devices','available')),('Boot simulator',lambda:command('xcrun','simctl','boot',device())),('Open Simulator',lambda:command('open','-a','Simulator')),('Wait for boot',lambda:command('xcrun','simctl','bootstatus',device(),'-b',timeout=300))],[('Build on Mac',lambda:execute(build_command(val('host'),val('project'),val('scheme'),device()),1800)),('Install .app',install),('Launch app',lambda:execute(launch_command(val('host'),device(),val('bundle')))),('Start VNC tunnel',start),('Stop tunnel',stop)]]:
        row=ttk.Frame(w);row.pack(fill='x',padx=8,pady=4)
        for name,fn in actions:ttk.Button(row,text=name,command=guarded(fn)).pack(side='left',padx=2)
    # A queue keeps all Tk operations on the UI thread.
    results=queue.Queue()
    def remote_result(cmd, handler):
        if busy[0]:return log('Another remote command is running.')
        busy[0]=True
        def work():
            try:
                p=subprocess.run(cmd,capture_output=True,text=True,timeout=90,check=True)
                results.put((handler,p.stdout,None))
            except Exception as exc:results.put((handler,None,str(exc)))
        threading.Thread(target=work,daemon=True).start()
    def poll_results():
        if closed[0]:return
        try:
            handler,data,error=results.get_nowait()
            busy[0]=False
            if error:log(error)
            else:
                try:handler(data)
                except Exception as exc:log(str(exc))
        except queue.Empty:pass
        w.after(100,poll_results)
    def choose_device(raw):
        devices=parse_devices(raw)
        picker=tk.Toplevel(w);picker.title('Available iOS simulators')
        listing=tk.Listbox(picker,width=85,height=12);listing.pack(fill='both',expand=True)
        for uid,name,runtime,state in devices:listing.insert('end',f'{name} | {runtime} | {state} | {uid}')
        def select():
            if listing.curselection():
                fields['device'].set(devices[listing.curselection()[0]][0]);picker.destroy()
        ttk.Button(picker,text='Select simulator',command=select).pack()
        listing.bind('<Double-Button-1>',lambda _:select())
    def show_capture(raw):
        data,width,height=decode_capture(raw)
        viewer=tk.Toplevel(w);viewer.title(f'Native simulator screenshot • {width}×{height}')
        try:
            image=tk.PhotoImage(data=data,format='png')
            factor=max(1,(width+479)//480,(height+799)//800)
            image=image.subsample(factor,factor)
            label=ttk.Label(viewer,image=image);label.image=image;label.pack()
            ttk.Label(viewer,text='Read-only native snapshot. Use VNC for interaction.').pack()
        except Exception:
            viewer.destroy();raise
    row=ttk.Frame(w);row.pack(fill='x',padx=8,pady=4)
    ttk.Button(row,text='Choose iOS simulator',command=guarded(lambda:remote_result(devices_command(val('host')),choose_device))).pack(side='left',padx=2)
    ttk.Button(row,text='Capture native screenshot',command=guarded(lambda:remote_result(capture_command(val('host'),device()),show_capture))).pack(side='left',padx=2)
    from simulator_session_window import open_session
    ttk.Button(row,text='Interactive simulator',command=guarded(lambda:open_session(w,**{k:val(k) for k in ('host','device','project','scheme','bundle')}))).pack(side='left',padx=2)
    w.after(100,poll_results)
    def close():
        if busy[0] and not messagebox.askyesno('Remote command','A remote command may continue after closing. Close anyway?',parent=w):return
        stop();atexit.unregister(cleanup);closed[0]=True;w.destroy()
    w.protocol('WM_DELETE_WINDOW',close)
