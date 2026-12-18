import AppKit
import SwiftUI
import WebKit
import Combine

private enum Phase: Equatable { case starting, ready(URL), failed(String) }

@MainActor
private final class Launcher: ObservableObject {
    @Published var phase: Phase = .starting
    @Published var status = "Preparing your workspace…"
    @Published var appear = false
    private var backend: Process?
    private var ollama: Process?
    private var busy = false

    func start() {
        guard !busy else { return }
        busy = true
        phase = .starting
        appear = false
        Task { await boot() }
    }

    func stop() {
        if let p = backend, p.isRunning { p.terminate() }
        if let p = ollama, p.isRunning { p.terminate() }
        backend = nil
        ollama = nil
    }

    private func boot() async {
        do {
            let root = try projectFolder()
            let env = dotenv(root.appendingPathComponent(".env"))
            let base = URL(string: env["OLLAMA_BASE_URL"] ?? "http://127.0.0.1:11434")!
            let model = env["OLLAMA_MODEL"] ?? "qwen3:8b"
            status = "Waking the local reasoning engine…"
            try await startOllama(base)
            let models = try await modelList(base)
            guard models.contains(model) else {
                throw BootError("The model \(model) is not installed in Ollama. Install it once, then reopen Sentinel Trace.")
            }
            status = "Starting your incident workspace…"
            let selected = try await localPort()
            let appURL = URL(string: "http://127.0.0.1:\(selected.port)")!
            if selected.start {
                try startStreamlit(root, selected.port)
                try await waitForBackend(appURL)
            }
            status = "Opening Sentinel Trace…"
            phase = .ready(appURL)
        } catch {
            stop()
            phase = .failed((error as? BootError)?.message ?? error.localizedDescription)
        }
        busy = false
    }

    private func projectFolder() throws -> URL {
        let home = FileManager.default.homeDirectoryForCurrentUser
        let paths = [home.appendingPathComponent("Desktop/sentinel"),
                     home.appendingPathComponent("sentinel"),
                     home.appendingPathComponent("Developer/sentinel")]
        if let p = paths.first(where: valid) { return p }
        let panel = NSOpenPanel()
        panel.title = "Choose the Sentinel project folder"
        panel.message = "Select the folder containing app.py and .venv."
        panel.prompt = "Choose Folder"
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        guard panel.runModal() == .OK, let url = panel.url, valid(url) else {
            throw BootError("Choose the local sentinel folder containing app.py and .venv/bin/python.")
        }
        return url
    }

    private func valid(_ url: URL) -> Bool {
        FileManager.default.fileExists(atPath: url.appendingPathComponent("app.py").path)
        && FileManager.default.isExecutableFile(atPath: url.appendingPathComponent(".venv/bin/python").path)
    }

    private func dotenv(_ url: URL) -> [String:String] {
        guard let text = try? String(contentsOf: url, encoding: .utf8) else { return [:] }
        var result: [String:String] = [:]
        for line in text.components(separatedBy: .newlines) {
            let s = line.trimmingCharacters(in: .whitespaces)
            if s.isEmpty || s.hasPrefix("#") { continue }
            if let i = s.firstIndex(of: "=") {
                result[String(s[..<i])] = String(s[s.index(after: i)...]).trimmingCharacters(in: CharacterSet(charactersIn: "\"' "))
            }
        }
        return result
    }

    private func log(_ name: String) throws -> FileHandle {
        let dir = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Sentinel Trace")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let file = dir.appendingPathComponent(name)
        if !FileManager.default.fileExists(atPath: file.path) {
            FileManager.default.createFile(atPath: file.path, contents: nil)
        }
        let handle = try FileHandle(forWritingTo: file)
        try handle.seekToEnd()
        return handle
    }

    private func startOllama(_ base: URL) async throws {
        let tags = base.appendingPathComponent("api/tags")
        if await responds(tags) { return }
        let candidates = ["/opt/homebrew/bin/ollama", "/usr/local/bin/ollama",
                          "/Applications/Ollama.app/Contents/Resources/ollama"]
        guard let path = candidates.first(where: { FileManager.default.isExecutableFile(atPath: $0) }) else {
            throw BootError("Ollama isn't running and its command-line tool wasn't found. Install Ollama for macOS, then reopen Sentinel Trace.")
        }
        let p = Process()
        p.executableURL = URL(fileURLWithPath: path)
        p.arguments = ["serve"]
        let h = try log("ollama.log")
        p.standardOutput = h
        p.standardError = h
        try p.run()
        ollama = p
        for _ in 0..<45 {
            if await responds(tags) { return }
            if !p.isRunning { break }
            try await Task.sleep(nanoseconds: 1_000_000_000)
        }
        throw BootError("Ollama did not become ready. Check its installation and try again.")
    }

    private func modelList(_ base: URL) async throws -> Set<String> {
        var req = URLRequest(url: base.appendingPathComponent("api/tags"))
        req.timeoutInterval = 5
        let (data, _) = try await URLSession.shared.data(for: req)
        let json = try JSONSerialization.jsonObject(with: data) as? [String:Any]
        let items = json?["models"] as? [[String:Any]] ?? []
        return Set(items.compactMap { ($0["model"] as? String) ?? ($0["name"] as? String) })
    }

