import Foundation

/// 005 回滚开关：关闭后退回每轮 clearMemory + 全量 prefill。
/// App 可用 Documents/prefix-cache.off 在启动时关闭，无需改模型文件。
public enum PrefixCache {
    public static var isEnabled = true
}
