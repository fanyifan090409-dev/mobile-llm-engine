import Foundation
import Testing
import CLLaMA
@testable import EngineKit

@Suite("006 ngram 投机")
struct NgramSpeculationTests {

    private static var modelPath: String? {
        guard let path = ProcessInfo.processInfo.environment["ENGINEKIT_TEST_MODEL"],
              FileManager.default.fileExists(atPath: path) else { return nil }
        return path
    }

    @Test("ngram 草稿：从历史匹配点复制后续 token")
    func draftLookup() {
        let history: [llama_token] = [99, 7, 8, 9, 10, 11, 12, 7, 8]
        let draft = NgramDrafter.draft(history: history, sampled: 9,
                                       ngramSize: 3, maxDraft: 3)
        #expect(draft == [10, 11, 12])
        #expect(NgramDrafter.draft(history: [1, 2, 3], sampled: 4,
                                   ngramSize: 3, maxDraft: 3).isEmpty)
    }

    private static func run(_ engine: EngineCore, speculation: SpeculationMode,
                            temperature: Double = 0, maxTokens: Int = 16) async throws
        -> (text: String, stats: TokenEvent.Stats?) {
        var text = ""
        var stats: TokenEvent.Stats?
        let request = GenerationRequest(
            messages: [Message(role: "system", content: "你是一个离线中文助手，回答自然、具体。"),
                       Message(role: "user", content: "请介绍一下杭州，并说三点推荐。")],
            maxTokens: maxTokens, temperature: temperature,
            speed: .balanced, speculation: speculation)
        for try await event in engine.generate(request) {
            switch event {
            case .token(let piece): text += piece
            case .stats(let value): stats = value
            case .toolCall: break
            }
        }
        return (text, stats)
    }

    @Test("贪心 off 与 ngram 输出一致", .enabled(if: modelPath != nil))
    func greedyEquivalence() async throws {
        let engine = EngineCore()
        try await engine.load(ModelSpec(fileURL: URL(fileURLWithPath: Self.modelPath!),
                                        quant: "Q5_K_M", context: 1024, thinkTags: false))
        let off = try await Self.run(engine, speculation: .off)
        let ngram = try await Self.run(engine, speculation: .ngram)
        print("NGRAM_STATS proposed=\(ngram.stats?.draftProposed ?? -1) accepted=\(ngram.stats?.draftAccepted ?? -1) text_equal=\(off.text == ngram.text)")
        #expect(ngram.stats?.speculation == "ngram")
        #expect(off.text == ngram.text)
        engine.unload()
    }

    @Test("非贪心/工具不启用 ngram", .enabled(if: modelPath != nil))
    func guards() async throws {
        let engine = EngineCore()
        try await engine.load(ModelSpec(fileURL: URL(fileURLWithPath: Self.modelPath!),
                                        quant: "Q5_K_M", context: 1024, thinkTags: false))
        let hot = try await Self.run(engine, speculation: .ngram, temperature: 0.7, maxTokens: 4)
        #expect(hot.stats?.speculation == "off")
        #expect((hot.stats?.draftProposed ?? 0) == 0)
        engine.unload()
    }

    @Test("重复模板能产生 draft 且输出一致", .enabled(if: modelPath != nil))
    func repeatedPatternDraft() async throws {
        let engine = EngineCore()
        try await engine.load(ModelSpec(fileURL: URL(fileURLWithPath: Self.modelPath!),
                                        quant: "Q5_K_M", context: 1024, thinkTags: false))
        func run(_ mode: SpeculationMode) async throws -> (String, TokenEvent.Stats?) {
            var text = ""
            var stats: TokenEvent.Stats?
            let request = GenerationRequest(
                messages: [Message(role: "system", content: "你是一个中文助手。请按用户要求重复句子。"),
                           Message(role: "user", content: "请连续输出：苹果香蕉苹果香蕉苹果香蕉苹果香蕉苹果香蕉。")],
                maxTokens: 64, temperature: 0, speed: .balanced, speculation: mode)
            for try await event in engine.generate(request) {
                switch event {
                case .token(let piece): text += piece
                case .stats(let value): stats = value
                case .toolCall: break
                }
            }
            return (text, stats)
        }
        let off = try await run(.off)
        let ngram = try await run(.ngram)
        print("NGRAM_REPEAT proposed=\(ngram.1?.draftProposed ?? -1) accepted=\(ngram.1?.draftAccepted ?? -1) equal=\(off.0 == ngram.0) off_tps=\(off.1?.tokensPerSecond ?? 0) ngram_tps=\(ngram.1?.tokensPerSecond ?? 0)")
        #expect(off.0 == ngram.0)
        #expect((ngram.1?.draftProposed ?? 0) > 0)
        engine.unload()
    }
}
