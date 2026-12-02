// 生成请求：速度档四档全支持（M1 映射线程数；ngl/投机解码映射 M3 热控再做）
public enum SpeculationMode: String, Sendable {
    case off
    case ngram
}

public struct GenerationRequest {
    public let messages: [Message]
    public let maxTokens: Int
    public let temperature: Double
    public let speed: SpeedTier
    /// 本次启用的工具白名单子集（nil=纯文本模式，M1 行为；[name...]=开启工具循环）
    public let tools: [String]?
    /// GBNF 约束（nil=不约束）；用于强制结构化输出，如 FRQ 抽取 JSON
    public let grammar: String?
    /// 确定性槽位修复开关（日历/提醒的日期时刻由程序算）；默认跟随全局开关
    public let deterministicSlots: Bool
    /// 006：默认关闭；只在贪心、无 grammar、无工具时启用 ngram 自投机
    public let speculation: SpeculationMode
    /// 007：策略层给的自适应 draft 上限（默认 8）
    public let speculationMaxDraft: Int

    public init(messages: [Message], maxTokens: Int, temperature: Double,
                speed: SpeedTier = .balanced, tools: [String]? = nil,
                grammar: String? = nil,
                deterministicSlots: Bool = SlotResolver.isEnabled,
                speculation: SpeculationMode = .off,
                speculationMaxDraft: Int = 8) {
        self.messages = messages
        self.maxTokens = maxTokens
        self.temperature = temperature
        self.speed = speed
        self.tools = tools
        self.grammar = grammar
        self.deterministicSlots = deterministicSlots
        self.speculation = speculation
        self.speculationMaxDraft = speculationMaxDraft
    }
}