    private func localPort() async throws -> (port:Int, start:Bool) {
        let ports = [8501] + Array(8765...8785)
        for port in ports {
            let health = URL(string: "http://127.0.0.1:\(port)/_stcore/health")!
            if await healthy(health) { return (port, false) }
            let p = Process()
            p.executableURL = URL(fileURLWithPath: "/usr/sbin/lsof")
            p.arguments = ["-nP", "-iTCP:\(port)", "-sTCP:LISTEN"]
            p.standardOutput = Pipe()
            p.standardError = Pipe()
            do {
                try p.run()
                p.waitUntilExit()
                if p.terminationStatus != 0 { return (port, true) }
            } catch {
                throw BootError("Could not check local ports on this Mac: \(error.localizedDescription)")
            }
        }
        throw BootError("No free local port is available. Close an older Sentinel session and retry.")
    }

    private func startStreamlit(_ root: URL, _ port: Int) throws {
        let python = root.appendingPathComponent(".venv/bin/python")
        let p = Process()
        p.executableURL = python
        p.arguments = ["-m","streamlit","run","app.py",
                       "--server.address=127.0.0.1",
                       "--server.port=\(port)",
                       "--server.headless=true",
                       "--browser.gatherUsageStats=false"]
        p.currentDirectoryURL = root
        var env = ProcessInfo.processInfo.environment
        env["PYTHONUNBUFFERED"] = "1"
        env["STREAMLIT_SERVER_HEADLESS"] = "true"
        env["STREAMLIT_BROWSER_GATHER_USAGE_STATS"] = "false"
        let cert = Process()
        cert.executableURL = python
        cert.arguments = ["-m","certifi"]
        let pipe = Pipe()
        cert.standardOutput = pipe
        cert.standardError = Pipe()
        do {
            try cert.run()
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            cert.waitUntilExit()
            if let path = String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines), !path.isEmpty {
                env["SSL_CERT_FILE"] = path
                env["REQUESTS_CA_BUNDLE"] = path
            }
        } catch {
            // The app still starts; Hindsight may report a certificate problem in the UI.
        }
        p.environment = env
        let h = try log("sentinel-backend.log")
        p.standardOutput = h
        p.standardError = h
        try p.run()
        backend = p
    }

    private func waitForBackend(_ base: URL) async throws {
        let health = base.appendingPathComponent("_stcore/health")
        for _ in 0..<90 {
            if await healthy(health) { return }
            if let p = backend, !p.isRunning {
                throw BootError("Sentinel's backend stopped during startup. See ~/Library/Logs/Sentinel Trace/sentinel-backend.log.")
            }
            try await Task.sleep(nanoseconds: 1_000_000_000)
        }
        throw BootError("Sentinel did not become ready. See ~/Library/Logs/Sentinel Trace/sentinel-backend.log.")
    }

    private func responds(_ url: URL) async -> Bool {
        var r = URLRequest(url: url)
        r.timeoutInterval = 2
        do {
            let (_, response) = try await URLSession.shared.data(for: r)
            return (response as? HTTPURLResponse)?.statusCode == 200
        } catch { return false }
    }

    private func healthy(_ url: URL) async -> Bool {
        var r = URLRequest(url: url)
        r.timeoutInterval = 2
        do {
            let (data, response) = try await URLSession.shared.data(for: r)
            return (response as? HTTPURLResponse)?.statusCode == 200
                && (String(data: data, encoding: .utf8)?.lowercased().contains("ok") ?? false)
        } catch { return false }
    }
}

private struct BootError: Error {
    let message: String
    init(_ message: String) { self.message = message }
}

private struct MainView: View {
    @ObservedObject var launcher: Launcher
    private let cream = Color(red: 253.0/255.0, green: 249.0/255.0, blue: 244.0/255.0)

    var body: some View {
        Group {
            switch launcher.phase {
            case .starting:
                splash
            case .ready(let url):
                WebView(url: url)
            case .failed(let error):
                VStack(spacing: 16) {
                    Text("Sentinel Trace couldn't start").font(.system(size: 24, weight: .semibold))
                    Text(error).multilineTextAlignment(.center).foregroundStyle(.secondary)
                    Button("Try again") { launcher.start() }
                }
                .padding(40)
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                .background(cream)
            }
        }
        .frame(minWidth: 1060, minHeight: 720)
        .background(cream)
    }

