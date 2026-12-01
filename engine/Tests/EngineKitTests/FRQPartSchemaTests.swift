import Testing
import Foundation
import CLLaMA
@testable import EngineKit

private let hasTestModel: Bool = {
    guard let path = ProcessInfo.processInfo.environment["ENGINEKIT_TEST_MODEL"] else { return false }
    return FileManager.default.fileExists(atPath: path)
}()

@Test("part-level JSON 可解码")
func partLevelJSONDecodes() throws {
    let json = """
    {"parts":[
      {"part":"A","steps":[{"id":"s1","text":"按步骤计算","expressions":["0.2"]}],"final_answer":"2.778"},
      {"part":"B","steps":[],"final_answer":null}
    ]}
    """.data(using: .utf8)!
    let value = try JSONDecoder().decode(FRQMultiPartExtraction.self, from: json)
    #expect(value.parts.count == 2)
    #expect(value.part("a")?.finalAnswer == "2.778")
    #expect(value.part("B")?.steps.isEmpty == true)
}

@Test("part-level GBNF 可解析", .enabled(if: hasTestModel))
func partLevelGrammarParses() throws {
    let path = ProcessInfo.processInfo.environment["ENGINEKIT_TEST_MODEL"]!
    CLLaMABackend.ensureInitialized()
    let model = try ModelHandle.load(fileURL: URL(fileURLWithPath: path), nGPU: -1)
    let ctx = try model.makeContext(context: 512, batch: 512, threads: 2, threadsBatch: 2)
    let url = Bundle.module.url(forResource: "frq_extract_parts", withExtension: "gbnf")!
    let grammar = try String(contentsOf: url, encoding: .utf8)
    let sampler = try SamplerHandle.chain(vocab: ctx.vocab, temperature: 0, seed: 42, grammar: grammar)
    #expect(llama_sampler_chain_n(sampler.sampler) == 3)  // penalties + grammar + greedy（temp=0）
}