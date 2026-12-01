import Foundation
import Testing
@testable import EngineKit

// 005：同 system 前缀的第二次请求应复用 KV；输出在贪心下逐字一致，换 system 必须失效。
@Suite("KV/prefix 复用")
struct PrefixReuseTests {

    private static var modelPath: String? {
        guard let path = ProcessInfo.processInfo.environment["ENGINEKIT_TEST_MODEL"],
              FileManager.default.fileExists(atPath: path) else { return nil }
        return path
    }

    private static func run(_ engine: EngineCore, system: String, user: String) async throws
        -> (text: String, stats: TokenEvent.Stats?) {
        var text = ""
        var stats: TokenEvent.Stats?
        let request = GenerationRequest(
            messages: [Message(role: "system", content: system),
                       Message(role: "user", content: user)],
            maxTokens: 8, temperature: 0, speed: .balanced)
        for try await event in engine.generate(request) {
            switch event {
            case .token(let piece): text += piece
            case .stats(let value): stats = value
            case .toolCall: break
            }
        }
        return (text, stats)
    }

    @Test("同前缀第二次命中且贪心输出一致", .enabled(if: modelPath != nil))
    func prefixHitAndDeterministic() async throws {
        let engine = EngineCore()
        try await engine.load(ModelSpec(fileURL: URL(fileURLWithPath: Self.modelPath!),
                                        quant: "Q5_K_M", context: 512, thinkTags: false))
        let system = "你是一个离线中文助手。回答日常问题时先直接回答，再用自然、具体的中文补充原因、例子或建议。"
        let first = try await Self.run(engine, system: system, user: "请介绍一下杭州。")
        let second = try await Self.run(engine, system: system, user: "请介绍一下杭州。")
        print("PREFIX_STATS first=\(first.stats?.prefillTokens ?? -1) second=\(second.stats?.prefillTokens ?? -1) hit=\(second.stats?.prefixHit ?? false) ms_first=\(first.stats?.prefillMilliseconds ?? 0) ms_second=\(second.stats?.prefillMilliseconds ?? 0)")
        #expect(first.stats?.prefixHit == false)
        #expect(second.stats?.prefixHit == true)
        #expect((second.stats?.prefillTokens ?? .max) < (first.stats?.prefillTokens ?? 0))
        #expect(first.text == second.text)
        engine.unload()
    }

    @Test("换 system 前缀不能误命中", .enabled(if: modelPath != nil))
    func prefixInvalidation() async throws {
        let engine = EngineCore()
        try await engine.load(ModelSpec(fileURL: URL(fileURLWithPath: Self.modelPath!),
                                        quant: "Q5_K_M", context: 512, thinkTags: false))
        let first = try await Self.run(engine, system: "你是一个离线中文助手。回答要自然、具体。",
                                       user: "请介绍一下杭州。")
        let changed = try await Self.run(engine, system: "你是一个数学老师。回答要逐步推导。",
                                         user: "请介绍一下杭州。")
        #expect(first.stats?.prefixHit == false)
        #expect(changed.stats?.prefixHit == false)
        engine.unload()
    }

    @Test("长 rubric system 的前缀收益", .enabled(if: modelPath != nil))
    func longPrefixBenefit() async throws {
        let engine = EngineCore()
        try await engine.load(ModelSpec(fileURL: URL(fileURLWithPath: Self.modelPath!),
                                        quant: "Q5_K_M", context: 2048, thinkTags: false))
        let system = String(repeating: "评分标准：每一步必须写出依据，并检查单位和符号。", count: 80)
        let first = try await Self.run(engine, system: system, user: "请解释这道题的评分标准。")
        let second = try await Self.run(engine, system: system, user: "请解释这道题的评分标准。")
        print("PREFIX_LONG first=\(first.stats?.prefillTokens ?? -1) second=\(second.stats?.prefillTokens ?? -1) hit=\(second.stats?.prefixHit ?? false) ms_first=\(first.stats?.prefillMilliseconds ?? 0) ms_second=\(second.stats?.prefillMilliseconds ?? 0)")
        #expect(second.stats?.prefixHit == true)
        #expect((second.stats?.prefillTokens ?? .max) < (first.stats?.prefillTokens ?? 0) / 2)
        engine.unload()
    }
}
