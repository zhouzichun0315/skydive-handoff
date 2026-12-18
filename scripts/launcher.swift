// Accessibility adapter for a single installed application. No global input or clipboard.
import AppKit
import ApplicationServices

func finish(_ code: String) -> Never {
  print(code)
  exit(0)
}
let mode = CommandLine.arguments.last!
if !AXIsProcessTrusted() { finish("accessibility_required") }
let bundle = "com.openai.sky.dive"
let home = FileManager.default.homeDirectoryForCurrentUser
let customPath = ProcessInfo.processInfo.environment["SKYDIVE_APP_PATH"]
let candidates =
  customPath.map { [URL(fileURLWithPath: $0)] } ?? [
    home.appendingPathComponent(".codex/skydive/Skydive.app"),
    URL(fileURLWithPath: "/Applications/Skydive.app"),
    home.appendingPathComponent("Applications/Skydive.app"),
  ]
guard
  let url = candidates.map({ $0.resolvingSymlinksInPath() }).first(where: {
    FileManager.default.fileExists(atPath: $0.path)
  })
else { finish("app_not_found") }
let req =
  "anchor apple generic and identifier \"com.openai.sky.dive\" and certificate leaf[subject.OU] = \"2DC432GLL2\""
var check: SecRequirement?
var code: SecStaticCode?
guard SecRequirementCreateWithString(req as CFString, [], &check) == errSecSuccess,
  SecStaticCodeCreateWithPath(url as CFURL, [], &code) == errSecSuccess,
  SecStaticCodeCheckValidity(code!, [], check) == errSecSuccess
else { finish("unexpected_app") }
func appList() -> [NSRunningApplication] {
  NSRunningApplication.runningApplications(withBundleIdentifier: bundle)
}
if appList().isEmpty && mode == "send" {
  let config = NSWorkspace.OpenConfiguration()
  NSWorkspace.shared.openApplication(at: url, configuration: config, completionHandler: nil)
  for _ in 0..<45 {
    if !appList().isEmpty { break }
    RunLoop.current.run(until: Date().addingTimeInterval(0.1))
  }
}
guard let target = appList().first else { finish("not_running") }
guard appList().count == 1, target.bundleURL?.resolvingSymlinksInPath().path == url.path else {
  finish("unexpected_app")
}
let app = AXUIElementCreateApplication(target.processIdentifier)
AXUIElementSetMessagingTimeout(app, 1.5)
func attr(_ a: AXUIElement, _ key: String) -> AnyObject? {
  var v: CFTypeRef?
  guard AXUIElementCopyAttributeValue(a, key as CFString, &v) == .success else { return nil }
  return v
}
func str(_ a: AXUIElement, _ key: String) -> String? { attr(a, key) as? String }
func nodes(_ a: AXUIElement, _ depth: Int = 0) -> [AXUIElement] {
  if depth > 8 { return [] }
  return [a] + (attr(a, "AXChildren") as? [AXUIElement] ?? []).flatMap { nodes($0, depth + 1) }
}
func launcher() -> AXUIElement? {
  let wins = (attr(app, "AXWindows") as? [AXUIElement] ?? []).filter {
    str($0, "AXTitle") == "Skydive Launcher"
  }
  return wins.count == 1 ? wins.first : nil
}
func instructions() -> AXUIElement? {
  guard let w = launcher() else { return nil }
  let fields = nodes(w).filter {
    str($0, "AXRole") == "AXTextArea" && str($0, "AXDescription") == "Instructions"
      && attr($0, "AXEnabled") as? Bool != false
  }
  return fields.count == 1 ? fields.first : nil
}
func showComposer() {
  guard let menu = attr(app, "AXMenuBar") else { return }
  let items = (attr(menu as! AXUIElement, "AXChildren") as? [AXUIElement] ?? []).filter {
    str($0, "AXTitle") == "Session"
  }
  if let item = items.first,
    let show = nodes(item).first(where: {
      str($0, "AXRole") == "AXMenuItem" && str($0, "AXTitle") == "Show Composer"
        && attr($0, "AXEnabled") as? Bool != false
    })
  {
    _ = AXUIElementPerformAction(show, kAXPressAction as CFString)
  }
}
if mode == "status" {
  guard let box = instructions() else { finish("launcher_hidden") }
  finish(str(box, "AXValue") == "" ? "ready" : "draft_present")
}
guard mode == "send", let input = readLine(),
  input.range(of: "^任务编号 SD[CAD]-[ART]-[0-9a-f]{12}。", options: .regularExpression) != nil,
  input.count < 5000
