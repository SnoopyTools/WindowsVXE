import SwiftUI
struct SettingsView: View {
    @State private var dark = true
    @State private var query = ""
    var body: some View {
        Form {
            Text("Preview settings")
            Toggle("Dark appearance", isOn: $dark)
            TextField("Filter", text: $query)
        }
    }
}
