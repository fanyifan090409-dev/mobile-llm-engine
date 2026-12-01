import Foundation

// 真实 FRQ 是多小问（A/B/C/D）；单 final_answer 会丢答案。
// 这个模型只描述结构，不改变已有 StudentSolution/RubricGrader 语义。
public struct FRQPartExtraction: Codable, Sendable, Identifiable {
    public var part: String
    public var steps: [StudentStep]
    public var finalAnswer: String?

    public var id: String { part }

    public init(part: String, steps: [StudentStep] = [], finalAnswer: String? = nil) {
        self.part = part.uppercased()
        self.steps = steps
        self.finalAnswer = finalAnswer
    }

    enum CodingKeys: String, CodingKey {
        case part
        case steps
        case finalAnswer = "final_answer"
    }
}

public struct FRQMultiPartExtraction: Codable, Sendable {
    public var parts: [FRQPartExtraction]

    public init(parts: [FRQPartExtraction] = []) {
        self.parts = parts
    }

    public func part(_ id: String) -> FRQPartExtraction? {
        parts.first { $0.part.caseInsensitiveCompare(id) == .orderedSame }
    }
}