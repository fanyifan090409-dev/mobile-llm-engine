import Foundation
import Testing
@testable import EngineKit

@Suite("008 结构化记忆")
struct MemoryTests {

    @Test("SQLite 事实库写入/读取/删除/过期")
    func factStoreCRUD() throws {
        let store = try FactStore(path: ":memory:")
        let now = Date(timeIntervalSince1970: 1_700_000_000)
        let fact = try store.insert(Fact(subject: "user", predicate: "diet", value: "不吃辣",
                                          confidence: 0.98, createdAt: now))
        #expect(fact.id > 0)
        #expect(store.all(now: now).count == 1)
        try store.delete(id: fact.id)
        #expect(store.all(now: now).isEmpty)

        _ = try store.insert(Fact(subject: "user", predicate: "note", value: "临时",
                                   createdAt: now, expiresAt: now.addingTimeInterval(10)))
        #expect(store.all(now: now).count == 1)
        #expect(store.all(now: now.addingTimeInterval(11)).isEmpty)
    }

    @Test("只抽取显式记住，普通话不落库")
    func extractorGate() {
        let remembered = MemoryExtractor.proposal(from: "记住我不吃辣")
        #expect(remembered?.fact.predicate == "diet")
        #expect(remembered?.fact.value == "不吃辣")
        #expect(MemoryExtractor.proposal(from: "今晚吃什么推荐") == nil)
        #expect(MemoryExtractor.proposal(from: "记住我对花生过敏")?.fact.predicate == "allergy")
    }

    @Test("相关请求召回，不相关/低置信不注入")
    func recallPolicy() {
        let now = Date(timeIntervalSince1970: 1_700_000_000)
        let facts = [
            Fact(id: 1, subject: "user", predicate: "diet", value: "不吃辣", confidence: 0.98, createdAt: now),
            Fact(id: 2, subject: "user", predicate: "note", value: "低置信", confidence: 0.4, createdAt: now),
        ]
        let prompt = MemoryContextBuilder.build(query: "今晚吃什么推荐", facts: facts, now: now)
        #expect(prompt?.contains("不吃辣") == true)
        #expect(prompt?.contains("低置信") == false)
        #expect(MemoryContextBuilder.build(query: "帮我写一段 Python", facts: facts, now: now) == nil)
        #expect(prompt!.count <= 200)
    }

    @Test("删除后不再召回")
    func deleteStopsRecall() throws {
        let store = try FactStore(path: ":memory:")
        let fact = try store.insert(Fact(subject: "user", predicate: "diet", value: "不吃辣"))
        #expect(MemoryContextBuilder.build(query: "晚饭吃什么", facts: store.all()) != nil)
        try store.delete(id: fact.id)
        #expect(MemoryContextBuilder.build(query: "晚饭吃什么", facts: store.all()) == nil)
    }
}
