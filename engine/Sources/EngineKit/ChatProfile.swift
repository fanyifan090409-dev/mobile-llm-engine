import Foundation

/// 聊天 system 契约：sft34-chat-v2 训练时的固定 system，以及「请求类型 → system」选择矩阵。
/// 训练/推理必须逐字一致（docs/plans/端侧闲聊体验-v1.md §4）；工具/翻译/摘要/多模型保持原有 system 行为。
public enum ChatProfile {
    /// 日常闲聊固定 system（训练与推理逐字一致，改任一侧必须两侧同步）
    public static let chatSystemPrompt = """
    你是一个离线中文助手。回答日常问题时先直接回答，再用自然、具体的中文补充原因、例子或建议。默认说 2 到 5 句话，不要只写一句；不确定时直接说明不确定。
    """

    /// 请求类型：决定注入哪条 system
    public enum RequestKind: Sendable {
        case chat       // 单模型日常对话
        case tool       // 单模型工具轮
        case translate  // 翻译/摘要
        case multi      // 多模型协作（领队）
    }

    /// system 选择矩阵：
    /// - chat：固定闲聊 system；
    /// - tool：不注入（工具 system 由 ToolSpec.usagePrompt 在引擎侧注入）；
    /// - translate：不注入（翻译/摘要训练分布无 system，保持原行为）；
    /// - multi：领队 system（App 侧再追加当日日期行）
    public static func systemPrompt(for kind: RequestKind) -> String? {
        switch kind {
        case .chat: return chatSystemPrompt
        case .tool, .translate: return nil
        case .multi: return WorkerProfiles.leaderSystemPrompt
        }
    }

    /// 只有 v2 聊天模型注入闲聊 system；旧模型（SFT17/SFT3B）行为不变（回滚开关）
    public static func isChatModel(fileName: String) -> Bool {
        fileName.lowercased().contains("chat-v2")
    }

    /// 非工具单模型请求里，翻译/摘要沿用训练分布（不带 system），其余按日常闲聊处理
    public static func isTranslateOrSummary(_ text: String) -> Bool {
        let cues = ["翻译", "译成", "总结", "摘要", "概括", "整理成"]
        return cues.contains { text.contains($0) }
    }

    /// 单模型请求类型判定：工具优先，其次翻译/摘要，其余为日常闲聊
    public static func requestKind(text: String, usesTools: Bool) -> RequestKind {
        if usesTools { return .tool }
        return isTranslateOrSummary(text) ? .translate : .chat
    }
}
