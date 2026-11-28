import project_tools  # noqa: F401  (normalises the temp folder on Windows first)
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from pathlib import Path
import re, shutil, tempfile, zipfile, os
import removal_engine as removal
from cascade_engine import plan_feature
from batch_removal_window import open_batch
from source_tools import tokens, mask, end_group
from preview_engine import layout, CONTAINERS
from edit_engine import edit
from navigation_engine import screen_links
from navigation_edit import retarget
from style_engine import properties as literal_properties
from property_edit import current as current_properties, rewrite as rewrite_properties
from github_panel import open_panel
from run_preview import action
from state_engine import binding, initial, state_key, constant, slider_range, display
from conditional_engine import visible_conditionals
from button_state import simulate
from list_engine import expand as expand_lists, RowAction
from tab_engine import visible_nodes, tab_label
from feature_engine import review, binding_destinations, button_destination
from analysis_engine import index_project, references, WORKFLOW
from project_tools import asset, safe_extract, working_copy, link_like
from preview_windows import expanded_window, screenshot_window
from storyboard_window import open_storyboards
from compiler_window import open_syntax
from semantic_window import open_semantic
from remote_index_window import open_remote_index
from remote_mac_window import open_remote_mac
from simulator_session_window import open_session
from semantic_removal import verify as verify_semantic
from typecheck_window import open_check
from apple_gate_window import open_apple_gate
from resource_guard import check_resources
from syntax_guard import approve
from screen_removal import candidates as screen_candidates
from ide_shell import screen_rows, file_matches
from interactive_components import ComponentPreview
from workspace_store import WorkspaceStore, atomic_write
from environment_check import show_tools
import ios_panel
import session_persistence
import ui_shell
import ui_theme
from source_buffer import normalized, checked_bytes, save_buffer

UI='Button NavigationLink Text Image Label Toggle Slider TextField SecureField Picker VStack HStack ZStack List Form Section ScrollView TabView NavigationStack NavigationView Group LazyVStack LazyHStack Spacer Divider'.split()
def elements(s):
    m=mask(s); out=[]
    for a in re.finditer(r'\b('+'|'.join(UI)+r')\s*(?=[({])',m):
        start=a.start(); j=a.end(); e=end_group(m,j)
        if e is None:continue
        while True:
            k=e
            while k<len(m) and m[k].isspace():k+=1
            if k<len(m) and m[k]=='{':
                z=end_group(m,k)
                if z is None:break
                e=z
            else:break
        # Include attached modifiers, not following sibling expressions.
        while True:
            q=re.match(r'\s*\.\w+\s*(?=[({])',m[e:])
            if not q:break
            z=end_group(m,e+q.end())
            if z is None:break
            e=z
            k=e
            while k<len(m) and m[k].isspace():k+=1
            if k<len(m) and m[k]=='{':
                z=end_group(m,k)
                if z:e=z
        label=re.match(r'\s*\(\s*"([^"\n]*)"',s[a.end():]); out.append((start,e,a.group(1),label.group(1) if label else a.group(1)))
    return out
