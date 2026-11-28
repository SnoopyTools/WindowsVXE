import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from storyboard_tools import parse,rename,resize,remove_control,constraints,edit_constraint,add_constraint,remove_constraint, navigation_options, initial_screen

def open_storyboards(studio):
    if not studio.root:return messagebox.showinfo('UIKit','Import a project first.')
    studio.save();project_root=studio.root;files=sorted(p for p in studio.root.rglob('*') if p.suffix.lower() in ('.storyboard','.xib'))
    if not files:return messagebox.showinfo('UIKit','No storyboard or XIB files found.')
    win=tk.Toplevel(studio.r);win.title('UIKit storyboard inspector — layout preview');win.geometry('930x710')
    choice=ttk.Combobox(win,state='readonly',values=[str(p.relative_to(studio.root)) for p in files]);choice.pack(fill='x');choice.current(0)
    scene=ttk.Combobox(win,state='readonly');scene.pack(fill='x')
    layout=tk.BooleanVar(value=False)
    intrinsic=tk.BooleanVar(value=False)
    size=ttk.Combobox(win,state='readonly',values=['390 x 844','375 x 667','430 x 932','320 x 568','844 x 390']);size.current(0);size.pack(fill='x')
    ttk.Label(win,text='Approximate constraints and priorities; unsupported groups retain saved frames.').pack()
    inset=tk.StringVar(value='')
    inset_row=ttk.Frame(win);inset_row.pack(fill='x')
    ttk.Label(inset_row,text='Safe area (top, left, bottom, right; blank = unknown)').pack(side='left')
    inset_entry=ttk.Entry(inset_row,textvariable=inset);inset_entry.pack(side='left',fill='x',expand=True)
    panel=ttk.Panedwindow(win,orient='horizontal');panel.pack(fill='both',expand=True)
    left=ttk.Frame(panel);right=ttk.Frame(panel);panel.add(left,weight=1);panel.add(right,weight=2)
    tree=ttk.Treeview(left,show='tree');tree.pack(fill='both',expand=True)
    info=tk.Text(left,height=8);info.pack(fill='x');canvas=tk.Canvas(right,bg='#101722');canvas.pack(fill='both',expand=True)
    state={'screens':[],'controls':{},'source':'','back':[]}
    def load(*_):
        state['back'].clear()
        try:
            state['source']=files[choice.current()].read_text(encoding='utf-8');state['screens']=parse(state['source'])
        except Exception as exc:messagebox.showerror('Storyboard',str(exc),parent=win);return
        scene['values']=[s[1]+' ['+s[0]+']' for s in state['screens']];scene.set('');tree.delete(*tree.get_children());canvas.delete('all');state['controls'].clear()
        if state['screens']:
            index=initial_screen(state['source'])
            scene.current(index);draw()
    def draw(*_):
        tree.delete(*tree.get_children());canvas.delete('all');state['controls'].clear();info.delete('1.0','end')
        if scene.current()<0:return
        _,name,root,links=state['screens'][scene.current()]
        info.insert('1.0',name+'\nController segues: '+str(links))
        if root is None:return
        if layout.get():
            from autolayout import preview
            try:
                width,height=map(float,size.get().split(' x ')); safe=tuple(map(float,inset.get().split(','))) if inset.get().strip() else None
                root,warnings=preview(state['source'],scene.current(),width,height,safe_area=safe,intrinsic=intrinsic.get())
                info.insert('end','\n'+('\n'.join(warnings) or 'Supported constraints resolved (approximation).'))
            except Exception as exc:info.insert('end','\nLayout unavailable: '+str(exc))
        w,h=root.frame[2:];scale=min(410/max(1,w),580/max(1,h),1.5)
        def add(c,parent,ox,oy):
            x,y,w,h=c.frame;x=ox+x*scale;y=oy+y*scale
            item=tree.insert(parent,'end',text=c.kind+' • '+c.title,open=True);state['controls'][item]=c
            if w>0 and h>0:
                canvas.create_rectangle(x,y,x+w*scale,y+h*scale,fill='#1e3448',outline='#6492ad',tags=(item,));canvas.create_text(x+w*scale/2,y+h*scale/2,text=c.title[:45],fill='white',tags=(item,));canvas.tag_bind(item,'<Button-1>',lambda e,i=item:(tree.selection_set(i),tree.see(i)))
            for child in c.children:add(child,item,x,y)
        add(root,'',15,15)
    def select(*_):
        if not tree.selection():return
        c=state['controls'].get(tree.selection()[0]);
        if not c:return
        info.delete('1.0','end');info.insert('1.0',f'{c.kind}  {c.id}\n{c.frame}\nActions: {c.actions}\nSegues: {c.segues}')
    def apply_change(transform):
        import difflib
        if not tree.selection():return
        c=state['controls'][tree.selection()[0]]
        if studio.root!=project_root:return messagebox.showerror("Edit","Project changed; reopen inspector.",parent=win)
        p=files[choice.current()];studio.save()
        try:
            old=p.read_text(encoding='utf-8')
            if old!=state['source']:raise ValueError('Source changed; reopen inspector.')
            new=transform(old,c)
            if new is None or new==old:return
            review=tk.Toplevel(win);review.title('Review XML changes');review.geometry('850x520')
            output=tk.Text(review,wrap='none');output.pack(fill='both',expand=True)
            output.insert('1.0',''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='Before',tofile='After')));output.configure(state='disabled')
            def commit():
                if studio.root!=project_root:return messagebox.showerror("Edit","Project changed; reopen inspector.",parent=review)
                studio.save()
                if p.read_text(encoding='utf-8')!=old:messagebox.showerror('Edit','Source changed; reopen review.',parent=review);return
                try:
                    recorded=studio.apply_changes({p:(old,new)});studio.history.append(recorded)
                    if studio.path==p:studio.set_buffer(new);studio.refresh()
                    review.destroy();load()
                except Exception as exc:messagebox.showerror('Edit',str(exc),parent=review)
            ttk.Button(review,text='Apply to working copy',command=commit).pack();ttk.Button(review,text='Cancel',command=review.destroy).pack()
        except Exception as exc:messagebox.showerror('Edit',str(exc),parent=win)
    def edit():
        def transform(old,c):
            title=simpledialog.askstring('Text','New literal text',initialvalue=c.title,parent=win)
            return rename(old,c.id,title) if title is not None else None
        apply_change(transform)
    def flatten(c):
        yield c
        for child in c.children:yield from flatten(child)
    def frame_edit():
        def transform(old,c):
            value=simpledialog.askstring('Saved frame','X, Y, width, height (Auto Layout may override)',initialvalue=', '.join(map(str, next((e.frame for e in flatten(parse(old)[scene.current()][2]) if e.id==c.id),c.frame))),parent=win)
            return resize(old,c.id,tuple(float(x.strip()) for x in value.split(','))) if value is not None else None
        apply_change(transform)
    def constraint_edit():
        if not tree.selection():return
        c=state['controls'][tree.selection()[0]]
        try:rows=constraints(state['source'],c.id)
        except ValueError as exc:return messagebox.showerror('Constraints',str(exc),parent=win)
        if not rows:return messagebox.showinfo('Constraints','No supported constraints reference this control.',parent=win)
        dialog=tk.Toplevel(win);dialog.title('Constraints for '+c.id);dialog.geometry('750x350')
        listing=tk.Listbox(dialog,exportselection=False);listing.pack(fill='both',expand=True)
        for r in rows:listing.insert('end',f"{r['id']} | {r['first_attribute']} {r['relation']} {r['second_attribute']} | multiplier {r['multiplier']} | constant {r['constant']} | priority {r['priority']}")
        def change():
            if not listing.curselection():return
            if not tree.selection() or state['controls'].get(tree.selection()[0])!=c:return messagebox.showerror('Constraints','Selection changed; reopen constraint editor.',parent=dialog)
            r=rows[listing.curselection()[0]]
            value=simpledialog.askfloat('Constraint constant','New constant',initialvalue=r['constant'],parent=dialog)
            if value is None:return
            priority=simpledialog.askfloat('Constraint priority','New priority (1–1000)',initialvalue=r['priority'],minvalue=1,maxvalue=1000,parent=dialog)
            if priority is None:return
            relation=simpledialog.askstring('Constraint relation','equal, lessThanOrEqual, or greaterThanOrEqual',initialvalue=r['relation'],parent=dialog)
            if relation is None:return
            multiplier=simpledialog.askstring('Constraint multiplier','Positive number or ratio (e.g. 1:2)',initialvalue=r['multiplier'],parent=dialog) if r['second'] else None
            if r['second'] and multiplier is None:return
            dialog.destroy();apply_change(lambda old,c:edit_constraint(old,r['id'],constant=value,priority=priority,relation=relation.strip(),multiplier=multiplier))
        def delete_constraint():
            if not listing.curselection():return
            if not tree.selection() or state['controls'].get(tree.selection()[0])!=c:return messagebox.showerror('Constraints','Selection changed; reopen constraint editor.',parent=dialog)
            r=rows[listing.curselection()[0]]
            dialog.destroy();apply_change(lambda old,c:remove_constraint(old,r['id']))
        ttk.Button(dialog,text='Review constraint edit',command=change).pack()
        ttk.Button(dialog,text='Review constraint removal',command=delete_constraint).pack()
    def create_constraint():
        def transform(old,c):
            attribute=simpledialog.askstring('New constraint','First attribute (width, height, leading, trailing, top, bottom, centerX, centerY)',parent=win)
            if attribute is None:return
            second=simpledialog.askstring('New constraint','Parent or sibling object ID (blank for fixed width/height)',parent=win)
            if second is None:return
            second=second.strip()
            other=simpledialog.askstring('New constraint','Second attribute',initialvalue=attribute,parent=win) if second else None
            if second and other is None:return
            constant=simpledialog.askfloat('New constraint','Constant',initialvalue=0,parent=win)
            if constant is None:return
            return add_constraint(old,c.id,attribute.strip(),second=second or None,second_attribute=other.strip() if other else None,constant=constant)
        apply_change(transform)
    def follow():
        index=scene.current()
        if index<0:return
        selected=state['controls'].get(tree.selection()[0]) if tree.selection() else None
        links=selected.segues if selected else state['screens'][index][3]
        try:options=navigation_options(state['source'],links)
        except ValueError as exc:return messagebox.showinfo('Navigation',str(exc),parent=win)
        def go(target):
            state['back'].append(index);scene.current(target);draw()
        if len(options)==1:go(options[0][1]);return
        dialog=tk.Toplevel(win);dialog.title('Choose preview destination');dialog.transient(win)
        for label,target in options:
            ttk.Button(dialog,text=f'{label} [{state["screens"][target][0]}]',command=lambda t=target:(dialog.destroy(),go(t))).pack(fill='x')
        dialog.grab_set()
    def back():
        if state['back']:scene.current(state['back'].pop());draw()
    ttk.Button(left,text='Follow selected segue',command=follow).pack(fill='x')
    ttk.Button(left,text='Back in preview',command=back).pack(fill='x')
    inset_entry.bind('<Return>',draw)
    ttk.Button(inset_row,text='Apply insets',command=draw).pack(side='left')
    def remove():
        apply_change(lambda old,c:remove_control(old,c.id))
    ttk.Checkbutton(left,text='Approximate Auto Layout',variable=layout,command=draw).pack(fill='x');size.bind('<<ComboboxSelected>>',draw)
    ttk.Checkbutton(left,text='Estimate intrinsic sizes',variable=intrinsic,command=draw).pack(fill='x')
    ttk.Button(left,text='Add constraint',command=create_constraint).pack(fill='x')
    ttk.Button(left,text='Edit constraints',command=constraint_edit).pack(fill='x')
    ttk.Button(left,text='Edit saved frame',command=frame_edit).pack(fill='x')
    ttk.Button(left,text='Review control removal',command=remove).pack(fill='x')
    ttk.Button(left,text='Edit selected literal text',command=edit).pack(fill='x');choice.bind('<<ComboboxSelected>>',load);scene.bind('<<ComboboxSelected>>',lambda e:(state['back'].clear(),draw()));tree.bind('<<TreeviewSelect>>',select);load()
