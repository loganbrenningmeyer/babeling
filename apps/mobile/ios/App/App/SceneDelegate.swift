import WebKit
import AuthenticationServices
import UIKit
import Capacitor

class SceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options connectionOptions: UIScene.ConnectionOptions) {
        guard let windowScene = scene as? UIWindowScene else { return }

        window = UIWindow(windowScene: windowScene)
        window?.rootViewController = ReaderViewController()
        window?.makeKeyAndVisible()

        SceneDelegateProxy.shared.scene(scene, willConnectTo: session, options: connectionOptions)
    }

    func scene(_ scene: UIScene, openURLContexts URLContexts: Set<UIOpenURLContext>) {
        SceneDelegateProxy.shared.scene(scene, openURLContexts: URLContexts)
    }

    func scene(_ scene: UIScene, continue userActivity: NSUserActivity) {
        SceneDelegateProxy.shared.scene(scene, continue: userActivity)
    }
}

final class ReaderViewController: CAPBridgeViewController {
    override func instanceDescriptor() -> InstanceDescriptor {
        let descriptor = super.instanceDescriptor()
        #if DEBUG
        if let beta = httpsOrigin(setting: "BABELING_BETA_HOST") {
            descriptor.serverURL = beta
        } else if let host = Bundle.main.object(forInfoDictionaryKey: "BABELING_HOST") as? String,
                  host == "localhost" || host.hasSuffix(".local") {
            descriptor.serverURL = "http://\(host):3000/"
        }
        // Keep the development Clerk handshake in the same cookie store.
        if descriptor.serverURL?.hasPrefix("http://") == true, let clerk = Bundle.main.object(forInfoDictionaryKey: "BABELING_CLERK_HOST") as? String,
           clerk.hasSuffix(".clerk.accounts.dev") {
            descriptor.allowedNavigationHostnames = [clerk]
        }
        #else
        if let release = httpsOrigin(setting: "BABELING_RELEASE_HOST") {
            descriptor.serverURL = release
        }
        #endif
        if descriptor.serverURL == "https://www.babeling.app/" {
            descriptor.allowedNavigationHostnames = ["clerk.babeling.app"]
        }
        return descriptor
    }

    private func httpsOrigin(setting: String) -> String? {
        guard let host = Bundle.main.object(forInfoDictionaryKey: setting) as? String,
              host.contains("."), host.range(of: #"^[a-zA-Z0-9.-]+$"#, options: .regularExpression) != nil
        else { return nil }
        return "https://\(host)/"
    }

    override func viewSafeAreaInsetsDidChange() {
        super.viewSafeAreaInsetsDidChange()
        // Match CSS viewport units to the space left by the system bars.
        if #available(iOS 15.5, *), let webView {
            let insets = webView.safeAreaInsets
            webView.setMinimumViewportInset(insets, maximumViewportInset: insets)
        }
    }

    override func capacitorDidLoad() {
        super.capacitorDidLoad()
        guard let webView, let server = bridge?.config.serverURL else { return }
        let controls = AppControls(controller: self, origin: server)
        webView.configuration.userContentController.add(controls, name: "babeling")
        controls.setSurface("paper")
        webView.allowsLinkPreview = false
        webView.scrollView.keyboardDismissMode = .onDrag
    }

    override func viewDidLoad() {
        super.viewDidLoad()
        webView?.allowsBackForwardNavigationGestures = true
        // Run only on the bundled connection screen. The server URL comes from build settings.
        if let server = bridge?.config.serverURL, ["http", "https"].contains(server.scheme) {
            let script = "if (location.protocol === 'capacitor:') { document.querySelector('a').href = '\(server.absoluteString)'; document.body.dataset.remote = '\(server.scheme ?? "")' }"
            webView?.configuration.userContentController.addUserScript(
                WKUserScript(source: script, injectionTime: .atDocumentEnd, forMainFrameOnly: true)
            )
        }
    }
}

// Keep system feedback and the margins around the web view in sync with the app.
// The Clerk handshake is allowed to navigate, but cannot call these controls.
private final class AppControls: NSObject, WKScriptMessageHandler, ASWebAuthenticationPresentationContextProviding {
    private var session: ASWebAuthenticationSession?

    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        controller?.view.window ?? ASPresentationAnchor()
    }

    private func authenticate(_ challenge: String) {
        guard session == nil, origin.absoluteString == "https://www.babeling.app/",
              challenge.range(of: #"^[a-f0-9]{64}$"#, options: .regularExpression) != nil,
              let url = URL(string: "https://www.babeling.app/iphone-login?challenge=" + challenge)
        else { return }
        let scheme = "com.babeling.reader.dev"
        let browser = ASWebAuthenticationSession(url: url, callbackURLScheme: scheme) { [weak self] callback, error in
            DispatchQueue.main.async {
                guard let self else { return }
                self.session = nil
                var result = error == nil ? "error" : "cancel"
                if let callback, callback.scheme == scheme, callback.host == "finish",
                   callback.path == "/" + challenge, let code = callback.fragment, code.count < 8192 {
                    result = code
                }
                self.finish(result)
            }
        }
        browser.presentationContextProvider = self
        browser.prefersEphemeralWebBrowserSession = true
        session = browser
        if !browser.start() { session = nil; finish("error") }
    }

    private func finish(_ result: String) {
        controller?.webView?.callAsyncJavaScript("""
            if (location.origin === 'https://www.babeling.app')
                window.dispatchEvent(new CustomEvent('babeling-login', {detail: result}))
            """, arguments: ["result": result], in: nil, in: .page, completionHandler: nil)
    }

    private weak var controller: ReaderViewController?
    private let origin: URL
    private let selection = UISelectionFeedbackGenerator()

    init(controller: ReaderViewController, origin: URL) {
        self.controller = controller
        self.origin = origin
    }

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        let source = message.frameInfo.securityOrigin
        guard message.frameInfo.isMainFrame, source.host.lowercased() == origin.host?.lowercased(),
              source.protocol == origin.scheme, source.port == (origin.port ?? 0),
              let action = message.body as? String else { return }
        if action.hasPrefix("login:") {
            authenticate(String(action.dropFirst(6)))
        } else if action == "select" {
            selection.selectionChanged()
        } else {
            setSurface(action)
        }
    }

    func setSurface(_ surface: String) {
        guard let controller, let webView = controller.webView else { return }
        let color: UIColor
        switch surface {
        case "paper": color = UIColor(red: 247/255, green: 245/255, blue: 241/255, alpha: 1)
        case "white": color = .white
        case "dark": color = UIColor(red: 15/255, green: 17/255, blue: 19/255, alpha: 1)
        default: return
        }
        controller.setStatusBarStyle(surface == "dark" ? .lightContent : .darkContent)
        webView.backgroundColor = color
        webView.scrollView.backgroundColor = color
        webView.underPageBackgroundColor = color
    }
}
