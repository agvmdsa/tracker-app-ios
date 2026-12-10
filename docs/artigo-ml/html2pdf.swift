// Imprime um HTML local em PDF A4 paginado com o WebKit do macOS.
// Uso: swift html2pdf.swift entrada.html saida.pdf [topo_cm inferior_cm lateral_cm]
import AppKit
import WebKit

let args = CommandLine.arguments
guard args.count >= 3 else { fputs("uso: html2pdf entrada.html saida.pdf\n", stderr); exit(2) }
let input = URL(fileURLWithPath: args[1]).standardizedFileURL
let output = URL(fileURLWithPath: args[2]).standardizedFileURL
let cm = 72.0 / 2.54
let top = (args.count > 3 ? Double(args[3])! : 3.5) * cm
let bottom = (args.count > 4 ? Double(args[4])! : 2.5) * cm
let side = (args.count > 5 ? Double(args[5])! : 3.0) * cm

final class Printer: NSObject, WKNavigationDelegate {
    let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 595, height: 842))
    var window: NSWindow?
    func start() {
        web.navigationDelegate = self
        // A janela fora da tela garante que o WebKit faça o layout.
        window = NSWindow(contentRect: web.frame, styleMask: [.borderless], backing: .buffered, defer: false)
        window?.contentView = web
        web.loadFileURL(input, allowingReadAccessTo: input.deletingLastPathComponent().deletingLastPathComponent())
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.0) { self.printPDF() }
    }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) {
        fputs("falha: \(error)\n", stderr); exit(1)
    }
    func printPDF() {
        let info = NSPrintInfo()
        info.paperSize = NSSize(width: 595.28, height: 841.89)
        info.topMargin = top; info.bottomMargin = bottom
        info.leftMargin = side; info.rightMargin = side
        info.horizontalPagination = .fit
        info.verticalPagination = .automatic
        info.isHorizontallyCentered = false
        info.isVerticallyCentered = false
        info.jobDisposition = .save
        info.dictionary()[NSPrintInfo.AttributeKey.jobSavingURL] = output
        let op = web.printOperation(with: info)
        op.showsPrintPanel = false
        op.showsProgressPanel = false
        op.view?.frame = web.bounds
        if let win = window {
            op.runModal(for: win, delegate: self, didRun: #selector(done(_:success:contextInfo:)), contextInfo: nil)
        }
    }
    @objc func done(_ op: NSPrintOperation, success: Bool, contextInfo: UnsafeMutableRawPointer?) {
        print(success ? "ok \(output.path)" : "falhou")
        exit(success ? 0 : 1)
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
let printer = Printer()
printer.start()
DispatchQueue.main.asyncAfter(deadline: .now() + 60) { fputs("tempo esgotado\n", stderr); exit(1) }
app.run()
