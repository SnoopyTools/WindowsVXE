"""Exercise calculated labels and branch changes in the actual Tk editor."""
import tkinter as tk
from studio import Studio

def main():
    r=tk.Tk()
    try:
        s=Studio(r);s.ios_enabled.set(False);s.open_demo();p=s.root/'DynamicSmoke.swift'
        source='''import SwiftUI
struct DynamicSmoke: View {
 @State var count = 1
 var body: some View {
 VStack {
 Text("Total: \\(count * 2)")
 Button("Advance") { count = count + 2 }
 if count >= 5 { Text("Many") } else if count >= 3 { Text("Ready") } else { Text("Waiting") }
 ForEach(0..<count) { i in HStack { Text("Row \\(i + 1)") if i == 2 { Text("Item 2") } else { Text("Other") } } }
 }
 }
}
'''
        p.write_text(source,encoding='utf-8');s.files.delete(*s.files.get_children());s.mapping={};s.populate_files(s.root,'');s.jump(p,1);s.set_mode(True);r.update()
        def labels():return [s.preview.itemcget(i,'text') for i in s.preview.find_all() if s.preview.type(i)=='text']
        assert 'Total: 2' in labels() and 'Waiting' in labels() and 'Row 1' in labels() and 'Row 2' not in labels() and 'Item 2' not in labels() and labels().count('Other')==1,labels()
        i=next(i for i,n in enumerate(s.nodes) if n[3]=='Advance');s.preview_click(i);r.update()
        assert 'Total: 6' in labels() and 'Ready' in labels() and 'Waiting' not in labels() and 'Row 3' in labels() and 'Item 2' in labels() and labels().count('Other')==2,labels()
        assert p.read_text(encoding='utf-8')==source
        print('Conditional row GUI smoke passed')
    finally:r.destroy()
if __name__=='__main__':main()
