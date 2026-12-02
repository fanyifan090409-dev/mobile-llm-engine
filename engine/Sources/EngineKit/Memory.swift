import Foundation

public struct MemoryProposal: Equatable, Sendable {
    public let fact: Fact
    public let confirmation: String

    public init(fact: Fact, confirmation: String) {
        self.fact = fact
        self.confirmation = confirmation
    }
}

/// 008：只从显式“记住…”中抽取事实；不自动持久化普通聊天。
public enum MemoryExtractor {
    public static func proposal(from text: String, now: Date = Date()) -> MemoryProposal? {
        let raw = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard let marker = ["帮我记住", "请记住", "记一下", "记住", "remember"].first(where: { raw.contains($0) }) else {
            return nil
        }
        var body = raw.replacingOccurrences(of: marker, with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
        body = body.trimmingCharacters(in: CharacterSet(charactersIn: "，。！？、：:,.!? "))
        guard !body.isEmpty, body.count <= 80 else { return nil }

        let fact: Fact
        if body.contains("不吃辣") || body.contains("不能吃辣") || body.contains("怕辣") {
            fact = Fact(subject: "user", predicate: "diet", value: "不吃辣",
                        source: "explicit", confidence: 0.98, createdAt: now)
        } else if let match = firstMatch(pattern: #"(?:对|吃)(.+?)过敏"#, in: body) {
            fact = Fact(subject: "user", predicate: "allergy", value: match,
                        source: "explicit", confidence: 0.98, createdAt: now)
        } else if body.contains("生日") {
            fact = Fact(subject: "user", predicate: "birthday", value: body,
                        source: "explicit", confidence: 0.9, createdAt: now)
        } else if body.contains("住在") || body.contains("家在") {
            fact = Fact(subject: "user", predicate: "location", value: body,
                        source: "explicit", confidence: 0.85, createdAt: now)
        } else if body.contains("喜欢") || body.contains("爱吃") || body.contains("爱喝") || body.contains("讨厌") {
            fact = Fact(subject: "user", predicate: "preference", value: body,
                        source: "explicit", confidence: 0.85, createdAt: now)
        } else {
            fact = Fact(subject: "user", predicate: "note", value: body,
                        source: "explicit", confidence: 0.8, createdAt: now)
        }
        return MemoryProposal(fact: fact, confirmation: "要记住「\(fact.value)」吗？")
    }

    private static func firstMatch(pattern: String, in text: String) -> String? {
        guard let regex = try? NSRegularExpression(pattern: pattern),
              let match = regex.firstMatch(in: text, range: NSRange(text.startIndex..., in: text)),
              match.numberOfRanges > 1,
              let range = Range(match.range(at: 1), in: text) else { return nil }
        let value = String(text[range]).trimmingCharacters(in: .whitespacesAndNewlines)
        return value.isEmpty ? nil : value
    }
}

public enum MemorySettings {
    public static var isEnabled = true
}

/// 只注入与当前问题相关、置信度足够、未过期的事实；不相关不注入。
public enum MemoryContextBuilder {
    private static let predicateCues: [String: [String]] = [
        "diet": ["吃", "餐", "饭", "菜", "辣", "food", "外卖", "忌口"],
        "allergy": ["过敏", "吃", "餐", "food"],
        "preference": ["喜欢", "推荐", "爱好", "prefer"],
        "birthday": ["生日", "出生", "birthday"],
        "location": ["住", "地址", "哪里", "城市", "location"],
        "note": ["记得", "之前说", "remember"],
    ]

    public static func build(query: String, facts: [Fact], now: Date = Date(),
                             maxFacts: Int = 3, maxChars: Int = 200) -> String? {
        guard MemorySettings.isEnabled, !query.isEmpty else { return nil }
        var selected: [Fact] = []
        for fact in facts {
            guard fact.confidence >= 0.7 else { continue }
            if let expires = fact.expiresAt, expires <= now { continue }
            if matches(query: query, fact: fact) {
                selected.append(fact)
                if selected.count >= maxFacts { break }
            }
        }
        guard !selected.isEmpty else { return nil }
        var lines: [String] = ["长期记忆（仅用于本次回答，不要编造未列出的事实）："]
        for fact in selected {
            let line = "- 用户\(fact.predicate)：\(fact.value)"
            if lines.joined(separator: "\n").count + line.count > maxChars { break }
            lines.append(line)
        }
        return lines.count > 1 ? lines.joined(separator: "\n") : nil
    }

    private static func matches(query: String, fact: Fact) -> Bool {
        let lower = query.lowercased()
        if let cues = predicateCues[fact.predicate], cues.contains(where: { lower.contains($0) }) {
            return true
        }
        let value = fact.value.lowercased()
        if value.count >= 2 && lower.contains(value) { return true }
        // 中文按 2-gram 做轻量匹配，避免引入向量库
        let chars = Array(value)
        if chars.count >= 2 {
            for i in 0..<(chars.count - 1) {
                let gram = String(chars[i...i + 1])
                if lower.contains(gram) { return true }
            }
        }
        return false
    }
}
