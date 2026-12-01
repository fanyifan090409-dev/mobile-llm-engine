import CryptoKit
import Foundation

/// 模型文件 SHA256，用于 prefix cache / 运行元数据；流式读取，避免整文件进内存。
enum ModelFingerprint {
    private static let lock = NSLock()
    private static var cache: [String: String] = [:]

    static func sha256(fileURL: URL) -> String {
        let values = try? fileURL.resourceValues(forKeys: [.fileSizeKey, .contentModificationDateKey])
        let key = "\(fileURL.path)|\(values?.fileSize ?? 0)|\(values?.contentModificationDate?.timeIntervalSince1970 ?? 0)"
        lock.lock()
        if let hit = cache[key] {
            lock.unlock()
            return hit
        }
        lock.unlock()

        guard let handle = try? FileHandle(forReadingFrom: fileURL) else { return "unavailable" }
        defer { try? handle.close() }
        var hasher = SHA256()
        while true {
            let chunk = (try? handle.read(upToCount: 4 * 1024 * 1024)) ?? Data()
            if chunk.isEmpty { break }
            hasher.update(data: chunk)
        }
        let digest = hasher.finalize().map { String(format: "%02x", $0) }.joined()
        lock.lock()
        cache[key] = digest
        lock.unlock()
        return digest
    }
}
