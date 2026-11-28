import SwiftUI
struct ContentView: View {
    var body: some View {
        VStack {
            Text("IPA Inspector")
            Button("Open IPA") { openIPA() }
            NavigationLink("Disassembly") { DisassemblyView() }
            Button("Settings") { showSettings() }
        }
    }
    func openIPA() {}
    func showDisassembly() {}
    func showSettings() {}
}
