import SwiftUI

@main
struct InteractiveApp: App {
    var body: some Scene {
        WindowGroup { RootTabs() }
    }
}

struct RootTabs: View {
    var body: some View {
        TabView {
            HomeScreen()
                .tabItem { Label("Home", systemImage: "house") }
            SettingsScreen()
                .tabItem { Label("Settings", systemImage: "gear") }
        }
    }
}

struct HomeScreen: View {
    @State private var showSheet = false
    @State private var confirm = false
    @State private var count = 0
    let fruits = ["Apple", "Banana", "Cherry"]

    var body: some View {
        NavigationStack {
            List {
                Section("Fruit") {
                    ForEach(fruits, id: \.self) { fruit in
                        NavigationLink(fruit, destination: DetailScreen(name: fruit))
                    }
                }
                Section {
                    Button("Tapped \(count) times") { count += 1 }
                    Button("Show sheet") { showSheet = true }
                    Button("Delete everything", role: .destructive) { confirm = true }
                }
            }
            .navigationTitle("Home")
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showSheet.toggle() } label: { Image(systemName: "plus") }
                }
            }
            .sheet(isPresented: $showSheet) {
                SheetContent()
            }
            .alert("Delete everything?", isPresented: $confirm) {
                Button("Cancel", role: .cancel) {}
                Button("Delete", role: .destructive) { count = 0 }
            }
        }
    }
}

struct DetailScreen: View {
    let name: String
    var body: some View {
        VStack(spacing: 12) {
            Text(name).font(.largeTitle)
            Text("Details for \(name)").foregroundStyle(.secondary)
        }
        .navigationTitle(name)
    }
}

struct SheetContent: View {
    @Environment(\.dismiss) private var dismiss
    var body: some View {
        VStack {
            Text("Hello from the sheet")
            Button("Close") { dismiss() }
        }
    }
}

struct SettingsScreen: View {
    @State private var notifications = true
    @State private var volume = 5
    @State private var name = ""
    @State private var theme = "System"
    var body: some View {
        NavigationStack {
            Form {
                Toggle("Notifications", isOn: $notifications)
                if notifications {
                    Text("You will be notified")
                }
                Stepper("Volume \(volume)", value: $volume)
                TextField("Your name", text: $name)
                Picker("Theme", selection: $theme) {
                    Text("System").tag("System")
                    Text("Light").tag("Light")
                    Text("Dark").tag("Dark")
                }
            }
            .navigationTitle("Settings")
        }
    }
}
