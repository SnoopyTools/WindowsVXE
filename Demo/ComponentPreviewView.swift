import SwiftUI

struct PreviewCard: View {
    let title: String
    var size: CGFloat = 22
    @Binding var enabled: Bool
    var body: some View {
        VStack(spacing: 12) {
            Text(title).font(.system(size: size))
            Toggle("Enabled", isOn: $enabled)
            if enabled { Text("Active") } else { Text("Inactive") }
            Button("Flip") { enabled.toggle() }
        }.padding(16).background(.blue)
    }
}

struct ComponentPreviewView: View {
    @State private var enabled = true
    var body: some View {
        VStack {
            PreviewCard(title: "First card", enabled: $enabled)
            PreviewCard(title: "Second card", size: 30, enabled: .constant(false))
        }
    }
}
