// 流式事件：增量文本流 + 工具调用事件 + 收尾统计（tok/s、峰值 RSS、pp_ts）
public enum TokenEvent {
    case token(String)
    case toolCall(ToolCallEvent)
    case stats(Stats)

    public struct Stats {
        public let tokensPerSecond: Double        // 解码速度（生成阶段）
        public let peakMemoryMB: Int              // 进程峰值常驻内存
        public let promptTokensPerSecond: Double  // 预填充速度（prompt 阶段）
        public let prefixHit: Bool                // 本次是否复用 system/rubric 前缀 KV
        public let prefillTokens: Int             // 本次实际 prefill 的 token 数
        public let cachedPrefixTokens: Int        // 命中/写入的前缀 token 数
        public let prefillMilliseconds: Double    // 本次 prefill 墙钟耗时
        public let draftProposed: Int              // 006：ngram 提出的 draft token 数
        public let draftAccepted: Int              // 006：被贪心验证接受的 draft token 数
        public let speculation: String             // off / ngram

        public init(tokensPerSecond: Double, peakMemoryMB: Int, promptTokensPerSecond: Double,
                    prefixHit: Bool = false, prefillTokens: Int = 0, cachedPrefixTokens: Int = 0,
                    prefillMilliseconds: Double = 0, draftProposed: Int = 0,
                    draftAccepted: Int = 0, speculation: String = "off") {
            self.tokensPerSecond = tokensPerSecond
            self.peakMemoryMB = peakMemoryMB
            self.promptTokensPerSecond = promptTokensPerSecond
            self.prefixHit = prefixHit
            self.prefillTokens = prefillTokens
            self.cachedPrefixTokens = cachedPrefixTokens
            self.prefillMilliseconds = prefillMilliseconds
            self.draftProposed = draftProposed
            self.draftAccepted = draftAccepted
            self.speculation = speculation
        }
    }
}
