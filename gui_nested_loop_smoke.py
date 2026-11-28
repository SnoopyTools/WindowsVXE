import tkinter as tk
from studio import Studio

def main():
    r=tk.Tk()
    try:
        s=Studio(r);s.ios_enabled.set(False);s.open_demo();p=s.root/'GeneratedParent.swift';child=s.root/'GeneratedCard.swift'
        source='struct GeneratedParent: View { var body: some View { VStack { GeneratedCard() GeneratedCard() } } }'
        child_source='struct GeneratedCard: View {\n @State var selected = 0\n var body: some View { VStack { Text("Card") ForEach(0..<2) { i in VStack { ForEach(0..<2) { j in Button("Select") { selected = i * 10 + j } } } } } }\n}'
        p.write_text(source);child.write_text(child_source);s.files.delete(*s.files.get_children());s.mapping={};s.populate_files(s.root,'');s.jump(p,1);s.component_mode.set(True);s.set_mode(True);r.update()
        m=s.component_model
        buttons=[item for item in s.preview.find_all() if s.preview.type(item)=='text' and s.preview.itemcget(item,'text')=='Select']
        assert len(buttons)==8,buttons
        item=buttons[3];x,y=s.preview.coords(item);s.preview.event_generate('<Motion>',x=int(x),y=int(y));r.update();s.preview.event_generate('<Button-1>',x=int(x),y=int(y));r.update()
        keys=[m.key(k) for k in m.local_states];assert len(keys)==2
        assert [s.runtime.get(k,0) for k in keys]==[11.0,0],s.runtime
        assert p.read_text()==source and child.read_text()==child_source
        print('Nested expanded row physical canvas event passed')
    finally:r.destroy()
if __name__=='__main__':main()
