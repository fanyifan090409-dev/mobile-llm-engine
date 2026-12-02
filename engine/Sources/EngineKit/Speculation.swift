import Foundation

/// 006 调试开关：默认关闭；App 可用 Documents/speculation.on 打开。
/// 引擎仍只在贪心、无 grammar、无工具时实际启用。
public enum SpeculationSettings {
    public static var isEnabled = false
}
