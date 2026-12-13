import SwiftUI
import WebKit

/// Where to Where is a web app; the iOS app is a thin WKWebView shell
/// around the live site, so every site update reaches the app with no
/// rebuild. Point `appURL` at your own deployment to rebrand it.
struct ContentView: View {
    private let appURL = URL(string: "https://carrliriano.github.io/where-to-where/")!

    var body: some View {
        WebView(url: appURL)
            .ignoresSafeArea()
            .background(Color(red: 44 / 255, green: 1 / 255, blue: 80 / 255))
    }
}

struct WebView: UIViewRepresentable {
    let url: URL

    func makeUIView(context: Context) -> WKWebView {
        let configuration = WKWebViewConfiguration()
        configuration.allowsInlineMediaPlayback = true
        configuration.mediaTypesRequiringUserActionForPlayback = []
        let webView = WKWebView(frame: .zero, configuration: configuration)
        webView.backgroundColor = UIColor(red: 44 / 255, green: 1 / 255, blue: 80 / 255, alpha: 1)
        webView.isOpaque = false
        webView.load(URLRequest(url: url))
        return webView
    }

    func updateUIView(_ uiView: WKWebView, context: Context) {}
}
