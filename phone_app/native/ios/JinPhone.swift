import CryptoKit
import UIKit
import UniformTypeIdentifiers
import WebKit

@main
final class AppDelegate: UIResponder, UIApplicationDelegate {
    func application(
        _ application: UIApplication,
        configurationForConnecting session: UISceneSession,
        options: UIScene.ConnectionOptions
    ) -> UISceneConfiguration {
        let config = UISceneConfiguration(name: nil, sessionRole: session.role)
        config.delegateClass = JinPhoneSceneDelegate.self
        return config
    }
}

final class JinPhoneSceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?

    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options: UIScene.ConnectionOptions) {
        guard let windowScene = scene as? UIWindowScene else { return }
        let window = UIWindow(windowScene: windowScene)
        window.rootViewController = JinPhoneController()
        window.makeKeyAndVisible()
        self.window = window
    }
}

private struct AppConfig: Decodable {
    let url: URL
    let sha256: String
    let links: [String: URL]?
}

private struct AppError: LocalizedError {
    let errorDescription: String?
    init(_ text: String) { errorDescription = text }
}

final class JinPhoneController: UIViewController, WKScriptMessageHandler, WKNavigationDelegate, UIDocumentPickerDelegate {
    // All inference, file writes, and checksum work use one worker.
    private let worker = DispatchQueue(label: "org.jinquran.phone.worker", qos: .userInitiated)
    private let fm = FileManager.default
    private var web: WKWebView!
    private var index: URL!
    private var config: AppConfig!
    private var model: URL!
    private var chats: URL!
    private var reader: URL!
    private var importing = false
    private var importError: String?

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(red: 5 / 255, green: 8 / 255, blue: 16 / 255, alpha: 1)
        overrideUserInterfaceStyle = .dark
        do {
            try openApp()
        } catch {
            let label = UILabel()
            label.text = error.localizedDescription
            label.numberOfLines = 0
            label.textAlignment = .center
            label.frame = view.bounds.insetBy(dx: 20, dy: 20)
            label.autoresizingMask = [.flexibleWidth, .flexibleHeight]
            view.addSubview(label)
        }
    }

    private func openApp() throws {
        guard let assets = Bundle.main.resourceURL?.appendingPathComponent("Assets", isDirectory: true) else {
            throw AppError("App resources are missing.")
        }
        index = assets.appendingPathComponent("index.html")
        config = try JSONDecoder().decode(AppConfig.self, from: Data(contentsOf: assets.appendingPathComponent("config.json")))
        let support = try fm.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        var models = support.appendingPathComponent("Models", isDirectory: true)
        try fm.createDirectory(at: models, withIntermediateDirectories: true)
        var resource = URLResourceValues()
        resource.isExcludedFromBackup = true
        try models.setResourceValues(resource)
        model = models.appendingPathComponent("jin-phone-model.gguf")
        chats = support.appendingPathComponent("chats.json")
        reader = support.appendingPathComponent("reader-state.json")

        let configuration = WKWebViewConfiguration()
        configuration.userContentController.add(self, name: "jin")
        let browser = WKWebView(frame: .zero, configuration: configuration)
        browser.navigationDelegate = self
        browser.isOpaque = false
        browser.backgroundColor = view.backgroundColor
        browser.scrollView.contentInsetAdjustmentBehavior = .never
        browser.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(browser)
        let safe = view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            browser.topAnchor.constraint(equalTo: safe.topAnchor),
            browser.leadingAnchor.constraint(equalTo: safe.leadingAnchor),
            browser.trailingAnchor.constraint(equalTo: safe.trailingAnchor),
            browser.bottomAnchor.constraint(lessThanOrEqualTo: safe.bottomAnchor),
            browser.bottomAnchor.constraint(equalTo: view.keyboardLayoutGuide.topAnchor),
        ])
        web = browser
        browser.loadFileURL(index, allowingReadAccessTo: assets)
    }

    func webView(
        _ webView: WKWebView, decidePolicyFor navigation: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        decisionHandler(navigation.request.url == index ? .allow : .cancel)
    }

    private func reply(_ id: Int, _ value: Any = NSNull(), error: String? = nil) {
        DispatchQueue.main.async {
            let errorValue: Any = error.map { $0 as Any } ?? NSNull()
            self.web.callAsyncJavaScript(
                "window.jinNativeReply(id, value, error)",
                arguments: ["id": id, "value": value, "error": errorValue],
                in: nil, in: .page, completionHandler: nil
            )
        }
    }

    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame,
              let data = message.body as? [String: Any],
              let id = data["id"] as? Int,
              let action = data["action"] as? String else { return }
        switch action {
        case "status":
            var status: [String: Any] = ["ready": fm.fileExists(atPath: model.path), "busy": importing]
            status["error"] = importError
            reply(id, status)
        case "download":
            UIApplication.shared.open(config.url, options: [:]) { opened in
                self.reply(id, opened, error: opened ? nil : "Could not open the model download.")
            }
        case "openSource":
            guard let source = data["source"] as? String, let url = config.links?[source],
                  url.scheme == "https" else {
                reply(id, error: "The source link is unavailable.")
                return
            }
            UIApplication.shared.open(url) { opened in
                self.reply(id, opened, error: opened ? nil : "Could not open the source link.")
            }
        case "import":
            if !importing && !fm.fileExists(atPath: model.path) && presentedViewController == nil {
                let picker = UIDocumentPickerViewController(forOpeningContentTypes: [.item], asCopy: false)
                picker.delegate = self
                present(picker, animated: true)
            }
            reply(id, true)
        case "cancel":
            jin_cancel()
            reply(id, true)
        default:
            worker.async { self.runWorkerAction(action, id: id, data: data) }
        }
    }

    private func runWorkerAction(_ action: String, id: Int, data: [String: Any]) {
        do {
            switch action {
            case "readChats", "readReader":
                let path = action == "readChats" ? chats! : reader!
                let value = fm.fileExists(atPath: path.path) ? try String(contentsOf: path, encoding: .utf8) : ""
                reply(id, value)
            case "writeChats", "writeReader":
                let path = action == "writeChats" ? chats! : reader!
                guard let content = data["content"] as? String else { throw AppError("App data is missing.") }
                try Data(content.utf8).write(to: path, options: .atomic)
                reply(id, true)
            case "generate":
                guard let system = data["system"] as? String, let prompt = data["prompt"] as? String,
                      let temperature = data["temperature"] as? Double else { throw AppError("Invalid chat request.") }
                guard fm.fileExists(atPath: model.path) else { throw AppError("Import the 2B model first.") }
                var success: Int32 = 0
                guard let raw = jin_generate(model.path, system, prompt, Float(temperature), &success) else {
                    throw AppError("Local inference failed.")
                }
                defer { jin_free(raw) }
                let text = String(cString: raw)
                if success == 0 { throw AppError(text) }
                reply(id, text)
            default:
                throw AppError("Unknown app request.")
            }
        } catch {
            reply(id, error: error.localizedDescription)
        }
    }

    func documentPicker(_ controller: UIDocumentPickerViewController, didPickDocumentsAt urls: [URL]) {
        guard let source = urls.first, !importing else { return }
        importing = true
        importError = nil
        let accessed = source.startAccessingSecurityScopedResource()
        worker.async {
            defer { if accessed { source.stopAccessingSecurityScopedResource() } }
            var failure: String?
            do {
                var coordinationError: NSError?
                var importFailure: Error?
                NSFileCoordinator().coordinate(readingItemAt: source, options: [], error: &coordinationError) { url in
                    do { try self.copyModel(from: url) }
                    catch { importFailure = error }
                }
                if let error = coordinationError { throw error }
                if let error = importFailure { throw error }
            } catch {
                failure = error.localizedDescription
            }
            let message = failure
            DispatchQueue.main.async {
                self.importError = message
                self.importing = false
            }
        }
    }

    private func copyModel(from url: URL) throws {
        let partial = model.deletingPathExtension().appendingPathExtension("part")
        if fm.fileExists(atPath: partial.path) { try fm.removeItem(at: partial) }
        guard fm.createFile(atPath: partial.path, contents: nil) else {
            throw AppError("Could not create the model file.")
        }
        defer { try? fm.removeItem(at: partial) }
        let input = try FileHandle(forReadingFrom: url)
        defer { try? input.close() }
        let output = try FileHandle(forWritingTo: partial)
        defer { try? output.close() }
        var hash = SHA256()
        while let chunk = try input.read(upToCount: 1024 * 1024), !chunk.isEmpty {
            hash.update(data: chunk)
            try output.write(contentsOf: chunk)
        }
        let checksum = hash.finalize().map { String(format: "%02x", $0) }.joined()
        guard checksum == config.sha256 else {
            throw AppError("This file is not the expected 2B GGUF. Download the linked file and try again.")
        }
        try output.synchronize()
        try fm.moveItem(at: partial, to: model)
    }
}
