import Testing
@testable import EngineKit

@Suite("聊天档位路由")
struct ChatTierRouterTests {

    private let v2: Set<String> = [ChatTierRouter.qualityFile, ChatTierRouter.fastFile]
    private let legacy: Set<String> = [ChatTierRouter.legacyQualityFile, ChatTierRouter.legacyFastFile]

    @Test("普通闲聊快速档留 0.6B")
    func fastSimpleChat() {
        let choice = ChatTierRouter.route(text: "请介绍一下杭州", usesTools: false,
                                          preferredTier: .fast, available: v2)
        #expect(choice.fileName == ChatTierRouter.fastFile)
        #expect(choice.tier == .fast)
        #expect(!choice.upgraded)
    }

    @Test("工具、翻译、高风险、长文从快速档升级")
    func fastUpgrades() {
        for text in ["加日历：明天下午三点家长会", "翻译成英文：快递到哪了",
                     "最近睡不好，失眠怎么办", String(repeating: "长", count: 221)] {
            let usesTools = text.hasPrefix("加日历")
            let choice = ChatTierRouter.route(text: text, usesTools: usesTools,
                                              preferredTier: .fast, available: v2)
            #expect(choice.fileName == ChatTierRouter.qualityFile)
            #expect(choice.tier == .quality)
            #expect(choice.upgraded)
        }
    }

    @Test("默认档始终 1.7B")
    func qualityDefault() {
        let choice = ChatTierRouter.route(text: "请介绍一下杭州", usesTools: false,
                                          preferredTier: .quality, available: v2)
        #expect(choice.fileName == ChatTierRouter.qualityFile)
        #expect(!choice.upgraded)
    }

    @Test("v2 未安装回退旧模型")
    func legacyFallback() {
        let fast = ChatTierRouter.route(text: "请介绍一下杭州", usesTools: false,
                                        preferredTier: .fast, available: legacy)
        #expect(fast.fileName == ChatTierRouter.legacyFastFile)
        let quality = ChatTierRouter.route(text: "请介绍一下杭州", usesTools: false,
                                           preferredTier: .quality, available: legacy)
        #expect(quality.fileName == ChatTierRouter.legacyQualityFile)
    }

    @Test("快速档模型缺失时回退 1.7B")
    func fastMissing() {
        let choice = ChatTierRouter.route(text: "请介绍一下杭州", usesTools: false,
                                          preferredTier: .fast,
                                          available: [ChatTierRouter.qualityFile])
        #expect(choice.fileName == ChatTierRouter.qualityFile)
        #expect(choice.reason.contains("快速档不可用"))
    }

    @Test("风险词边界：普通生活问题不升级")
    func riskBoundary() {
        #expect(!ChatTierRouter.isHighRisk("周末去上海怎么安排"))
        #expect(ChatTierRouter.isHighRisk("合同里有违法条款吗"))
    }
}
