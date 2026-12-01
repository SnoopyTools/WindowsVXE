import SwiftUI

struct Counter {
    var value = 0
    mutating func bump(by n: Int = 1) { value += n }
}

final class Settings: ObservableObject {
    @Published var volume = 5
    @Published var history: [String: Int] = [:]
    func record(_ name: String) { history[name, default: 0] += 1 }
}

struct DetailView: View {
    @EnvironmentObject var settings: Settings
    @State private var counter = Counter()
    @State private var loaded = false
    @State private var log: [String] = []
    @AppStorage("launches") private var launches = 0
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        VStack {
            Text("Value \(counter.value)")
            Text("Volume \(settings.volume)")
            Button("Bump") { counter.bump(by: 2) }
            Button("Louder") {
                settings.volume = min(settings.volume + 3, 10)
                settings.record("louder")
            }
            Button("Loop") {
                var total = 0
                for i in 1...4 where i % 2 == 0 { total += i }
                log.append("total \(total)")
                UserDefaults.standard.set(total, forKey: "total")
                launches = UserDefaults.standard.integer(forKey: "total")
            }
            Button("Close") { dismiss() }
        }
        .task { loaded = true; print("loaded detail") }
    }
}
