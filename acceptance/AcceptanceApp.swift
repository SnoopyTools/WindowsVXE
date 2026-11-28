import SwiftUI
import UIKit

@main
struct AcceptanceApp: App {
    var body: some Scene {
        WindowGroup { AcceptanceView() }
    }
}

struct AcceptanceView: View {
    @State private var count = 0
    var body: some View {
        VStack {
            Text("Visual Xcode Studio acceptance")
            Text("Count: \(count)")
            Button("Increment") { count += 1 }
            Button("Optional feature") { optionalFeature() }
            UIKitLabel()
        }
    }

    private func optionalFeature() { print("Optional feature selected") }
}

struct UIKitLabel: UIViewRepresentable {
    func makeUIView(context: Context) -> UILabel {
        let label = UILabel()
        label.text = "UIKit bridge"
        return label
    }
    func updateUIView(_ uiView: UILabel, context: Context) { }
}
