// A local one-shot human decision. The MCP client cannot grant this permission.
import AppKit
import Foundation

guard CommandLine.arguments.count == 3, let instruction = readLine(), !instruction.isEmpty,
  instruction.utf8.count <= 8192
else { exit(2) }
let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let alert = NSAlert()
alert.messageText = "把以下任务交给 Skydive？"
alert.informativeText =
  "Skydive may see your screen, control the Mac and use credits.\n请先收起无关内容。来源和任务范围由客户端声明，请核对全文。\n\n\(CommandLine.arguments[1])  ·  \(CommandLine.arguments[2])"
let scroll = NSScrollView(frame: NSRect(x: 0, y: 0, width: 460, height: 200))
scroll.hasVerticalScroller = true
scroll.borderType = .bezelBorder
let view = NSTextView(frame: NSRect(origin: .zero, size: scroll.contentSize))
view.isEditable = false
view.isRichText = false
view.textContainerInset = NSSize(width: 6, height: 7)
view.font = .systemFont(ofSize: 14)
view.string = instruction
view.isVerticallyResizable = true
view.textContainer?.widthTracksTextView = true
scroll.documentView = view
alert.accessoryView = scroll
alert.addButton(withTitle: "取消 / Cancel")
alert.addButton(withTitle: "仅本次发送 / Send once")
alert.window.level = .floating
app.activate(ignoringOtherApps: true)
let timer = Timer(timeInterval: 50, repeats: false) { _ in NSApp.abortModal() }
RunLoop.main.add(timer, forMode: .modalPanel)
let decision = alert.runModal()
timer.invalidate()
print(decision == .alertSecondButtonReturn ? "approved" : "denied")
