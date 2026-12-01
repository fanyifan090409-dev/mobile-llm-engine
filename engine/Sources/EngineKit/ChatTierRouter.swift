import Foundation

/// 聊天档位：默认 1.7B，快速 0.6B。档位只决定权重，不改变速度/线程档。
public enum ChatTier: String, CaseIterable, Sendable, Hashable {
    case quality
    case fast
}

public struct ChatModelChoice: Equatable, Sendable {
    public let tier: ChatTier
    public let fileName: String
    public let reason: String
    public let upgraded: Bool

    public init(tier: ChatTier, fileName: String, reason: String, upgraded: Bool) {
        self.tier = tier
        self.fileName = fileName
        self.reason = reason
        self.upgraded = upgraded
    }
}

/// 004：把“用户选档 + 请求风险”收敛成一条可测试的模型选择规则。
/// 快速档只接普通闲聊；工具、翻译/摘要、健康/法律等高风险问题升级到 1.7B。
public enum ChatTierRouter {
    public static let qualityFile = "qwen3-1.7b-sft34-chat-v2-Q5_K_M.gguf"
    public static let fastFile = "qwen3-0.6b-sft34-chat-v2-Q5_K_M.gguf"
    public static let legacyQualityFile = "qwen3-1.7b-sft17-Q4_K_M.gguf"
    public static let legacyFastFile = "qwen3-0.6b-sft3b-Q5_K_M.gguf"

    public static let highRiskCues = [
        "健康", "医疗", "医院", "医生", "诊断", "症状", "疾病", "药", "失眠", "抑郁", "焦虑",
        "法律", "律师", "诉讼", "合同", "违法", "犯罪", "报警",
        "投资", "理财", "股票", "基金", "贷款", "税务", "保险",
    ]

    public static func isHighRisk(_ text: String) -> Bool {
        highRiskCues.contains { text.contains($0) }
    }

    /// 快速档是否需要升级。普通闲聊留在 0.6B；工具/翻译/摘要/高风险/长文升级。
    public static func needsUpgradeFromFast(text: String,
                                            usesTools: Bool,
                                            maxComfortableChars: Int = 220) -> String? {
        if usesTools { return "工具调用" }
        if ChatProfile.requestKind(text: text, usesTools: false) == .translate {
            return "翻译/摘要"
        }
        if isHighRisk(text) { return "高风险问题" }
        if text.count > maxComfortableChars { return "长文本" }
        return nil
    }

    /// 完整路由矩阵；available 是当前已安装的文件名集合。
    public static func route(text: String,
                             usesTools: Bool,
                             preferredTier: ChatTier,
                             available: Set<String>) -> ChatModelChoice {
        let upgradeReason = needsUpgradeFromFast(text: text, usesTools: usesTools)
        let wantQuality = preferredTier == .quality || upgradeReason != nil

        if wantQuality {
            if available.contains(qualityFile) {
                return ChatModelChoice(tier: .quality, fileName: qualityFile,
                                       reason: upgradeReason ?? "默认档", upgraded: upgradeReason != nil)
            }
            if available.contains(legacyQualityFile) {
                return ChatModelChoice(tier: .quality, fileName: legacyQualityFile,
                                       reason: "\(upgradeReason ?? "默认档")；v2 未安装，回退旧 1.7B",
                                       upgraded: upgradeReason != nil)
            }
        }
        if available.contains(fastFile) {
            return ChatModelChoice(tier: .fast, fileName: fastFile,
                                   reason: "快速档", upgraded: false)
        }
        if available.contains(legacyFastFile) {
            return ChatModelChoice(tier: .fast, fileName: legacyFastFile,
                                   reason: "v2 未安装，回退旧 0.6B", upgraded: false)
        }
        if available.contains(qualityFile) {
            return ChatModelChoice(tier: .quality, fileName: qualityFile,
                                   reason: "快速档不可用，回退默认档", upgraded: false)
        }
        if available.contains(legacyQualityFile) {
            return ChatModelChoice(tier: .quality, fileName: legacyQualityFile,
                                   reason: "快速档不可用，回退旧 1.7B", upgraded: false)
        }
        return ChatModelChoice(tier: .quality, fileName: qualityFile,
                               reason: "无可用模型", upgraded: false)
    }
}