else { finish("bad_input") }
if let box = instructions(), str(box, "AXValue") != "" { finish("draft_present") }
target.activate(options: [])
usleep(250000)
if instructions() == nil { showComposer() }
for _ in 0..<30 {
  if instructions() != nil { break }
  usleep(100000)
}
guard let win = launcher(), let box = instructions() else { finish("launcher_hidden") }
_ = AXUIElementPerformAction(win, kAXRaiseAction as CFString)
_ = AXUIElementSetAttributeValue(box, kAXFocusedAttribute as CFString, kCFBooleanTrue)
func focused() -> Bool {
  guard NSWorkspace.shared.frontmostApplication?.processIdentifier == target.processIdentifier,
    !target.isTerminated, let f = attr(app, "AXFocusedUIElement"), let current = instructions()
  else { return false }
  return CFEqual(f, box) && CFEqual(current, box) && attr(box, "AXFocused") as? Bool == true
}
usleep(200000)
for _ in 0..<25 {
  if focused() { break }
  RunLoop.current.run(until: Date().addingTimeInterval(0.1))
}
guard focused() else { finish("focus_unavailable") }
guard str(box, "AXValue") == "" else { finish("draft_present") }
guard CGPreflightPostEventAccess() else { finish("post_access_required") }
// AX writes can change the accessibility value without updating the app's composer.
// Use the same app-scoped Unicode text path for every character, then compare the entire draft.
func settle(_ seconds: Double) { RunLoop.current.run(until: Date().addingTimeInterval(seconds)) }
func typeChunk(_ part: String) {
  guard focused(), let typed = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: true),
    let release = CGEvent(keyboardEventSource: nil, virtualKey: 0, keyDown: false)
  else { finish("draft_unconfirmed") }
  typed.flags = []
  release.flags = []
  let chars = Array(part.utf16)
  typed.keyboardSetUnicodeString(stringLength: chars.count, unicodeString: chars)
  release.keyboardSetUnicodeString(stringLength: chars.count, unicodeString: chars)
  typed.postToPid(target.processIdentifier)
  usleep(12000)
  release.postToPid(target.processIdentifier)
  settle(0.055)
}
// Wait for an acknowledgement from the original field. Never replay a chunk
// or steal focus. A different prefix may be an edit by the user.
func awaitPrefix(_ expected: String, previous: String) {
  var seen = false
  for tick in 0...40 {
    if tick > 0 { settle(0.05) }
    guard let value = str(box, "AXValue") else { continue }
    if value == expected {
      seen = true
      if focused(), str(box, "AXValue") == expected { return }
    } else if seen || value != previous {
      finish("draft_changed")
    }
  }
  finish(seen ? "draft_focus_lost" : "draft_ack_timeout")
}

var prefix = ""
func appendOnce(_ part: String) {
  awaitPrefix(prefix, previous: prefix)
  let next = prefix + part
  typeChunk(part)
  awaitPrefix(next, previous: prefix)
  prefix = next
}

// Validate before inserting anything. A grapheme can span many UTF-16 units.
guard input.allSatisfy({ String($0).utf16.count <= 16 }) else { finish("unsupported_grapheme") }
var chunk = ""
for ch in input {
  if chunk.utf16.count + String(ch).utf16.count > 16 {
    appendOnce(chunk)
    chunk = ""
  }
  chunk.append(ch)
}
if !chunk.isEmpty { appendOnce(chunk) }
settle(0.25)
awaitPrefix(input, previous: input)
guard str(box, "AXValue") == input, focused(), str(box, "AXValue") == input else {
  finish("draft_unconfirmed")
}
// Only the verified Skydive PID gets Return. Never post to the system event stream.
guard let down = CGEvent(keyboardEventSource: nil, virtualKey: 36, keyDown: true),
  let up = CGEvent(keyboardEventSource: nil, virtualKey: 36, keyDown: false)
else { finish("draft_unconfirmed") }
down.flags = []
up.flags = []
down.postToPid(target.processIdentifier)
settle(0.08)
up.postToPid(target.processIdentifier)
settle(0.35)
finish("submitted_unconfirmed")
