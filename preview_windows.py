import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from expanded_preview import expand_mapped, origin_at
from style_engine import properties
from state_engine import display
import re

def expanded_window(studio, mask, end_group, elements, layout, containers):
    if not studio.root or not studio.path:return
    studio.save(); source=studio.source(); root=studio.root; offset=0
    if studio.active_screen:
        offset,b=studio.active_screen;source=source[offset:b]
    try:
        expanded,spans,snapshots=expand_mapped(source,root,mask,end_group,path=studio.path,offset=offset)
        nodes=elements(expanded)
    except ValueError as exc:return messagebox.showerror('Expanded preview',str(exc))
    win=tk.Toplevel(studio.r);win.title('Expanded custom views — source navigation');win.geometry('480x750')
    ttk.Label(win,text='Double-click a control to edit its original definition.').pack()
    info=tk.StringVar(value='Static expansion of supported arguments and bindings; no Swift execution.')
    ttk.Label(win,textvariable=info,wraplength=450).pack(fill='x')
    canvas=tk.Canvas(win,bg='#111d2b');canvas.pack(side='left',fill='both',expand=True)
    bar=ttk.Scrollbar(win,command=canvas.yview);bar.pack(side='right',fill='y');canvas.configure(yscrollcommand=bar.set)
    def locate(i,go=False):
        origin=origin_at(spans,nodes[i][0])
        if not origin:return
        p,pos,synthetic=origin; old=snapshots.get(p)
        line=old.count('\n',0,pos)+1 if old is not None else 1
        info.set(f'{p.relative_to(root)}:{line}'+(' • component definition' if synthetic else ''))
        if not go:return
        try:
            if studio.root!=root or old is None or p.read_text(encoding='utf-8')!=old or (studio.path==p and studio.source()!=old):
                raise ValueError('Source changed; reopen expanded preview.')
        except (OSError,ValueError) as exc:return messagebox.showwarning('Source navigation',str(exc),parent=win)
        studio.jump(p,line)
        if studio.run:studio.set_mode(False)
        studio.refresh()
        matches=[j for j,n in enumerate(studio.nodes) if n[0]==pos]
        if len(matches)==1 and not synthetic:studio.choose(matches[0])
        elif synthetic:studio.scope_screen(pos)
        win.destroy()
    styles={i:properties(expanded[a:b],mask,end_group) for i,(a,b,_,_) in enumerate(nodes)}
    boxes,total=layout(nodes,350,styles);canvas.configure(scrollregion=(0,0,390,total+30))
    for i,x,y,w,h in boxes:
        a,b,kind,label=nodes[i];x+=12;y+=12;tag=f'node{i}';st=styles[i]
        if kind=="Toggle":
            value=re.search(r"isOn\s*:\s*\.constant\s*\(\s*(true|false)\s*\)",mask(expanded[a:b]))
            if value:label += " • "+display(value[1]=="true",kind)
        canvas.create_rectangle(x,y,x+w,y+h,fill=st.get('background') or '#172d40',outline='#456579',tags=(tag,))
        canvas.create_text(x+w/2,y+(10 if kind in containers else h/2),text=label[:max(4,int(w/7))],fill=st.get('foregroundColor') or st.get('foregroundStyle') or '#e6f1ff',font=('Segoe UI',int(st.get('font',12))),tags=(tag,))
        canvas.tag_bind(tag,'<Button-1>',lambda e,i=i:locate(i))
        canvas.tag_bind(tag,'<Double-1>',lambda e,i=i:locate(i,True))

def screenshot_window(root):
    path=filedialog.askopenfilename(parent=root,title='Open downloaded simulator screenshot',filetypes=[('PNG screenshot','*.png')])
    if not path:return
    win=tk.Toplevel(root);win.title('Actual iOS simulator screenshot');win.geometry('600x800')
    try:original=tk.PhotoImage(file=path)
    except tk.TclError as exc:win.destroy();return messagebox.showerror('Screenshot',str(exc),parent=root)
    canvas=tk.Canvas(win,bg='#101722');canvas.pack(fill='both',expand=True)
    def resize(event):
        factor=max(1,(original.width()+max(1,event.width)-1)//max(1,event.width),(original.height()+max(1,event.height)-1)//max(1,event.height))
        canvas.image=original.subsample(factor);canvas.delete('all');canvas.create_image(event.width/2,event.height/2,image=canvas.image)
    canvas.bind('<Configure>',resize)
