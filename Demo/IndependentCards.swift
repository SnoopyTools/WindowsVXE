import SwiftUI

struct IndependentCard: View {
    let title: String
    @State private var expanded = false
    var body: some View {
        VStack {
            Text(title)
            Toggle("Show rows", isOn: $expanded)
            Button("Flip") { expanded.toggle() }
            if expanded {
                ForEach(0..<3) { index in
                    Text("Row \(index)")
                }
            }
        }
    }
}

struct IndependentCards: View {
    var body: some View {
        VStack {
            IndependentCard(title: "First")
            IndependentCard(title: "Second")
        }
    }
}
