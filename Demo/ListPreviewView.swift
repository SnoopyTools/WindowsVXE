import SwiftUI
struct ListPreviewView: View {
    var body: some View {
        VStack {
            Text("IPA Sections")
            List {
                ForEach(["Mach-O", "Symbols", "Strings"], id: \.self) { item in
                    Text(item)
                }
                ForEach(0..<4) { index in
                    Text("Section \(index)")
                }
            }
        }
    }
}
