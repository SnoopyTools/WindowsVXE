import SwiftUI
struct ConditionalView: View {
    @State private var enabled = true
    var body: some View {
        VStack {
            Toggle("Enable analysis", isOn: $enabled)
            if enabled {
                Text("Analysis enabled")
                Button("Analyse") { }
            } else {
                Text("Analysis disabled")
            }
            if !enabled {
                Text("Enable analysis to continue")
            }
        }
    }
}
