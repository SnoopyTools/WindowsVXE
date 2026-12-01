import SwiftUI

struct TodoItem: Identifiable, Equatable {
    let id = UUID()
    var title: String
    var done: Bool = false
}

enum Filter: String, CaseIterable {
    case all = "All", open = "Open", done = "Done"
    var label: String {
        switch self {
        case .all: return "Everything"
        case .open: return "To do"
        case .done: return "Finished"
        }
    }
}

final class TodoStore: ObservableObject {
    @Published var items: [TodoItem] = [TodoItem(title: "Milk"), TodoItem(title: "Eggs", done: true)]
    @Published var filter: Filter = .all
    @Published var message = ""

    var visible: [TodoItem] {
        switch filter {
        case .all: return items
        case .open: return items.filter { !$0.done }
        case .done: return items.filter { $0.done }
        }
    }

    var remaining: Int { items.filter { !$0.done }.count }

    func add(_ title: String) {
        guard !title.isEmpty else { message = "Empty"; return }
        items.append(TodoItem(title: title))
        log("added \(title)")
    }

    func toggle(_ item: TodoItem) {
        if let i = items.firstIndex(where: { $0.id == item.id }) {
            items[i].done.toggle()
        }
    }

    func clearDone() {
        items.removeAll { $0.done }
        for item in items where item.title.hasPrefix("M") {
            print("left:", item.title)
        }
    }

    private func log(_ s: String) {
        print("log:", s)
        message = s
    }

    func sync() async {
        let (data, _) = try! await URLSession.shared.data(from: URL(string: "https://x")!)
        message = "synced"
    }
}

struct ContentView: View {
    @StateObject private var store = TodoStore()
    @State private var draft = "Bread"
    @State private var count = 0

    var body: some View {
        NavigationStack {
            List {
                Text("Left: \(store.remaining)")
                Text(store.filter.label)
                ForEach(store.visible) { item in
                    Row(item: item) { store.toggle(item) }
                }
                Button("Add") { store.add(draft); count += 1 }
                Button("Clear") { store.clearDone() }
                Button("Filter") { store.filter = store.filter == .all ? .open : .all }
                Button("Sync") { Task { await store.sync() } }
                Button("Switch") {
                    switch count {
                    case 0: count = 10
                    case 1...5: count = 20
                    default: count = 0
                    }
                }
            }
            .onAppear { print("appeared", store.items.count) }
        }
    }
}

struct Row: View {
    let item: TodoItem
    var onTap: () -> Void
    var body: some View {
        Button(item.title + (item.done ? " ✓" : "")) { onTap() }
    }
}
