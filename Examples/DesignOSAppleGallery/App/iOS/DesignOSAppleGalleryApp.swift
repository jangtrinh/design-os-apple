import SwiftUI

@main
struct DesignOSAppleGalleryApp: App {
  /// macOS applies the `-AppleInterfaceStyle Dark` launch argument by itself; iOS ignores it.
  private static let launchColorScheme: ColorScheme? = {
    let arguments = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
    switch arguments["AppleInterfaceStyle"] as? String {
    case "Dark": return .dark
    case "Light": return .light
    default: return nil
    }
  }()

  var body: some Scene {
    WindowGroup {
      if let colorScheme = Self.launchColorScheme {
        host.preferredColorScheme(colorScheme)
      } else {
        host
      }
    }
  }

  private var host: some View {
    DogfoodStoryHost { initialStorySelection in
      GalleryRootView(initialStorySelection: initialStorySelection)
    }
  }
}