    private var splash: some View {
        VStack(spacing: 17) {
            if let file = Bundle.main.url(forResource: "SentinelTraceIcon", withExtension: "png"),
               let image = NSImage(contentsOf: file) {
                Image(nsImage: image).resizable().interpolation(.high).scaledToFit()
                    .frame(width: 154, height: 154)
                    .scaleEffect(launcher.appear ? 1 : 0.88)
                    .opacity(launcher.appear ? 1 : 0)
                    .animation(.easeOut(duration: 0.9), value: launcher.appear)
            }
            Text("Sentinel Trace").font(.system(size: 25, weight: .semibold, design: .rounded))
                .tracking(-0.7)
                .foregroundStyle(Color(red: 23.0/255.0, green: 25.0/255.0, blue: 29.0/255.0))
                .opacity(launcher.appear ? 1 : 0)
                .animation(.easeOut(duration: 0.7).delay(0.12), value: launcher.appear)
            ProgressView().controlSize(.small)
                .tint(Color(red: 36.0/255.0, green: 86.0/255.0, blue: 184.0/255.0))
                .padding(.top, 10)
            Text(launcher.status).font(.system(size: 12)).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(cream)
        .onAppear { launcher.appear = true }
    }
}

private struct WebView: NSViewRepresentable {
    let url: URL

    func makeCoordinator() -> DownloadCoordinator {
        DownloadCoordinator()
    }

    func makeNSView(context: Context) -> WKWebView {
        let view = WKWebView()
        view.navigationDelegate = context.coordinator
        view.underPageBackgroundColor = NSColor(
            calibratedRed: 253.0/255.0,
            green: 249.0/255.0,
            blue: 244.0/255.0,
            alpha: 1.0
        )
        view.load(URLRequest(url: url))
        return view
    }

    func updateNSView(_ view: WKWebView, context: Context) {}
}

@MainActor
private final class DownloadCoordinator: NSObject, WKNavigationDelegate, WKDownloadDelegate {
    // WKDownload does not retain its delegate, so keep active downloads alive here.
    private var activeDownloads: [ObjectIdentifier: WKDownload] = [:]

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        decisionHandler(navigationAction.shouldPerformDownload ? .download : .allow)
    }

    func webView(
        _ webView: WKWebView,
        decidePolicyFor navigationResponse: WKNavigationResponse,
        decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void
    ) {
        let response = navigationResponse.response
        let isAttachment = (response as? HTTPURLResponse)?
            .value(forHTTPHeaderField: "Content-Disposition")?
            .localizedCaseInsensitiveContains("attachment") ?? false

        if isAttachment || !navigationResponse.canShowMIMEType {
            decisionHandler(.download)
        } else {
            decisionHandler(.allow)
        }
    }

    func webView(
        _ webView: WKWebView,
        navigationAction: WKNavigationAction,
        didBecome download: WKDownload
    ) {
        configure(download)
    }

    func webView(
        _ webView: WKWebView,
        navigationResponse: WKNavigationResponse,
        didBecome download: WKDownload
    ) {
        configure(download)
    }

    private func configure(_ download: WKDownload) {
        activeDownloads[ObjectIdentifier(download)] = download
        download.delegate = self
    }

    func download(
        _ download: WKDownload,
        decideDestinationUsing response: URLResponse,
        suggestedFilename: String,
        completionHandler: @escaping (URL?) -> Void
    ) {
        let panel = NSSavePanel()
        panel.title = "Save Sentinel Report"
        panel.prompt = "Save"
        panel.nameFieldStringValue = suggestedFilename
        panel.directoryURL = FileManager.default.urls(
            for: .downloadsDirectory,
            in: .userDomainMask
        ).first
        panel.canCreateDirectories = true
        panel.isExtensionHidden = false

        let finish: (NSApplication.ModalResponse) -> Void = { result in
            guard result == .OK, let destination = panel.url else {
                completionHandler(nil)
                return
            }

            // The user has approved any overwrite prompt shown by NSSavePanel.
            if FileManager.default.fileExists(atPath: destination.path) {
                do {
                    try FileManager.default.removeItem(at: destination)
                } catch {
                    NSAlert(error: error).runModal()
                    completionHandler(nil)
                    return
                }
            }
            completionHandler(destination)
        }

        if let window = NSApp.keyWindow {
            panel.beginSheetModal(for: window, completionHandler: finish)
        } else {
            finish(panel.runModal())
        }
    }

    func downloadDidFinish(_ download: WKDownload) {
        activeDownloads.removeValue(forKey: ObjectIdentifier(download))
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        activeDownloads.removeValue(forKey: ObjectIdentifier(download))
        NSAlert(error: error).runModal()
    }
}

@MainActor
private final class Delegate: NSObject, NSApplicationDelegate {
    let launcher = Launcher()
    var window: NSWindow?

    func applicationDidFinishLaunching(_ notification: Notification) {
        let w = NSWindow(contentRect: NSRect(x:0,y:0,width:1220,height:840),
                         styleMask:[.titled,.closable,.miniaturizable,.resizable,.fullSizeContentView],
                         backing:.buffered,defer:false)
        w.title = "Sentinel Trace"
        w.titleVisibility = .hidden
        w.titlebarAppearsTransparent = true
        w.minSize = NSSize(width:1060,height:720)
        w.center()
        w.backgroundColor = NSColor(calibratedRed:253.0/255.0,green:249.0/255.0,blue:244.0/255.0,alpha:1.0)
        w.contentView = NSHostingView(rootView: MainView(launcher: launcher))
        window = w
        w.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        launcher.start()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) { launcher.stop() }
}

@main
private struct SentinelTraceApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) var delegate
    var body: some Scene { Settings { EmptyView() } }
}
