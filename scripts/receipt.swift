// A temporary local result form. No network, event injection or screen access.
import AppKit
import Foundation

let args = CommandLine.arguments
guard args.count == 3,
  args[1].range(of: "^SD[CAD]-[ART]-[0-9a-f]{12}$", options: .regularExpression) != nil,
  ["memory_pressure", "ui"].contains(args[2])
else { exit(2) }
let tag = args[1]
let pressure = args[2] == "memory_pressure"
let app = NSApplication.shared
app.setActivationPolicy(.accessory)

final class ResultPanel: NSPanel {
  override var canBecomeKey: Bool { true }
  override var canBecomeMain: Bool { false }
}
final class Form: NSObject, NSWindowDelegate {
  let window = ResultPanel(
    contentRect: NSRect(x: 0, y: 0, width: 416, height: 136),
    styleMask: [.titled, .closable, .nonactivatingPanel],
    backing: .buffered, defer: false)
  let field = NSTextField(frame: NSRect(x: 18, y: 46, width: 380, height: 28))
  let choices = ["GREEN", "YELLOW", "RED", "UNKNOWN"]
  func finish(_ answer: String) {
    FileHandle.standardOutput.write(Data((tag + " " + answer + "\n").utf8))
    exit(0)
  }
  @objc func choose(_ sender: NSButton) { finish(choices[sender.tag]) }
  @objc func sendText(_ sender: Any) {
    let t = field.stringValue.trimmingCharacters(in: .whitespacesAndNewlines)
    if !t.isEmpty && t.count <= 500 && !t.contains("\n") { finish(t) }
  }
  func windowWillClose(_ n: Notification) { exit(2) }
  func show() {
    window.delegate = self
    window.title = (pressure ? "内存压力回传" : "结果回传") + " · " + String(tag.suffix(6))
    window.level = .floating
    window.hidesOnDeactivate = false
    window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
    window.isReleasedWhenClosed = false
    let area = NSScreen.main!.visibleFrame
    window.setFrameTopLeftPoint(NSPoint(x: area.maxX - 440, y: area.maxY - 42))
    let heading = NSTextField(labelWithString: pressure ? "请点选内存压力图最右侧的颜色" : "请填写本次结果，不含敏感信息")
    heading.font = .systemFont(ofSize: 16, weight: .semibold)
    heading.frame = NSRect(x: 18, y: 94, width: 380, height: 24)
    window.contentView!.addSubview(heading)
    let note = NSTextField(labelWithString: "Skydive  ·  仅回传本机  ·  3 分钟后自动关闭")
    note.textColor = .secondaryLabelColor
    note.frame = NSRect(x: 18, y: 10, width: 286, height: 21)
    window.contentView!.addSubview(note)
    if pressure {
      for (i, label) in ["绿色", "黄色", "红色", "看不清"].enumerated() {
        let b = NSButton(title: label, target: self, action: #selector(choose(_:)))
        b.tag = i
        b.frame = NSRect(x: 12 + CGFloat(i) * 98, y: 40, width: 98, height: 40)
        b.font = .systemFont(ofSize: 16, weight: .medium)
        b.bezelStyle = .regularSquare
        window.contentView!.addSubview(b)
      }
    } else {
      field.placeholderString = "仅填写结果"
      field.target = self
      field.action = #selector(sendText(_:))
      window.contentView!.addSubview(field)
      let send = NSButton(title: "交回", target: self, action: #selector(sendText(_:)))
      send.frame = NSRect(x: 309, y: 4, width: 92, height: 32)
      window.contentView!.addSubview(send)
    }
    window.orderFrontRegardless()
    FileHandle.standardError.write(Data("READY\n".utf8))
    Timer.scheduledTimer(withTimeInterval: 180, repeats: false) { _ in exit(3) }
  }
}
let form = Form()
form.show()
app.run()
