import UIKit

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    private var callCoordinator: NESSCallCoordinator?

    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
    ) -> Bool {
        let root = NESSMainViewController()
        let window = UIWindow(frame: UIScreen.main.bounds)
        window.rootViewController = root
        window.backgroundColor = UIColor(red: 8.0 / 255.0, green: 11.0 / 255.0, blue: 16.0 / 255.0, alpha: 1)
        self.window = window
        window.makeKeyAndVisible()

        let coordinator = NESSCallCoordinator.shared
        coordinator.onWebAction = { [weak root] action, callID, eventID, expiresAt in
            DispatchQueue.main.async {
                root?.handleNativeCallAction(action, callID: callID, eventID: eventID, expiresAt: expiresAt)
            }
        }
        callCoordinator = coordinator
        coordinator.start()
        return true
    }
}