class Studio:
    def __init__(self,r,store=None):
        self.store=store; self.loaded_bytes=None
        self.r=r; self.root=None; self.path=None; self.history=[]; self.nodes=[]; self.selected=None; self.run=False; self.backstack=[]; self.runtime={}; self.active_screen=None; self.demo=False; self.tab_state={}; self.images=[]; self.syntax_guard=tk.BooleanVar(value=False)
        ui_shell.build(self)
        if self.store:
            prefs=self.store.settings();geometry=prefs.get('geometry')
            if isinstance(geometry,str) and re.fullmatch(r'\d+x\d+[+-]\d+[+-]\d+',geometry):r.geometry(geometry)
            self.syntax_guard.set(prefs.get('validate') is True)
            r.protocol('WM_DELETE_WINDOW',self.close)
    def close(self):
        try:
            if self.store and self.root and (self.root.parent/'pending.json').exists():
                if not messagebox.askyesno('Recovery required','An interrupted edit needs recovery. Close without saving the editor buffer?',parent=self.r):return
            else:self.save()
            if self.store:self.store.save_settings(self.r.geometry(),self.syntax_guard.get())
        except Exception as exc:
            messagebox.showerror('Save failed',str(exc),parent=self.r);return
        self.r.destroy()
        if self.store:self.store.close()
    def apply_changes(self,changes,exact=None):
        if self.store:return self.store.apply(self.root,changes,exact=exact)
        for p in changes:checked_bytes(p,self.root)
        return removal.apply(changes,exact=exact)
    def open_saved(self):
        if not self.store:return messagebox.showinfo('Working copies','Persistent storage is enabled in the normal application launcher.')
        win=tk.Toplevel(self.r);win.title('Saved working copies');win.geometry('800x420')
        rows=self.store.list_projects();tree=ttk.Treeview(win,columns=('status','location'),show='tree headings');tree.heading('#0',text='Project');tree.heading('status',text='Status');tree.heading('location',text='Working copy');tree.column('status',width=140);tree.pack(fill='both',expand=True)
        for i,(label,root,pending) in enumerate(rows):tree.insert('','end',iid=str(i),text=label,values=('Recovery needed' if pending else 'Ready',str(root)))
        def go(*_):
            if not tree.selection():return
            _,root,_=rows[int(tree.selection()[0])]
            try:
                if root==self.root:
                    if (root.parent/'pending.json').exists():raise ValueError('Close and restart Studio before recovering the active workspace.')
                    win.destroy();return
                self.save()
                if (root.parent/'pending.json').exists():
                    if not messagebox.askyesno('Recover interrupted edit','Restore the pre-edit bytes from the journal before opening?',parent=win):return
                    self.store.recover(root)
                self.activate_root(root,False);win.destroy()
            except Exception as exc:messagebox.showerror('Open working copy',str(exc),parent=win)
        tree.bind('<Double-1>',go);ttk.Button(win,text='Open selected working copy',command=go).pack(fill='x')

    def refresh_screens(self):
        if not self.root:return
        self.save();_,self.screen_symbols=index_project(self.root,mask);self.filter_screens()
    def filter_screens(self):
        self.screen_tree.delete(*self.screen_tree.get_children());self.screen_visible=screen_rows(self.screen_symbols,self.root,ui_shell.query_text(self)) if self.root else []
        for i,(_,name,p,_,_) in enumerate(self.screen_visible):self.screen_tree.insert('','end',iid=str(i),text=' '+name+'   '+p.name,image=ui_theme.icon(self.r,'screen') or '')
    def go_screen(self,e=None):
        sel=self.screen_tree.selection()
        if not sel or not self.root:return
        _,name,p,offset,line=self.screen_visible[int(sel[0])];self.save();_,symbols=index_project(self.root,mask)
        matches=[s for s in symbols if s[0]=='screen' and s[1]==name and s[2]==p]
        if len(matches)!=1:self.refresh_screens();self.status.set('Screen changed; refresh and select again.');return
        _,_,p,offset,line=matches[0];self.jump(p,line);self.ios.screen=name;self.ios.stack=[];self.scope_screen(offset)
    def find_file(self):
        if not self.root:return
        win=tk.Toplevel(self.r);win.title('Find project file');win.geometry('650x420');query=tk.StringVar();entry=ttk.Entry(win,textvariable=query);entry.pack(fill='x');tree=ttk.Treeview(win,show='tree');tree.pack(fill='both',expand=True);root=self.root
        def fill(*_):
            tree.delete(*tree.get_children())
            if self.root!=root:return
            for i,p in file_matches(self.mapping,root,query.get()):tree.insert('','end',iid=i,text=str(p.relative_to(root)))
        def go(*_):
            if self.root!=root or not tree.selection():return
            self.files.selection_set(tree.selection()[0]);self.files.see(tree.selection()[0]);self.load();win.destroy()
        query.trace_add('write',fill);tree.bind('<Double-1>',go);tree.bind('<Return>',go);fill();entry.focus_set()
    def schedule(self,e=None):
        if self.job:self.r.after_cancel(self.job)
        self.job=self.r.after(400,self.refresh);session_persistence.schedule_draft(self)
    def open_file(self):
        f=filedialog.askopenfilename(filetypes=[('Swift source','*.swift'),('All files','*.*')])
        if f:self.import_project(Path(f))
    def open_demo(self):
        self.import_project(Path(__file__).resolve().parent/'Demo')
    def open_folder(self):
        f=filedialog.askdirectory();
        if f:self.import_project(Path(f))
    def open_zip(self):
        f=filedialog.askopenfilename(filetypes=[('ZIP','*.zip')]);
        if not f:return
        try:
            with tempfile.TemporaryDirectory(prefix='vxs-import-') as d:
                with zipfile.ZipFile(f) as z:
                    safe_extract(z,Path(d))
                self.import_project(Path(d),label=Path(f).name,origin=Path(f))
        except Exception as e:messagebox.showerror('Import',str(e))
    def import_project(self,f,label=None,origin=None):
        try:
            self.save()
            new_root=self.store.create(f,label,origin) if self.store else working_copy(f)
        except Exception as e:
            messagebox.showerror('Import',str(e));return
        self.activate_root(new_root,f.resolve()==(Path(__file__).resolve().parent/'Demo').resolve())
        ui_shell.after_import(self,origin or f,label)
    def activate_root(self,new_root,demo=False):
        self.component_tabs={};self.component_model=None;self.demo=demo;self.backstack=[];self.runtime={};self.active_screen=None
        self.root=new_root
        ios_panel.reset(self);ui_shell.after_activate(self,new_root)
        self.path=None;self.loaded_bytes=None;self.source_label.set("SOURCE • editable");self.history=[];self.editor.delete('1.0','end');self.editor.edit_reset();self.files.delete(*self.files.get_children());self.mapping={}
        self.populate_files(self.root,'')
        restored=session_persistence.attach_history(self)
        self.refresh_screens();self.refresh();self.status.set(f'Working copy: {self.root}'+(f' · {restored} undo step'+('s' if restored!=1 else '')+' restored' if restored else ''))
        item=next((i for i,p in self.mapping.items() if p.suffix=='.swift'),None)
        if item:
            self.files.selection_set(item);self.files.see(item);self.load()
    def populate_files(self,folder,parent):
        for p in sorted(folder.iterdir(),key=lambda p:(not p.is_dir(),p.name.casefold())):
            if p.is_dir():
                item=self.files.insert(parent,'end',text=' '+p.name,open=False,image=ui_theme.file_icon(self.r,p) or '')
                self.populate_files(p,item)
            elif p.is_file():
                item=self.files.insert(parent,'end',text=' '+p.name,image=ui_theme.file_icon(self.r,p) or '')
                self.mapping[item]=p
    def source(self):return self.editor.get('1.0','end-1c')
    def save(self):
        if self.store and self.root and (self.root.parent/'pending.json').exists():raise RuntimeError('Interrupted edit requires recovery before saving')
        if self.path:
            if self.loaded_bytes is None:raise ValueError('No loaded source snapshot; reload source first')
            previous=self.loaded_bytes
            self.loaded_bytes=save_buffer(self.path,self.root,previous,self.source(),atomic_write)
            session_persistence.clear_draft(self)
            if previous!=self.loaded_bytes:self.status.set('Saved working copy: '+self.path.name)
    def save_dialog(self):
        try:self.save()
        except Exception as exc:messagebox.showerror('Save failed',str(exc),parent=self.r)
    def set_buffer(self,content,raw=None):
        self.loaded_bytes=checked_bytes(self.path,self.root) if raw is None else raw
        if normalized(self.loaded_bytes)!=content:raise ValueError('Source changed while loading')
        self.editor.delete('1.0','end');self.editor.insert('1.0',content);self.editor.edit_reset();self.editor.edit_modified(False)
    def reload_source(self):
        if not self.path:return
        try:
            raw=checked_bytes(self.path,self.root);content=normalized(raw)
            if self.loaded_bytes is not None and self.source()!=normalized(self.loaded_bytes):
                if not messagebox.askyesno('Reload source','Discard unsaved editor changes and load the current working-copy file?',parent=self.r):return
            self.set_buffer(content,raw);self.refresh();self.status.set('Reloaded working copy: '+self.path.name)
        except Exception as exc:messagebox.showerror('Reload failed',str(exc),parent=self.r)
    def load(self,e=None):
        sel=self.files.selection()
        if not sel:return
        p=self.mapping.get(sel[0])
        if p is None:return
        if p.suffix.lower() not in ('.swift','.m','.h','.mm','.plist','.storyboard','.xib','.pbxproj','.json','.txt','.md','.xml','.strings','.xcconfig','.entitlements','.yml','.yaml','.c','.cpp','.sh'):
            self.status.set('Resource: '+str(p.relative_to(self.root))+' (not editable here)');return
        if p==self.path:return
        try:
            if p.stat().st_size>5*1024*1024:
                self.status.set('File too large for source editor: '+p.name);return
            raw=checked_bytes(p,self.root)
            if b'\x00' in raw:
                self.status.set('Binary resource: '+p.name);return
            content=normalized(raw)
            self.save()
        except (OSError,ValueError,RuntimeError) as exc:
            self.status.set('Cannot switch source: '+str(exc));messagebox.showerror('Open source',str(exc),parent=self.r)
            old=next((i for i,v in self.mapping.items() if v==self.path),None)
            if old:self.files.selection_set(old)
            return
        self.path=p;ios_panel.reset(self);self.source_label.set(str(p.relative_to(self.root)));self.active_screen=None;self.set_buffer(content,raw);ui_shell.after_load(self,p);session_persistence.offer_draft(self,raw);self.refresh()
    def highlight(self):
        for tag in ("keyword","string","comment","number"):self.editor.tag_remove(tag,"1.0","end")
        if not self.path or self.path.suffix != ".swift":return
        for a,b,k in tokens(self.source()):self.editor.tag_add(k,f"1.0+{a}c",f"1.0+{b}c")
        self.editor.tag_raise("selection_node")
    def refresh(self):
        self.highlight()
        self.active_screen=None
        if self.job:
            self.r.after_cancel(self.job)
        self.job=None;self.nodes=elements(self.source()) if self.path and self.path.suffix=='.swift' else [];self.selected=None;self.tree.delete(*self.tree.get_children());parents=[]
        for i,(a,b,t,l) in enumerate(self.nodes):
            while parents and self.nodes[parents[-1]][1]<=a:parents.pop()
            self.tree.insert(str(parents[-1]) if parents else '', 'end',iid=str(i),text=t+' · '+l,open=True);parents.append(i)
        self.draw()
    def draw(self):
        try:
            if ios_panel.draw(self):return
        except Exception as exc:
            self.ios_active=False;self.status.set('iOS preview unavailable, showing legacy layout: '+str(exc)[:160])
        if self.component_mode.get() and self.path and self.path.suffix==".swift" and self.root:
            try:return self.draw_components()
            except (ValueError,RecursionError,OSError) as exc:self.status.set("Expanded preview unavailable: "+str(exc))
        c=self.preview;c.delete('all');self.images=[];w=c.winfo_width();h=c.winfo_height();pw=min(350,max(180,w-24));x=max(8,(w-pw)//2)
        visible=list(range(len(self.nodes)))
        if self.active_screen:
            lo,hi=self.active_screen;visible=[i for i,(a,b,*_) in enumerate(self.nodes) if lo<=a<b<=hi]
        tabs={}
        if self.run:
            source=self.source(); scope=self.active_screen
            scoped=source[scope[0]:scope[1]] if scope else source
            def lookup(name):
                return self.runtime.get((self.path,scope,name),initial(scoped,name))
            visible=visible_conditionals(source,self.nodes,visible,scope,lookup,advanced=True)
            visible,tabs=visible_nodes(self.nodes,visible,self.tab_state.get(self.path,{}))
        records=expand_lists(self.source(),self.nodes,visible,end_group,lookup,interactive=True) if self.run else [(self.nodes[i],i,self.source()[self.nodes[i][0]:self.nodes[i][1]]) for i in visible]
        if self.run:
            from expression_engine import text_label
            records=[((a,b,t,(text_label(f,lookup,end_group) if t=='Text' and i is not None else None) or l),i,f) for (a,b,t,l),i,f in records]
        styles={j:literal_properties(fragment,mask,end_group) for j,(_,_,fragment) in enumerate(records)}
        boxes,total=layout([node for node,_,_ in records],pw-32,styles);bottom=max(h-8,total+80+40*len(tabs))
        c.configure(scrollregion=(0,0,w,bottom+12));c.create_rectangle(x,8,x+pw,bottom,fill='#111d2b',outline='#3f7084',width=2);c.create_text(x+pw/2,27,text='RUN • simulated behaviour' if self.run else 'DESIGN • layout approximation',fill='#65d4ef')
        for i,xx,yy,ww,hh in boxes:
            st=styles[i];node,origin,fragment=records[i];a,b,t,l=node
            if origin is not None:a,b=self.nodes[origin][:2]
            i=origin;xx+=x+16;yy+=48;tag='node'+str(i) if i is not None else 'generated'+str(a);sel=not self.run and i==self.selected
            fill=st.get('background','#142333' if t in CONTAINERS else '#1a2c40')
            if sel and 'background' not in st:fill='#244b60'
            if t=='Divider':
                c.create_line(xx,yy+hh/2,xx+ww,yy+hh/2,fill='#738499',tags=tag)
            elif self.run and t=='Spacer':
                continue
            else:
                c.create_rectangle(xx,yy,xx+ww,yy+hh,fill=fill,outline='#56cde5' if sel else '#32475a',tags=tag)
            label=t if t in CONTAINERS else l
            if self.run and t in ('Toggle','TextField','SecureField','Slider'):
                key,value=self.control_state(a,b,t)
                if value is not None:label+=' : '+display(value,t)
            picture=asset(self.root,l) if t=='Image' else None
            if picture:
                try:
                    img=tk.PhotoImage(file=str(picture)); factor=max(1, int(max(img.width()/max(1,ww-6),img.height()/max(1,hh-6))+0.999)); img=img.subsample(factor,factor);self.images.append(img);c.create_image(xx+ww/2,yy+hh/2,image=img,tags=tag)
                except tk.TclError:picture=None
            if not picture and t!='Divider':c.create_text(xx+ww/2,yy+(10 if t in CONTAINERS else hh/2),text=label[:max(3,int(ww/max(7,st.get('font',11)*0.65)))],fill=st.get('foregroundStyle',st.get('foregroundColor','#90d5ec' if t in CONTAINERS else 'white')) or 'white',tags=tag,font=('Segoe UI',int(st.get('font',11))))
            if i is not None:c.tag_bind(tag,'<Button-1>',lambda e,i=i:self.press_control(e,i));
            if self.run and isinstance(fragment,RowAction):c.tag_bind(tag,'<Button-1>',lambda e,f=fragment:self.row_click(f))
            if not self.run:c.tag_bind(tag,'<Double-1>',lambda e,i=i:(self.choose(i),self.open_screen()))
        if self.run:
            for row,(i,(options,selected)) in enumerate(tabs.items()):
                yy=total+60+row*40; tw=(pw-32)/len(options)
                for k,child in enumerate(options):
                    a,b,t,l=self.nodes[child]; tag=f'tab_{i}_{k}'; xx=x+16+k*tw
                    c.create_rectangle(xx,yy,xx+tw,yy+32,fill='#24536b' if k==selected else '#192c40',outline='#456579',tags=tag)
                    c.create_text(xx+tw/2,yy+16,text=tab_label(self.source()[a:b],l)[:max(3,int(tw/7))],fill='white',tags=tag)
                    c.tag_bind(tag,'<Button-1>',lambda e,i=i,k=k:self.switch_tab(i,k))
    def row_click(self, fragment):
        if not self.run or self.job:return
        scope=self.active_screen;source=self.source();scoped=source[scope[0]:scope[1]] if scope else source
        updates=simulate(fragment,scoped,lambda n:self.runtime.get((self.path,scope,n),initial(scoped,n)),end_group,fragment.locals)
        if updates:
            self.runtime.update({(self.path,scope,n):v for n,v in updates.items()});self.draw()
        else:self.status.set("Unsupported generated button action; Swift not executed")
    def draw_components(self):
        model=ComponentPreview(self.source(),self.root,self.path,self.active_screen,mask,end_group,elements)
        self.component_model=model
        c=self.preview;c.delete('all');self.images=[];w=c.winfo_width();pw=min(350,max(180,w-24));x=max(8,(w-pw)//2)
        ids,tabs=model.visible(self.runtime,self.component_tabs.setdefault((self.path,self.active_screen),{})) if self.run else (list(range(len(model.nodes))),{})
        records=expand_lists(model.text,model.nodes,ids,end_group,lambda n:model.lookup(n,self.runtime),interactive=True) if self.run else [(model.nodes[i],i,model.fragment(i)) for i in ids]
        if self.run:
            from expression_engine import text_label
            records=[((a,b,t,(text_label(f,lambda n:model.lookup(n,self.runtime),end_group) if t=='Text' and i is not None else None) or l),i,f) for (a,b,t,l),i,f in records]
        styles={j:literal_properties(fragment,mask,end_group) for j,(_,_,fragment) in enumerate(records)}
        boxes,total=layout([node for node,_,_ in records],pw-32,styles)
        bottom=max(c.winfo_height()-8,total+80+40*len(tabs));c.configure(scrollregion=(0,0,w,bottom+12))
        c.create_rectangle(x,8,x+pw,bottom,fill='#111d2b',outline='#3f7084',width=2)
        c.create_text(x+pw/2,27,text='EXPANDED • '+('interactive simulation' if self.run else 'click to locate source'),fill='#65d4ef')
        for j,xx,yy,ww,hh in boxes:
            node,i,fragment=records[j];a,b,t,l=node;st=styles[j];xx+=x+16;yy+=48;tag='component'+str(i) if i is not None else 'generated'+str(j)
            if self.run and t=='Spacer':continue
            c.create_rectangle(xx,yy,xx+ww,yy+hh,fill=st.get('background') or '#1a2c40',outline='#32475a',tags=tag)
            if self.run and i is not None and t in ('Toggle','TextField','SecureField','Slider'):
                _,value=model.control(i,self.runtime);l+=' : '+display(value,t)
            c.create_text(xx+ww/2,yy+(10 if t in CONTAINERS else hh/2),text=l[:max(3,int(ww/7))],fill=st.get('foregroundStyle') or st.get('foregroundColor') or 'white',font=('Segoe UI',int(st.get('font',11))),tags=tag)
            if i is not None:c.tag_bind(tag,'<Button-1>',lambda e,i=i:self.component_click(i))
            elif self.run and isinstance(fragment,RowAction):c.tag_bind(tag,'<Button-1>',lambda e,f=fragment,m=model:self.component_row_click(m,f))
        for row,(i,(options,selected)) in enumerate(tabs.items()):
            for k,child in enumerate(options):
                tw=(pw-32)/len(options);xx=x+16+k*tw;yy=total+60+row*40;tag=f'componenttab{i}_{k}'
                c.create_rectangle(xx,yy,xx+tw,yy+32,fill='#24536b' if k==selected else '#192c40',tags=tag)
                c.create_text(xx+tw/2,yy+16,text=tab_label(model.fragment(child),model.nodes[child][3])[:max(3,int(tw/7))],fill='white',tags=tag)
                c.tag_bind(tag,'<Button-1>',lambda e,i=i,k=k:self.component_tab(i,k))
    def component_row_click(self,model,fragment):
        if not self.run or self.job or model is not self.component_model or model.source!=self.source():return
        updates=model.button(fragment.origin,self.runtime,fragment.locals)
        if updates:self.runtime.update(updates);self.draw()
        else:self.status.set("Unsupported generated component action; Swift not executed")
    def component_tab(self,i,k):
        self.component_tabs.setdefault((self.path,self.active_screen),{})[self.component_model.nodes[i][0]]=k;self.draw()
    def component_click(self,i):
        model=self.component_model
        if self.job or not model or model.source!=self.source():return
        a,b,t,l=model.nodes[i];fragment=model.fragment(i)
        if not self.run:
            origin=model.origin(i)
            if not origin:return
            p,pos,synthetic=origin
            old=model.snapshots.get(p)
            if old is None or (p!=self.path and p.read_text(encoding='utf-8')!=old):return
            self.jump(p,old.count('\n',0,pos)+1)
            matches=[j for j,n in enumerate(self.nodes) if n[0]==pos]
            if len(matches)==1 and not synthetic:self.choose(matches[0])
            self.status.set('Source definition: '+p.name+' (edits affect all instances)');return
        if t in ('Toggle','TextField','SecureField','Slider'):
            key,current=model.control(i,self.runtime)
            if key is None:self.status.set('Read-only or unsupported binding');return
            from tkinter.simpledialog import askstring,askfloat
            if t=='Toggle':value=not bool(current)
            elif t=='Slider':
                lo,hi=slider_range(fragment);value=askfloat('Simulated slider',l,initialvalue=max(lo,min(hi,float(current))),minvalue=lo,maxvalue=hi)
            else:value=askstring('Simulated input',l,initialvalue=str(current),show='*' if t=='SecureField' else '')
            if value is not None:self.runtime[key]=value;self.draw()
        elif t=='Button':
            updates=model.button(i,self.runtime)
            if updates:self.runtime.update(updates);self.draw()
            else:self.status.set('Unsupported button action; Swift not executed')
        elif t=='NavigationLink':
            self.save();_,symbols=index_project(self.root,mask);screens=[v for v in symbols if v[0]=='screen'];fragment=model.original_fragment(i);kind,name=action(t,l,fragment,mask(fragment),[v[1] for v in screens]);matches=[v for v in screens if v[1]==name]
            if kind=='screen' and len(matches)==1:self.navigate(matches[0][2],matches[0][3])
            else:self.status.set('Unsupported navigation target')
    def switch_tab(self,i,k):
        self.tab_state.setdefault(self.path,{})[self.nodes[i][0]]=k
        self.draw()
    def press_control(self,e,i):
        self.drag=None if self.run else (i,e.x,e.y)
        self.preview_click(i)
    def drop_control(self,e):
        drag=self.drag;self.drag=None
        if self.run or not drag or abs(e.x-drag[1])+abs(e.y-drag[2])<12:return
        hits=self.preview.find_overlapping(self.preview.canvasx(e.x),self.preview.canvasy(e.y),self.preview.canvasx(e.x),self.preview.canvasy(e.y))
        for item in reversed(hits):
            tag=next((t for t in self.preview.gettags(item) if t.startswith('node')),None)
            if tag:
                self.edit_control('move',int(tag[4:]),drag[0]);break
    def edit_control(self,op,target=None,index=None):
        if self.run or self.job:return
        index=self.selected if index is None else index
        if index is None:return
        try: proposed=edit(self.source(),self.nodes,index,op,mask,end_group,target)
        except ValueError as exc:messagebox.showinfo('Visual edit',str(exc));return
        if proposed!=self.source() and self.change(proposed):self.status.set('Visual edit applied. Undo edit restores previous source.')
    def retarget_link(self):
        if self.run or self.job or self.selected is None or not self.root:return
        a,b,t,l=self.nodes[self.selected]
        if t!='NavigationLink':
            messagebox.showinfo('Retarget link','Select a NavigationLink in Design mode.');return
        self.save(); original=self.source(); path=self.path
        _,symbols=index_project(self.root,mask); names=[v[1] for v in symbols if v[0]=='screen']
        win=tk.Toplevel(self.r);win.title('Change navigation destination');win.transient(self.r);win.grab_set()
        ttk.Label(win,text='Choose a destination with a zero-argument initializer.').pack(padx=12,pady=8)
        choice=ttk.Combobox(win,state='readonly',values=sorted(n for n in set(names) if names.count(n)==1));choice.pack(fill='x',padx=12)
        def apply():
            if self.path!=path or self.source()!=original:return win.destroy()
            try: fragment=retarget(original[a:b],choice.get(),names,mask,end_group)
            except ValueError as exc:messagebox.showerror('Navigation',str(exc),parent=win);return
            if not messagebox.askyesno('Review navigation',original[a:b]+'\n\n→\n\n'+fragment,parent=win):return
            if self.change(original[:a]+fragment+original[b:]):win.destroy()
        ttk.Button(win,text='Review and apply',command=apply).pack(pady=10)
    def navigation_map(self):
        if not self.root:return
        self.save(); root=self.root;files,symbols=index_project(root,mask);screens,edges=screen_links(files,symbols,end_group)
        win=tk.Toplevel(self.r);win.title('Screen navigation map • inferred links');win.geometry('900x650')
        ttk.Label(win,text='Inferred static links only; dynamic navigation may be missing. Double-click a screen or link to open source.').pack(fill='x')
        frame=ttk.Frame(win);frame.pack(fill='both',expand=True);c=tk.Canvas(frame,bg='#101722');c.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(frame,orient='vertical',command=c.yview);scroll.pack(side='right',fill='y');c.configure(yscrollcommand=scroll.set)
        positions={}
        for i,(_,name,p,offset,line) in enumerate(screens):positions.setdefault(name,(30+(i%3)*270,30+(i//3)*110))
        for src,dst,kind,p,line in edges:
            if src in positions and dst in positions:
                x,y=positions[src];u,v=positions[dst];c.create_line(x+110,y+30,u+110,v+30,fill='#38bdf8',arrow='last',width=2)
        for _,name,p,offset,line in screens:
            x,y=positions[name];tag='screen'+str(offset)+str(p);c.create_rectangle(x,y,x+220,y+60,fill='#24394e',outline='#56cde5',tags=tag);c.create_text(x+110,y+30,text=name,fill='white',width=210,tags=tag);c.tag_bind(tag,'<Double-1>',lambda e,p=p,line=line:self.jump(p,line) if self.root==root else None)
        c.configure(scrollregion=(0,0,850,max(220,110*((len(screens)+2)//3))))
        tree=ttk.Treeview(win,columns=('from','to','type'),show='headings',height=7);tree.pack(fill='x')
        for col in ('from','to','type'):tree.heading(col,text=col.title())
        for i,(src,dst,kind,p,line) in enumerate(edges):tree.insert('','end',iid=str(i),values=(src,dst,kind))
        tree.bind('<Double-1>',lambda e:self.jump(*edges[int(tree.selection()[0])][3:]) if tree.selection() and self.root==root else None)
    def set_mode(self,run):
        self.tab_state={};self.component_tabs={};self.run=run;self.selected=None;self.backstack=[];self.runtime={};self.active_screen=None
        self.mode_label.set('RUN • simulation, not Swift execution' if run else 'DESIGN • click to select');self.draw()
        if run:
            self.status.set('Preview only: arbitrary Swift functions are not executed.')
            if self.path:
                _,symbols=index_project(self.root,mask); matches=[v for v in symbols if v[0]=='screen' and v[2]==self.path]
                if matches:
                    if not self.ios.screen:self.ios.screen=matches[0][1]
                    self.scope_screen(matches[0][3])
    def scope_screen(self,offset):
        m=mask(self.source());start=m.find('{',offset);end=end_group(m,start) if start>=0 else None
        self.active_screen=(start,end) if end else None;self.preview.yview_moveto(0);self.draw()
    def navigate(self,p,offset):
        self.backstack.append((self.path,self.active_screen));self.jump(p,1);self.scope_screen(offset)
    def preview_back(self):
        if getattr(self,'ios_active',False):
            if self.ios.back():self.draw()
            return
        if not self.run or not self.backstack:return
        p,scope=self.backstack.pop();self.jump(p,1);self.active_screen=scope;self.preview.yview_moveto(0);self.draw()
    def control_state(self,a,b,t):
        source=self.source(); fragment=source[a:b]; scope=self.active_screen
        key=state_key(self.path,scope,a,fragment,t)
        name=binding(fragment,t)
        scoped=source[scope[0]:scope[1]] if scope else source
        value=self.runtime.get(key,initial(scoped,name) if name else None)
        if value is None:
            if t=='Toggle':value=bool(re.search(r'\.constant\s*\(\s*true\s*\)',mask(fragment)))
            elif t=='Slider':value=slider_range(fragment)[0]
            else:value=''
        return key,value
    def preview_click(self,i):
        if not self.run:return self.choose(i)
        if self.job:return
        a,b,t,l=self.nodes[i];s=self.source()[a:b];key=(self.path,a)
        self.save();_,symbols=index_project(self.root,mask)
        screens=[v for v in symbols if v[0]=='screen'];names=[v[1] for v in screens]
        kind,value=action(t,l,s,mask(s),names)
        if kind=='screen':
            matches=[v for v in screens if v[1]==value]
            if len(matches)==1:self.navigate(matches[0][2],matches[0][3]);return
        if kind=='state':
            from tkinter.simpledialog import askstring,askfloat
            key,current=self.control_state(a,b,t)
            if constant(s):
                self.status.set('Constant binding is read-only in preview.');return
            if t=='Toggle':self.runtime[key]=not bool(current)
            elif t in ('TextField','SecureField'):
                v=askstring('Simulated input',l,initialvalue=str(current),show='*' if t=='SecureField' else '')
                if v is not None:self.runtime[key]=v
            elif t=='Slider':
                lo,hi=slider_range(s)
                v=askfloat('Simulated slider',l+f' (preview value {lo:g}–{hi:g})',initialvalue=max(lo,min(hi,current if isinstance(current,(int,float)) else lo)),minvalue=lo,maxvalue=hi)
                if v is not None:self.runtime[key]=v
            else:messagebox.showinfo('Preview','Dynamic picker options are not supported yet.')
            self.draw();return
        if kind=='button':
            scope=self.active_screen; source=self.source(); scoped=source[scope[0]:scope[1]] if scope else source
            updates=simulate(s,scoped,lambda name:self.runtime.get((self.path,scope,name),initial(scoped,name)),end_group)
            if updates is not None:
                for name,val in updates.items():self.runtime[(self.path,scope,name)]=val
                self.status.set('Simulated state update: '+', '.join(updates));self.draw();return
            target=button_destination(mask(s),binding_destinations(self.source(),mask(self.source())),names)
            matches=[v for v in screens if v[1]==target]
            if len(matches)==1:self.navigate(matches[0][2],matches[0][3]);return
            # Only explicitly wired demo actions; never infer execution from a label in imported code.
            if self.demo and value=='openIPA':
                f=filedialog.askopenfilename(filetypes=[('IPA archive','*.ipa'),('All files','*.*')])
                if f:
                    try:
                        with zipfile.ZipFile(f) as z:
                            count=len(z.infolist()); apps=[n for n in z.namelist() if re.fullmatch(r'Payload/[^/]+\.app/Info\.plist',n)]
                        messagebox.showinfo('Demo file inspection',f'{Path(f).name}\n{count} ZIP entries\n{len(apps)} app Info.plist entries\nSimulation only; no Swift code executed.')
                    except (OSError,zipfile.BadZipFile) as e:messagebox.showerror('Demo file inspection',str(e))
                return
            if self.demo and value=='showSettings':
                matches=[v for v in screens if v[1]=='SettingsView']
                if len(matches)==1:self.navigate(matches[0][2],matches[0][3]);return
            messagebox.showinfo('Unsupported Swift action',f'{l} calls: {value}\nThis action has not been executed. Switch to Design to inspect its source.')
        elif kind!='none':messagebox.showinfo('Preview',value or 'Ambiguous destination')
    def open_screen(self):
        if not self.root:return
        self.save();files,symbols=index_project(self.root,mask);screens=[v for v in symbols if v[0]=='screen']
        win=tk.Toplevel(self.r);win.title('Screen navigator');win.geometry('650x420');tree=ttk.Treeview(win,columns=('file',),show='tree headings');tree.heading('#0',text='Screen');tree.heading('file',text='Source file');tree.pack(fill='both',expand=True)
        preferred=None
        if self.selected is not None:
            a,b,t,l=self.nodes[self.selected]
            if t=='NavigationLink':
                candidates=[i for i,v in enumerate(screens) if re.search(r'\b'+re.escape(v[1])+r'\s*\(',mask(self.source()[a:b]))]
                if len(candidates)==1:preferred=candidates[0]
        for i,(_,name,p,offset,line) in enumerate(screens):tree.insert('','end',iid=str(i),text=name,values=(str(p.relative_to(self.root)),))
        def go():
            if tree.selection():
                _,_,p,offset,line=screens[int(tree.selection()[0])];self.jump(p,line);self.scope_screen(offset);win.destroy()
        if preferred is not None:tree.selection_set(str(preferred));tree.see(str(preferred))
        tree.bind('<Double-1>',lambda e:go());ttk.Button(win,text='Open selected screen',command=go).pack(fill='x')
    def properties(self):
        if self.job or self.selected is None:return
        a,b,t,l=self.nodes[self.selected];original=self.source();path=self.path
        win=tk.Toplevel(self.r);win.title('Visual properties: '+t);win.transient(self.r);win.grab_set()
        fragment=original[a:b]
        try: existing=current_properties(fragment,mask,end_group)
        except ValueError as e: win.destroy();messagebox.showerror('Properties',str(e));return
        fields={}; resets={}
        for key,label in [('padding','Padding (0–100)'),('font','Font size (8–48)'),('foreground','Foreground colour'),('background','Background colour'),('frame','Frame width / height (1–600)')]:
            ttk.Label(win,text=label+' — current: '+str(existing.get(key,'not set'))).pack(anchor='w')
            row=ttk.Frame(win);row.pack(fill='x');v=tk.StringVar();fields[key]=v
            if key in ('foreground','background'):
                from style_engine import COLORS
                ttk.Combobox(row,textvariable=v,values=['']+list(COLORS),state='readonly').pack(side='left',fill='x',expand=True)
            else:ttk.Entry(row,textvariable=v).pack(side='left',fill='x',expand=True)
            flag=tk.BooleanVar();resets[key]=flag;ttk.Checkbutton(row,text='Remove',variable=flag).pack(side='right')
        ttk.Label(win,text='Leave blank to retain. Frame: width,height (either may be blank).').pack(anchor='w')
        def apply():
            if self.path!=path or self.source()!=original:win.destroy();return
            changes={}
            for key,v in fields.items():
                value=v.get().strip()
                if resets[key].get():changes[key]=None
                elif value:
                    if key=='frame':
                        parts=value.split(',')
                        if len(parts)!=2:messagebox.showerror('Properties','Enter width,height');return
                        value=tuple(x.strip() for x in parts)
                    changes[key]=value
            try: result=rewrite_properties(fragment,changes,mask,end_group)
            except ValueError as e:messagebox.showerror('Properties',str(e));return
            if result!=fragment and not self.change(original[:a]+result+original[b:]):return
            win.destroy()
        ttk.Button(win,text='Apply to working source',command=apply).pack(fill='x')
    def add_control(self):
        if self.job or self.selected is None:return
        a,b,t,l=self.nodes[self.selected];s=self.source();m=mask(s)
        if t not in ('VStack','HStack','ZStack','List','Form','Section','ScrollView'):messagebox.showinfo('Add control','Select a layout container first.');return
        start=re.match(r'\w+\s*',m[a:]).end()+a
        if m[start]=='(':start=end_group(m,start)
        if start is None:return
        while start<len(m) and m[start].isspace():start+=1
        if start>=len(m) or m[start]!='{':return
        end=end_group(m,start)
        if end is None:return
        from tkinter.simpledialog import askstring
        v=askstring('Add control','Enter SwiftUI expression, e.g. Text("Hello") or Button("Run") { }')
        if v and v.strip():self.change(s[:end-1]+'\n    '+v.strip()+'\n'+s[end-1:])
    def choose(self,i):self.tree.selection_set(str(i));self.tree.see(str(i));self.select()
    def select(self,e=None):
        sel=self.tree.selection();
        if not sel:return
        self.selected=int(sel[0]);a,b,t,l=self.nodes[self.selected];self.editor.tag_remove('selection_node','1.0','end');self.editor.tag_add('selection_node',f'1.0+{a}c',f'1.0+{b}c');self.editor.see(f'1.0+{a}c');self.show(self.source()[a:b]);self.draw()
    def show(self,s):self.info.delete('1.0','end');self.info.insert('1.0',s)
    def change(self,s):
        if not self.path or not approve(self.r,{self.path:(self.source(),s)},self.syntax_guard.get()):return False
        try:
            self.save(); changes={self.path:(self.source(),s)}; recorded=self.apply_changes(changes)
        except Exception as exc:messagebox.showerror('Edit failed',str(exc),parent=self.r);return False
        self.history.append(recorded);self.set_buffer(s);self.refresh();return True
    def feature_review(self):
        if not self.root or self.selected is None or self.job:
            messagebox.showinfo('Feature review','Select a UI element in Design mode first.');return
        self.save(); path=self.path; original=self.source(); a,b,t,l=self.nodes[self.selected]
        files,symbols=index_project(self.root,mask); rows=review(files,symbols,path,a,b,mask(original))
        win=tk.Toplevel(self.r);win.title('Feature review: '+l);win.geometry('900x560');win.transient(self.r);win.grab_set()
        ttk.Label(win,text='Lexical references only: shared or dynamically referenced code may not be detected.').pack(anchor='w')
        tree=ttk.Treeview(win,columns=('kind','name','path','line','other'),show='headings');tree.pack(fill='both',expand=True)
        for c,w in [('kind',80),('name',150),('path',350),('line',60),('other',100)]:tree.heading(c,text=c if c!='other' else 'Outside matches');tree.column(c,width=w)
        for i,(kind,name,p,line,count,hits) in enumerate(rows):tree.insert('','end',iid=str(i),values=(kind,name,str(p.relative_to(self.root)),line,count))
        detail=tk.Text(win,height=10,wrap='word');detail.pack(fill='both',expand=True)
        def show(*_):
            detail.delete('1.0','end');sel=tree.selection()
            if sel:
                for p,line,offset,text in rows[int(sel[0])][-1]:detail.insert('end',f'{p.relative_to(self.root)}:{line}: {text}\n')
        tree.bind('<<TreeviewSelect>>',show)
        def remove_ui():
            if self.path!=path or self.source()!=original:return win.destroy()
            if messagebox.askyesno('Confirm','Remove only the selected UI expression? All declarations are preserved.',parent=win):
                win.destroy();self.change(original[:a]+original[b:])
        def diff():
            import difflib
            proposed=original[:a]+original[b:]
            d=tk.Toplevel(win);d.title('Proposed source changes');d.geometry('850x480'); txt=tk.Text(d,wrap='none');txt.pack(fill='both',expand=True)
            txt.insert('1.0',''.join(difflib.unified_diff(original.splitlines(True),proposed.splitlines(True),fromfile=path.name+' before',tofile=path.name+' after')));txt.configure(state='disabled')
        def cascade(semantic=False):
            index_path=filedialog.askopenfilename(parent=win,filetypes=[("Compiler index JSON","*.json")]) if semantic else None
            if semantic and not index_path:return
            try:
                changes,names=plan_feature(files,path,a,b,mask,end_group)
                check_resources(self.root,[n for _,n in names])
                checked=verify_semantic(self.root,index_path,changes) if semantic else 0
            except ValueError as exc:messagebox.showerror('Feature removal',str(exc),parent=win);return
            d=tk.Toplevel(win);d.title('Review feature and newly unused functions');d.geometry('1000x680');d.transient(win);d.grab_set()
            ttk.Label(d,text=(f'Compiler index checked {checked} removed symbols; coverage limited to indexed build. Build and test afterward.' if semantic else 'Lexical candidates only; shared code is retained when references are found. Build and test afterward.')).pack(anchor='w')
            txt=tk.Text(d,wrap='none');txt.pack(fill='both',expand=True)
            txt.insert('1.0', 'Proposed functions: '+(', '.join(n for _,n in names) or 'none')+'\n\n'+removal.diff(changes));txt.configure(state='disabled')
            def commit(validation=None):
                current,_=index_project(self.root,mask)
                if self.path!=path or self.source()!=original or current!=files:
                    messagebox.showerror('Feature removal','Project changed; reopen review.',parent=d);return
                if not messagebox.askyesno('Confirm','Apply all reviewed changes to the working copy?',parent=d):return
                if not approve(d,changes,self.syntax_guard.get()):return
                try:
                    check_resources(self.root,[n for _,n in names])
                    if semantic:verify_semantic(self.root,index_path,changes)
                    if validation:validation()
                    recorded=self.apply_changes(changes)
                except Exception as exc:messagebox.showerror('Feature removal',str(exc),parent=d);return
                self.history.append(recorded)
                self.set_buffer(changes[path][1]);self.refresh()
                d.destroy();win.destroy();self.status.set('Feature removal applied; Undo edit restores all affected files.')
            ttk.Button(d,text='Strict Swift typecheck then apply',command=lambda:open_check(d,self.root,changes,commit)).pack(fill='x')
            ttk.Button(d,text='Paired Apple SDK builds then apply',command=lambda:open_apple_gate(d,self.root,changes,commit)).pack(fill='x')
            ttk.Button(d,text='Apply reviewed changes',command=commit).pack(fill='x')
            ttk.Button(d,text='Cancel',command=lambda:(d.destroy(),win.grab_set())).pack(fill='x')
            d.protocol('WM_DELETE_WINDOW',lambda:(d.destroy(),win.grab_set()))
        ttk.Button(win,text='Compiler-index checked feature removal',command=lambda:cascade(True)).pack(fill='x')
        ttk.Button(win,text='Review UI + newly unused private functions',command=cascade).pack(fill='x')
        ttk.Button(win,text='Preview source diff',command=diff).pack(fill='x')
        ttk.Button(win,text='Remove UI only (keep all declarations)',command=remove_ui).pack(fill='x')
        ttk.Button(win,text='Close without changes',command=win.destroy).pack(fill='x')
    def remove(self):
        if self.job: self.r.after_cancel(self.job); self.refresh(); return
        if getattr(self,'ios_active',False) and self.ios.selected is not None:return ios_panel.remove_selected(self)
        if self.selected is None:return
        self.feature_review()
    def rename(self):
        if self.job: self.r.after_cancel(self.job); self.refresh(); return
        if self.selected is None:return
        from tkinter.simpledialog import askstring
        a,b,t,l=self.nodes[self.selected];s=self.source();m=re.match(r'\w+\s*\(\s*"([^"\n]*)"',s[a:b]);
        if not m:messagebox.showinfo('Rename','No simple literal label found. Edit source directly.');return
        v=askstring('Rename','New label:',initialvalue=m.group(1));
        if v is not None:self.change(s[:a+m.start(1)]+v.replace('\\','\\\\').replace('"','\\"')+s[a+m.end(1):])
    def unused_screens(self):
        self.unused_review(screens=True)
    def unused_review(self,screens=False):
        if not self.root:return
        self.save(); root=self.root; files,_=index_project(root,mask)
        rows=screen_candidates(files,end_group) if screens else removal.candidates(files,mask,end_group)
        win=tk.Toplevel(self.r);win.title('Unused private screen review' if screens else 'Unused private function review');win.geometry('900x650');win.transient(self.r);win.grab_set()
        ttk.Label(win,text='Potentially unused private top-level views only. Lexical evidence is not compiler proof.' if screens else 'Potentially unused private functions only. Lexical evidence is not compiler proof. Select rows to review.').pack(anchor='w')
        tree=ttk.Treeview(win,columns=('name','file','line'),show='headings',selectmode='extended');tree.pack(fill='both',expand=True)
        for c in ('name','file','line'):tree.heading(c,text=c.title())
        for i,(p,a,b,n) in enumerate(rows):tree.insert('','end',iid=str(i),values=(n,str(p.relative_to(root)),files[p][0].count('\n',0,a)+1))
        detail=tk.Text(win,height=18,wrap='none');detail.pack(fill='both',expand=True)
        def selected():return removal.plan(files,[rows[int(i)] for i in tree.selection()])
        def preview(*_):
            detail.delete('1.0','end');detail.insert('1.0',removal.diff(selected()) or 'No candidates selected.')
        def commit(expected=None):
            changes=selected()
            if expected is not None and changes!=expected:return messagebox.showerror('Removal','Selection changed; validate again.',parent=win)
            if not changes or self.root!=root:return
            current,_=index_project(root,mask)
            if current!=files or (self.path in files and self.source()!=files[self.path][0]):
                messagebox.showerror('Removal','Project changed; reopen review.',parent=win);return
            if not messagebox.askyesno('Confirm removal','Delete selected declarations from working copy? Build and test afterward.',parent=win):return
            if not approve(win,changes,self.syntax_guard.get()):return
            try:recorded=self.apply_changes(changes)
            except Exception as exc:messagebox.showerror('Removal',str(exc),parent=win);return
            self.history.append(recorded)
            if self.path in changes:
                self.set_buffer(changes[self.path][1]);self.refresh()
            win.destroy();self.status.set('Reviewed removal applied; Undo edit restores all affected files.')
        def strict_check():
            changes=selected()
            if changes:open_check(win,root,changes,lambda:commit(changes))
        tree.bind('<<TreeviewSelect>>',preview)
        ttk.Button(win,text='Strict Swift typecheck then apply',command=lambda:strict_check()).pack(fill='x')
        ttk.Button(win,text='Apply selected removals',command=commit).pack(fill='x')
        ttk.Button(win,text='Cancel',command=win.destroy).pack(fill='x')
    def undo(self):
        if not self.history:return
        try:self.save()
        except Exception as exc:messagebox.showerror('Undo',str(exc),parent=self.r);return
        entry=self.history[-1]
        if isinstance(entry,dict):
            try:self.apply_changes({p:(normalized(new),normalized(old)) for p,(old,new) in entry.items()},exact={p:(new,old) for p,(old,new) in entry.items()})
            except Exception as exc:messagebox.showerror('Undo',str(exc));return
            self.history.pop()
            if self.path in entry:
                self.set_buffer(normalized(entry[self.path][0]));self.refresh()
            self.status.set('Restored reviewed multi-file edit');return
        messagebox.showerror('Undo','Unrecognized undo entry; no source changed.',parent=self.r)
    def export(self):
        if not self.root:return
        self.save();f=filedialog.asksaveasfilename(defaultextension='.zip',filetypes=[('ZIP','*.zip')]);
        if f:
            try:
                dest=Path(f).resolve()
                if self.store:self.store.check_export(self.root,dest)
                if dest.is_relative_to(self.root.resolve()):raise ValueError('Export outside working copy')
                fd,name=tempfile.mkstemp(prefix='.vxs-export-',suffix='.zip',dir=dest.parent);os.close(fd)
                try:
                    with zipfile.ZipFile(name,'w',zipfile.ZIP_DEFLATED) as z:
                        for p in self.root.rglob('*'):
                            if link_like(p) or p.resolve()!=p or not p.is_relative_to(self.root):raise ValueError('Unsafe link in working copy: '+str(p.relative_to(self.root)))
                            if p.is_file():z.write(p,p.relative_to(self.root))
                    with zipfile.ZipFile(name) as z:
                        if z.testzip() is not None:raise ValueError('Export archive integrity failed')
                    os.replace(name,dest)
                finally:Path(name).unlink(missing_ok=True)
                self.status.set('Exported '+f)
            except Exception as exc:messagebox.showerror('Export',str(exc),parent=self.r)
    def refs(self):
        if not self.root:return
        from tkinter.simpledialog import askstring
        q=askstring('References','Identifier to find:');
        if not q:return
        self.save();rows=[]
        for p in self.root.rglob('*.swift'):
            for i,l in enumerate(p.read_text(encoding='utf-8',errors='replace').splitlines(),1):
                if re.search(r'\b'+re.escape(q)+r'\b',l):rows.append(f'{p.relative_to(self.root)}:{i}: {l.strip()}')
        self.show('\n'.join(rows) or 'No textual matches. Not proof of unused code.')
    def functions(self):
        if not self.root:return
        self.save();rows=[]
        for p in self.root.rglob('*.swift'):
            s=mask(p.read_text(encoding='utf-8',errors='replace'))
            for m in re.finditer(r'\b(?:func|class|struct|enum|protocol)\s+(\w+)',s):rows.append(f'{p.relative_to(self.root)}:{s.count(chr(10),0,m.start())+1}  {m.group()}')
        self.show('\n'.join(rows))
    def jump(self,p,line):
        item=next((i for i,v in self.mapping.items() if v==p),None)
        if item:
            self.files.selection_set(item);self.files.see(item);self.load()
            self.editor.mark_set('insert',f'{line}.0');self.editor.see(f'{line}.0');self.editor.focus_set()
    def analysis(self):
        if not self.root:return
        self.save(); project_root=self.root; files,symbols=index_project(project_root,mask)
        win=tk.Toplevel(self.r);win.title('Project analysis • lexical index');win.geometry('1000x650');win.transient(self.r)
        query=tk.StringVar(); ttk.Label(win,text=f'{len(files)} Swift files | {sum(x[0]=="screen" for x in symbols)} screen candidates | {len(symbols)} declarations').pack(anchor='w')
        ttk.Label(win,text='Filter declarations by name, kind or path. Double-click to open source.').pack(anchor='w')
        ttk.Entry(win,textvariable=query).pack(fill='x')
        panes=ttk.Panedwindow(win,orient='vertical');panes.pack(fill='both',expand=True)
        tree=ttk.Treeview(panes,columns=('kind','name','file','line','matches'),show='headings');panes.add(tree,weight=3)
        for c,w in [('kind',90),('name',160),('file',350),('line',55),('matches',80)]:tree.heading(c,text=c.title());tree.column(c,width=w)
        refs=ttk.Treeview(panes,columns=('file','line','source'),show='headings');panes.add(refs,weight=2)
        for c,w in [('file',250),('line',55),('source',520)]:refs.heading(c,text=c.title());refs.column(c,width=w)
        hits={}; cache={}
        from collections import Counter
        counts=Counter(token for _,m in files.values() for token in re.findall(r"\b\w+\b",m))
        def fill(*_):
            tree.delete(*tree.get_children());refs.delete(*refs.get_children());q=query.get().casefold()
            for i,(kind,name,p,offset,line) in enumerate(symbols):
                if q not in f'{kind} {name} {p.relative_to(project_root)}'.casefold():continue
                tree.insert('','end',iid=str(i),values=(kind,name,str(p.relative_to(project_root)),line,counts[name]))
        def showrefs(*_):
            refs.delete(*refs.get_children());hits.clear();sel=tree.selection()
            if not sel:return
            kind,name,p,offset,line=symbols[int(sel[0])]
            if name not in cache:cache[name]=references(files,name)
            for i,(rp,rl,ro,rs) in enumerate(cache[name]):
                hits[str(i)]=(rp,rl);refs.insert('','end',iid=str(i),values=(str(rp.relative_to(project_root)),rl,rs))
        def go(*_):
            if tree.selection():
                _,_,p,_,line=symbols[int(tree.selection()[0])];self.jump(p,line)
        tree.bind('<<TreeviewSelect>>',showrefs);tree.bind('<Double-1>',go)
        refs.bind('<Double-1>',lambda e:self.jump(*hits[refs.selection()[0]]) if refs.selection() else None)
        query.trace_add('write',fill);fill()
        ttk.Label(win,text='Matches are lexical, not compiler-resolved. A single match does not prove a declaration is unused. Reopen analysis after edits.').pack(anchor='w')
    def build_setup(self):
        if not self.root:return
        try:
            self.save(); target=self.root/'.github'/'workflows'/'visual-xcode-build.yml'
            sim=target.parent/'visual-xcode-simulator.yml';index=target.parent/'visual-xcode-index.yml'
            helper=self.root/'.github'/'visual-xcode'/'remote_index.py';signed=target.parent/'visual-xcode-signed.yml'
            for p in (target,sim,index,helper,signed):
                if p.resolve()!=p or not p.is_relative_to(self.root):raise ValueError('Unsafe workflow destination: '+str(p))
            if target.exists() and not messagebox.askyesno('Build setup','Replace existing visual-xcode-build.yml in working copy?'):return
            def put(p,data):
                p.parent.mkdir(parents=True,exist_ok=True);atomic_write(p,data)
            put(target,WORKFLOW.encode('utf-8'))
            if not sim.exists() or messagebox.askyesno('Simulator workflow','Replace existing visual-xcode-simulator.yml?'):
                put(sim,Path(__file__).with_name('simulator_workflow.yml').read_bytes())
            if not index.exists() or messagebox.askyesno('Semantic index workflow','Replace existing visual-xcode-index.yml and index exporter?'):
                put(index,Path(__file__).with_name('remote_index_workflow.yml').read_bytes())
                put(helper,Path(__file__).with_name('remote_index.py').read_bytes())
            if messagebox.askyesno('Optional signed build','Add or replace the optional signed IPA workflow? Requires an Apple Distribution certificate and an ad hoc profile in GitHub environment secrets.'):
                put(signed,Path(__file__).with_name('signed_workflow.yml').read_bytes())
        except Exception as exc:messagebox.showerror('Build setup',str(exc),parent=self.r);return
        self.files.delete(*self.files.get_children());self.mapping={};self.populate_files(self.root,'')
        messagebox.showinfo('GitHub build setup','Workflow added to working copy. Export ZIP, push its contents to GitHub, then open Actions > Visual Xcode Studio build > Run workflow. Enter the relative project/workspace path and shared scheme. This builds an unsigned app and uploads build products and logs. Use GitHub Actions in this application to dispatch, list, view logs and download artifacts via gh. Use Publish snapshot in GitHub Actions to upload to a new branch. Optional signed build uses the separate signing workflow and GitHub environment secrets.')

def main():
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--self-test',metavar='REPORT');args=parser.parse_args()
    if args.self_test:
        from desktop_selftest import run_selftest
        return run_selftest(Path(args.self_test))
    ui_theme.prepare_platform();r=tk.Tk();store=WorkspaceStore()
    try:
        store.acquire();Studio(r,store);r.mainloop()
    except Exception as exc:
        messagebox.showerror('Visual Xcode Studio',str(exc));r.destroy();return 1
    finally:store.close()
    return 0

if __name__=='__main__':
    raise SystemExit(main())
