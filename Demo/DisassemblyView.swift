import SwiftUI
struct DisassemblyView: View {
    var body: some View {
        VStack {
            Text("ARM64 Disassembly")
            Button("Analyse binary") { analyseBinary() }
        }
    }
    func analyseBinary() { print("Demo") }
}
