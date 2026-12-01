import Testing
import Foundation
import CLLaMA
@testable import EngineKit

// P0-1 回归：temp<=0 必须是真贪心（llama_sampler_init_greedy），而不是「temp(0)+top_p+dist」的假贪心。
// 两条独立断言：
//   ① 链结构——没有 temp/top-p/dist，选择器直接是 greedy，penalties（和 grammar）仍在前；
//   ② 行为——同 prompt 两轮生成逐 token id 完全一致，且换 seed 也不变（greedy 不消耗 RNG）。
// 模型路径经 ENGINEKIT_TEST_MODEL 注入（gate.sh 在本机产物存在时自动设置），没有则跳过
@Suite("贪心采样（temp=0）")
struct GreedySamplerTests {

    private static var modelPath: String? {
        guard let path = ProcessInfo.processInfo.environment["ENGINEKIT_TEST_MODEL"],
              FileManager.default.fileExists(atPath: path) else { return nil }
        return path
    }

    // 链内子采样器名（llama.cpp 里的 name 可能带 +/- 的 backend 前缀，按后缀匹配）
    private static func chainNames(_ handle: SamplerHandle) -> [String] {
        (0..<llama_sampler_chain_n(handle.sampler)).map { i in
            guard let sub = llama_sampler_chain_get(handle.sampler, i),
                  let name = llama_sampler_name(sub) else { return "" }
            return String(cString: name)
        }
    }

    private static func makeContext() throws -> (ModelHandle, ContextHandle) {
        let path = Self.modelPath!
        CLLaMABackend.ensureInitialized()
        let model = try ModelHandle.load(fileURL: URL(fileURLWithPath: path), nGPU: -1)
        let ctx = try model.makeContext(context: 512, batch: 512, threads: 2, threadsBatch: 2)
        return (model, ctx)
    }

    // 带 grammar 的多轮链：旧实现是 5 个（penalties/grammar/temp/top_p/dist），新实现 3 个（penalties/grammar/greedy）
    @Test("temp=0 链 = penalties + [grammar] + greedy", .enabled(if: modelPath != nil))
    func greedyChainTopology() throws {
        let (_, ctx) = try Self.makeContext()

        let plain = try SamplerHandle.chain(vocab: ctx.vocab, temperature: 0, seed: 42)
        #expect(Self.chainNames(plain) == ["penalties", "greedy"])

        let url = Bundle.module.url(forResource: "frq_extract", withExtension: "gbnf")!
        let grammar = try String(contentsOf: url, encoding: .utf8)
        let constrained = try SamplerHandle.chain(vocab: ctx.vocab, temperature: 0, seed: 42, grammar: grammar)
        #expect(Self.chainNames(constrained) == ["penalties", "grammar", "greedy"])

        // temp>0 保持原链：temp → top-p → dist
        let sampled = try SamplerHandle.chain(vocab: ctx.vocab, temperature: 0.7, seed: 42)
        #expect(Self.chainNames(sampled) == ["penalties", "temp", "top-p", "dist"])

        // 负数温度同样按贪心处理（旧链 temp<0 也是「非最大 logit 置 -inf」的退化 argmax）
        let negative = try SamplerHandle.chain(vocab: ctx.vocab, temperature: -0.5, seed: 42)
        #expect(Self.chainNames(negative) == ["penalties", "greedy"])
    }

    @Test("同 prompt 两轮逐 token 一致、与 seed 无关、与旧链等价", .enabled(if: modelPath != nil))
    func greedyIsDeterministic() throws {
        let (model, ctx) = try Self.makeContext()
        let prompt = try model.tokenize("你是手机助手。用一句话介绍北京。")
        #expect(!prompt.isEmpty)

        // 每轮独立 sampler（penalties 状态从头计），同 prompt、同 seed 连续两次
        func run(seed: UInt32, maxTokens: Int = 16) throws -> [llama_token] {
            ctx.clearMemory()
            let sampler = try SamplerHandle.chain(vocab: ctx.vocab, temperature: 0, seed: seed)
            try ctx.decode(tokens: prompt)
            var ids: [llama_token] = []
            for _ in 0..<maxTokens {
                let token = sampler.sample(ctx)
                if model.isEog(token) { break }
                ids.append(token)
                try ctx.decode(tokens: [token])
            }
            return ids
        }

        // 旧链复刻（P0-1 之前的生产链）：penalties → temp(0) → top_p(0.9) → dist(seed)
        func runLegacy(seed: UInt32, maxTokens: Int = 16) throws -> [llama_token] {
            ctx.clearMemory()
            let chain = llama_sampler_chain_init(llama_sampler_chain_default_params())!
            defer { llama_sampler_free(chain) }
            llama_sampler_chain_add(chain, llama_sampler_init_penalties(llama_vocab_n_tokens(ctx.vocab), 64, 1.1, 0, 0))
            llama_sampler_chain_add(chain, llama_sampler_init_temp(0))
            llama_sampler_chain_add(chain, llama_sampler_init_top_p(0.9, 1))
            llama_sampler_chain_add(chain, llama_sampler_init_dist(seed))
            try ctx.decode(tokens: prompt)
            var ids: [llama_token] = []
            for _ in 0..<maxTokens {
                let token = llama_sampler_sample(chain, ctx.ctx, -1)
                if model.isEog(token) { break }
                ids.append(token)
                try ctx.decode(tokens: [token])
            }
            return ids
        }

        let first = try run(seed: 42)
        let second = try run(seed: 42)
        #expect(!first.isEmpty, "贪心至少应生成 1 个 token")
        #expect(first == second, "同 prompt 同 seed 两次贪心输出必须逐 token 一致：\(first) vs \(second)")

        // greedy 不碰 RNG：换 seed 输出不变。旧链 dist(seed) 在这里会分叉
        let other = try run(seed: 7)
        #expect(other == first, "贪心与 seed 无关：\(first) vs \(other)")

        // 与 P0-1 之前的旧链对拍：输出必须逐 token 相同（只砍成本，不改语义）
        let legacy = try runLegacy(seed: 42)
        #expect(legacy == first, "贪心链与旧链输出必须一致：\(first) vs \(legacy)")
    }
}
