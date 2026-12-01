import Testing
import Foundation
import CLLaMA
@testable import EngineKit

// GBNF 约束采样：语法能被 llama.cpp 解析、确实进采样链、非法语法要抛错
@Suite("GBNF 约束采样")
struct GrammarConstraintTests {

    private static var hasModel: Bool {
        guard let path = ProcessInfo.processInfo.environment["ENGINEKIT_TEST_MODEL"] else { return false }
        return FileManager.default.fileExists(atPath: path)
    }

    @Test("FRQ 抽取语法：解析 + 进链 + 非法语法拒绝", .enabled(if: hasModel))
    func grammarInitAndMasking() throws {
        let path = ProcessInfo.processInfo.environment["ENGINEKIT_TEST_MODEL"]!
        CLLaMABackend.ensureInitialized()
        let model = try ModelHandle.load(fileURL: URL(fileURLWithPath: path), nGPU: -1)
        let ctx = try model.makeContext(context: 512, batch: 512, threads: 2, threadsBatch: 2)
        let url = Bundle.module.url(forResource: "frq_extract", withExtension: "gbnf")!
        let grammar = try String(contentsOf: url, encoding: .utf8)

        let sampler = try SamplerHandle.chain(vocab: ctx.vocab, temperature: 0, seed: 42, grammar: grammar)
        // 基础链 4 个（penalties/temp/top_p/dist）+ grammar = 5
        #expect(llama_sampler_chain_n(sampler.sampler) == 5)

        // 首 token 必须落在 root 的 `{` 上；给一句无关 prompt 也能验证 mask 生效
        let prompt = try model.tokenize("只输出 JSON。")
        try ctx.decode(tokens: prompt)
        let token = sampler.sample(ctx)
        #expect(token >= 0)
        #expect(model.piece(token).contains("{"), "grammar 应强制首 token 为 {")

        #expect(throws: CLLaMAError.self) {
            _ = try SamplerHandle.chain(vocab: ctx.vocab, temperature: 0, grammar: "root ::= (")
        }
    }
}