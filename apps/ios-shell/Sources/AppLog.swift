import Foundation

// 真机无 Xcode 控制台：运行痕迹全量落盘 Documents/engine-shell.log（证据链），UI 同步滚动
final class AppLog: ObservableObject {
    static let shared = AppLog()

    @Published var lines: [String] = []        // 业务日志
    @Published var engineLines: [String] = []  // llama.cpp 内部日志（单次加载上万行，单独限量）

    private let handle: FileHandle
    private let stamp: DateFormatter

    private init() {
        let docs = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
        let url = docs.appendingPathComponent("engine-shell.log")
        if !FileManager.default.fileExists(atPath: url.path) {
            FileManager.default.createFile(atPath: url.path, contents: nil)
        }
        handle = try! FileHandle(forWritingTo: url)
        handle.seekToEndOfFile()
        stamp = DateFormatter()
        stamp.dateFormat = "yyyy-MM-dd HH:mm:ss.SSS"
    }

    func log(_ message: String) {
        let line = "[\(stamp.string(from: Date()))] \(message)"
        let isEngine = message.hasPrefix("llama: ")
        Task { @MainActor in
            // 内存分开限量：业务日志全留，引擎日志只留最近 1500 条；
            // 完整日志仍在 Documents/engine-shell.log，证据链不受影响
            if isEngine {
                self.engineLines.append(line)
                if self.engineLines.count > 1500 {
                    self.engineLines.removeFirst(self.engineLines.count - 1500)
                }
            } else {
                self.lines.append(line)
                if self.lines.count > 2000 {
                    self.lines.removeFirst(self.lines.count - 2000)
                }
            }
        }
        if let data = (line + "\n").data(using: .utf8) {
            handle.write(data)
        }
    }
}
