import SwiftUI
struct ButtonStateView: View {
    @State private var enabled = false
    @State private var count: Double = 0
    var body: some View {
        VStack {
            Button("Toggle analysis") { enabled.toggle() }
            Toggle("Analysis enabled", isOn: $enabled)
            if enabled { Text("Analysis is enabled") }
            else { Text("Analysis is disabled") }
            Button("Increase count") { count += 1 }
            Slider(value: $count, in: 0...10)
        }
    }
}
