import SwiftUI
struct TabsView: View {
    var body: some View {
        TabView {
            VStack { Text("Overview"); Text("IPA information") }
                .tabItem { Label("Home", systemImage: "house") }
            VStack { Text("Settings"); Toggle("Dark mode", isOn: .constant(true)) }
                .tabItem { Label("Settings", systemImage: "gear") }
        }
    }
}
