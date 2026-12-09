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

private final class ReplyStream {
    private var bytes = Data()
    private var lastEmission = -Double.infinity
    private let emit: (String) -> Void

    init(emit: @escaping (String) -> Void) {
        self.emit = emit
    }

    func append(_ pointer: UnsafePointer<CChar>, count: Int) {
        bytes.append(UnsafeRawPointer(pointer).assumingMemoryBound(to: UInt8.self), count: count)
        flush()
    }

    func flush(force: Bool = false) {
        let now = ProcessInfo.processInfo.systemUptime
        guard !bytes.isEmpty, force || now - lastEmission >= 0.045,
              let text = String(data: bytes, encoding: .utf8) else { return }
        bytes.removeAll(keepingCapacity: true)
        lastEmission = now
        emit(text)
    }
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
    private var memory: URL!
    private var bookmarks: URL!
    private var scriptureTextByKey: [String: String] = [:]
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
        scriptureTextByKey = loadScriptureReferences(assets: assets)
        let support = try fm.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil, create: true)
        var models = support.appendingPathComponent("Models", isDirectory: true)
        try fm.createDirectory(at: models, withIntermediateDirectories: true)
        var resource = URLResourceValues()
        resource.isExcludedFromBackup = true
        try models.setResourceValues(resource)
        model = models.appendingPathComponent("jin-phone-model.gguf")
        chats = support.appendingPathComponent("chats.json")
        reader = support.appendingPathComponent("reader-state.json")
        memory = support.appendingPathComponent("memory-notes.json")
        bookmarks = support.appendingPathComponent("bookmarks.json")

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
        NotificationCenter.default.addObserver(self, selector: #selector(keyboardWillShow),
                                               name: UIResponder.keyboardWillShowNotification, object: nil)
        browser.loadFileURL(index, allowingReadAccessTo: assets)
    }

    @objc private func keyboardWillShow() {
        web.evaluateJavaScript("window.dispatchEvent(new Event('covenant-keyboard-show'))", completionHandler: nil)
    }

    func webView(
        _ webView: WKWebView, decidePolicyFor navigation: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        let url = navigation.request.url
        if let url, navigation.navigationType == .linkActivated, ["http", "https"].contains(url.scheme?.lowercased() ?? "") {
            UIApplication.shared.open(url)
            decisionHandler(.cancel)
            return
        }
        decisionHandler(url == index ? .allow : .cancel)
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
        case "copyText":
            guard let text = data["text"] as? String else {
                reply(id, error: "No message to copy.")
                return
            }
            UIPasteboard.general.setItems([[UTType.plainText.identifier: text]], options: [.localOnly: true])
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
            case "readMemory", "readBookmarks":
                let path = action == "readMemory" ? memory! : bookmarks!
                let value = fm.fileExists(atPath: path.path) ? try String(contentsOf: path, encoding: .utf8) : ""
                reply(id, value)
            case "writeMemory", "writeBookmarks":
                let path = action == "writeMemory" ? memory! : bookmarks!
                guard let content = data["content"] as? String else { throw AppError("App data is missing.") }
                try Data(content.utf8).write(to: path, options: [.atomic, .completeFileProtectionUntilFirstUserAuthentication])
                reply(id, true)
            case "generate":
                guard let system = data["system"] as? String, let prompt = data["prompt"] as? String,
                      let temperature = data["temperature"] as? Double else { throw AppError("Invalid chat request.") }
                let persona = data["scripturePersona"] as? String ?? "jin"
                guard fm.fileExists(atPath: model.path) else { throw AppError("Import the 2B model first.") }
                let scriptureContext = localScriptureContext(prompt: prompt, persona: persona)
                let groundedSystem = [system, scriptureContext].filter { !$0.isEmpty }.joined(separator: "\n\n")
                let history = (data["history"] as? [[String: String]] ?? []).suffix(9)
                var historyStrings: [UnsafeMutablePointer<CChar>] = []
                defer { historyStrings.forEach { free($0) } }
                var turns: [jin_chat_turn] = []
                for item in history {
                    guard let role = item["role"], role == "user" || role == "assistant",
                          let content = item["content"], let cString = strdup(String(content.prefix(320))) else { continue }
                    historyStrings.append(cString)
                    turns.append(jin_chat_turn(content: UnsafePointer(cString), is_assistant: role == "assistant" ? 1 : 0))
                }
                let assistantPrefix = String((data["assistantPrefix"] as? String ?? "").suffix(1500))
                let maxTokens = Int32(clamping: data["maxTokens"] as? Int ?? 768)
                var success: Int32 = 0
                let stream: ReplyStream? = (data["stream"] as? Bool == true) ? ReplyStream { [weak self] text in
                    DispatchQueue.main.async {
                        self?.web.callAsyncJavaScript(
                            "window.jinNativeDelta(id, text)",
                            arguments: ["id": id, "text": text], in: nil, in: .page, completionHandler: nil
                        )
                    }
                } : nil
                let receive: jin_token_callback = { context, bytes, count in
                    guard let context, let bytes else { return }
                    Unmanaged<ReplyStream>.fromOpaque(context).takeUnretainedValue().append(bytes, count: count)
                }
                let result = withExtendedLifetime(stream) {
                    turns.withUnsafeBufferPointer {
                        jin_generate(model.path, groundedSystem, prompt, $0.baseAddress, $0.count, assistantPrefix, Float(temperature), maxTokens,
                                     &success, stream == nil ? nil : receive, stream.map { Unmanaged.passUnretained($0).toOpaque() })
                    }
                }
                stream?.flush(force: true)
                guard let raw = result else {
                    throw AppError("Local inference failed.")
                }
                defer { jin_free(raw) }
                let text = String(cString: raw)
                if success == 0 { throw AppError(text) }
                if stream != nil {
                    reply(id, ["output": text, "truncated": success == 2] as [String: Any])
                } else {
                    reply(id, text)
                }
            default:
                throw AppError("Unknown app request.")
            }
        } catch {
            reply(id, error: error.localizedDescription)
        }
    }

    private func loadScriptureReferences(assets: URL) -> [String: String] {
        let directory = assets.appendingPathComponent("scripture", isDirectory: true)
        let sources: [(String, String, String)] = [
            ("quran", "quran_arabic_plain.txt", "quran_arabic_references.txt"),
            ("nt", "new_testament_greek_plain.txt", "new_testament_greek_references.txt"),
            ("ot", "old_testament_hebrew_plain.txt", "old_testament_hebrew_references.txt"),
        ]
        var records: [String: String] = [:]
        for (source, corpusName, referencesName) in sources {
            guard
                let corpus = try? String(contentsOf: directory.appendingPathComponent(corpusName), encoding: .utf8),
                let referenceText = try? String(contentsOf: directory.appendingPathComponent(referencesName), encoding: .utf8)
            else { continue }
            let verses = corpus.components(separatedBy: .newlines).filter { !$0.isEmpty }
            let references = referenceText.components(separatedBy: .newlines).filter { !$0.isEmpty }
            guard verses.count == references.count else { continue }
            for (verse, reference) in zip(verses, references) {
                let parts = reference.split(separator: "|", omittingEmptySubsequences: false).map(String.init)
                if source == "quran", parts.count == 2 {
                    records["quran|\(parts[0])|\(parts[1])"] = verse
                } else if source != "quran", parts.count == 3 {
                    records["\(source)|\(normalizedReference(parts[0]))|\(parts[1])|\(parts[2])"] = verse
                }
            }
        }
        return records
    }

    private func normalizedReference(_ value: String) -> String {
        value.folding(options: [.diacriticInsensitive, .caseInsensitive], locale: Locale(identifier: "en_US_POSIX"))
            .replacingOccurrences(of: "[^a-z0-9 ]", with: "", options: .regularExpression)
            .split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    private func localScriptureContext(prompt: String, persona: String) -> String {
        var matches: [String] = []
        var seen = Set<String>()
        var foundBookReference = false
        let oldTestament = [
            "Genesis", "Exodus", "Leviticus", "Numbers", "Deuteronomy", "Joshua", "Judges", "Ruth",
            "1 Samuel", "2 Samuel", "1 Kings", "2 Kings", "1 Chronicles", "2 Chronicles", "Ezra",
            "Nehemiah", "Esther", "Job", "Psalms", "Proverbs", "Ecclesiastes", "Song of Songs",
            "Isaiah", "Jeremiah", "Lamentations", "Ezekiel", "Daniel", "Hosea", "Joel", "Amos",
            "Obadiah", "Jonah", "Micah", "Nahum", "Habakkuk", "Zephaniah", "Haggai", "Zechariah", "Malachi",
        ]
        let newTestament = [
            "Matthew", "Mark", "Luke", "John", "Acts", "Romans", "1 Corinthians", "2 Corinthians",
            "Galatians", "Ephesians", "Philippians", "Colossians", "1 Thessalonians", "2 Thessalonians",
            "1 Timothy", "2 Timothy", "Titus", "Philemon", "Hebrews", "James", "1 Peter", "2 Peter",
            "1 John", "2 John", "3 John", "Jude", "Revelation",
        ]
        let aliases: [String: String] = [
            "gen": "Genesis", "gen.": "Genesis", "exod": "Exodus", "lev": "Leviticus", "num": "Numbers",
            "deut": "Deuteronomy", "ps": "Psalms", "psalm": "Psalms", "prov": "Proverbs", "isa": "Isaiah",
            "jer": "Jeremiah", "ezek": "Ezekiel", "matt": "Matthew", "jn": "John", "rom": "Romans",
            "1 cor": "1 Corinthians", "2 cor": "2 Corinthians", "1 thess": "1 Thessalonians",
            "2 thess": "2 Thessalonians", "1 tim": "1 Timothy", "2 tim": "2 Timothy", "heb": "Hebrews",
            "1 pet": "1 Peter", "2 pet": "2 Peter", "rev": "Revelation",
        ]
        let books: [(String, String, String)] =
            (persona == "jin" ? [] : oldTestament.map { ("ot", $0, $0) }) +
            (persona == "jin" ? [] : newTestament.map { ("nt", $0, $0) }) +
            (persona == "jin" ? [] : aliases.map { key, value in (oldTestament.contains(value) ? "ot" : "nt", value, key) })

        for (source, book, alias) in books.sorted(by: { $0.2.count > $1.2.count }) {
            let escaped = NSRegularExpression.escapedPattern(for: alias)
            let pattern = "(?i)(?<![\\p{L}\\p{N}])\(escaped)\\s+(\\d{1,3})\\s*[:.,]\\s*(\\d{1,3})(?:\\s*[-–]\\s*(\\d{1,3}))?"
            guard let regex = try? NSRegularExpression(pattern: pattern) else { continue }
            let range = NSRange(prompt.startIndex..<prompt.endIndex, in: prompt)
            for result in regex.matches(in: prompt, range: range) {
                if book == "John", let start = Range(result.range, in: prompt) {
                    let prefix = prompt[..<start.lowerBound].split(whereSeparator: \.isWhitespace).last
                    if prefix.flatMap({ Int($0) }) != nil { continue }
                }
                foundBookReference = true
                guard let chapterRange = Range(result.range(at: 1), in: prompt),
                      let verseRange = Range(result.range(at: 2), in: prompt),
                      let chapter = Int(prompt[chapterRange]),
                      let firstVerse = Int(prompt[verseRange]) else { continue }
                let lastVerse: Int
                if result.range(at: 3).location != NSNotFound,
                   let lastRange = Range(result.range(at: 3), in: prompt), let parsed = Int(prompt[lastRange]) {
                    lastVerse = min(parsed, firstVerse + 100)
                } else { lastVerse = firstVerse }
                for verse in firstVerse...max(firstVerse, lastVerse) {
                    let key = "\(source)|\(normalizedReference(book))|\(chapter)|\(verse)"
                    if let text = scriptureTextByKey[key], seen.insert(key).inserted {
                        matches.append("- \(book) \(chapter):\(verse): \(text)")
                    }
                }
            }
        }

        let explicitQuranPattern = "(?i)(?:qur['’]?an|surah|sura|ayah|aya|ayat)\\s+(\\d{1,3})\\s*[:.]\\s*(\\d{1,3})(?:\\s*[-–]\\s*(\\d{1,3}))?"
        let numericQuranPattern = "(?<![\\p{L}\\p{N}])([1-9]\\d?)\\s*[:.]\\s*(\\d{1,3})(?:\\s*[-–]\\s*(\\d{1,3}))?"
        let quranPatterns = [explicitQuranPattern] + ((persona == "jin" || (persona == "christ" && !foundBookReference)) ? [numericQuranPattern] : [])
        for pattern in quranPatterns {
            guard let regex = try? NSRegularExpression(pattern: pattern) else { continue }
            let range = NSRange(prompt.startIndex..<prompt.endIndex, in: prompt)
            for result in regex.matches(in: prompt, range: range) {
                let groupOffset = pattern == explicitQuranPattern ? 1 : 1
                guard let surahRange = Range(result.range(at: groupOffset), in: prompt),
                      let ayahRange = Range(result.range(at: groupOffset + 1), in: prompt),
                      let surah = Int(prompt[surahRange]), let firstAyah = Int(prompt[ayahRange]) else { continue }
                let lastAyah: Int
                if result.range(at: groupOffset + 2).location != NSNotFound,
                   let lastRange = Range(result.range(at: groupOffset + 2), in: prompt), let parsed = Int(prompt[lastRange]) {
                    lastAyah = min(parsed, firstAyah + 100)
                } else { lastAyah = firstAyah }
                for ayah in firstAyah...max(firstAyah, lastAyah) {
                    let key = "quran|\(surah)|\(ayah)"
                    if let text = scriptureTextByKey[key], seen.insert(key).inserted {
                        matches.append("- \(surah):\(ayah): \(text)")
                    }
                }
            }
        }

        if persona == "jin" {
            let header = "Qur’an corpus lookup (Arabic text or explicit surah:ayah reference):"
            guard !matches.isEmpty else {
                return "\(header)\nNo exact reference or direct Arabic text match was found. Do not invent a Qur’an reference; say the local lookup did not resolve it."
            }
            return "\(header)\n\(matches.joined(separator: "\n"))\nCite only the references listed above. Use the displayed Arabic text for those references."
        }
        guard !matches.isEmpty else {
            return "Exact local scripture reference lookup found no passage for this request. Do not invent a citation."
        }
        return "Exact local scripture reference lookup:\nUse these corpus records as the citation source. Do not substitute a different verse.\n\(matches.joined(separator: "\n"))"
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
