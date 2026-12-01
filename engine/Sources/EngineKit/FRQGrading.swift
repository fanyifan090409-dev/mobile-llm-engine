import Foundation

// FRQ 判分层 v1：LLM 只抽取/对齐证据，引擎按 rubric 算分。
//
// 核心语义：
// - 五态：met / partial / notShown / wrong / needsHuman；
// - 跳步 = notShown（过程分 0，但不判错），最终答案对仍拿答案分；
// - 主观项/无法自动验证 = needsHuman（暂不计分，证书标“需复核”）；
// - 只对已验证的得分点签发确定分。

public enum CriterionKind: String, Codable, Sendable {
    case numeric
    case symbolic
    case conceptual
    case justification
    case presentation
}

public enum EvidenceTarget: String, Codable, Sendable {
    case steps
    case finalAnswer
    case any
}

public enum CriterionStatus: String, Codable, Sendable {
    case met
    case partial
    case notShown
    case wrong
    case needsHuman
}

public enum CertificateLevel: String, Codable, Sendable {
    case verified
    case partial
    case needsReview
    case insufficientEvidence
}

public struct RubricCriterion: Codable, Sendable, Identifiable {
    public var id: String
    public var kind: CriterionKind
    public var title: String
    public var maxPoints: Double
    /// numeric/symbolic 用：标准表达式/值
    public var expectedExpression: String?
    /// conceptual/justification/presentation 用：证据关键词
    public var keywords: [String]?
    public var evidenceTarget: EvidenceTarget
    /// 真主观项：直接交老师复核，不硬判
    public var requiresManualReview: Bool
    /// 前置 criterion；缺失时只提示跳步，不把后续判错
    public var dependsOn: [String]

    public init(id: String,
                kind: CriterionKind,
                title: String,
                maxPoints: Double,
                expectedExpression: String? = nil,
                keywords: [String]? = nil,
                evidenceTarget: EvidenceTarget = .any,
                requiresManualReview: Bool = false,
                dependsOn: [String] = []) {
        self.id = id
        self.kind = kind
        self.title = title
        self.maxPoints = maxPoints
        self.expectedExpression = expectedExpression
        self.keywords = keywords
        self.evidenceTarget = evidenceTarget
        self.requiresManualReview = requiresManualReview
        self.dependsOn = dependsOn
    }
}

public struct FRQRubric: Codable, Sendable {
    public var id: String
    public var title: String
    public var criteria: [RubricCriterion]

    public var maxPoints: Double {
        criteria.reduce(0) { $0 + $1.maxPoints }
    }

    public init(id: String, title: String, criteria: [RubricCriterion]) {
        self.id = id
        self.title = title
        self.criteria = criteria
    }
}

public struct StudentStep: Codable, Sendable, Identifiable {
    public var id: String
    public var text: String
    public var expressions: [String]

    public init(id: String, text: String, expressions: [String] = []) {
        self.id = id
        self.text = text
        self.expressions = expressions
    }
}

public struct StudentSolution: Codable, Sendable {
    public var steps: [StudentStep]
    public var finalAnswer: String?

    public init(steps: [StudentStep], finalAnswer: String? = nil) {
        self.steps = steps
        self.finalAnswer = finalAnswer
    }
}

public enum VerificationOutcome: String, Codable, Sendable {
    case verified
    case refuted
    case unknown
}

public struct VerificationResult: Codable, Sendable {
    public var outcome: VerificationOutcome
    public var detail: String

    public init(outcome: VerificationOutcome, detail: String = "") {
        self.outcome = outcome
        self.detail = detail
    }
}

/// v1 用文本对拍；后续注入 CAS/SymPy 实现，不改判分器语义。
public protocol StepVerifier: Sendable {
    func verify(student: String, expected: String) -> VerificationResult
}

public struct NormalizedTextVerifier: StepVerifier {
    public init() {}

    public func verify(student: String, expected: String) -> VerificationResult {
        let lhs = Self.normalize(student)
        let rhs = Self.normalize(expected)
        return VerificationResult(outcome: lhs == rhs ? .verified : .refuted,
                                  detail: lhs == rhs ? "文本一致" : "文本不一致")
    }

    private static func normalize(_ value: String) -> String {
        value.replacingOccurrences(of: " ", with: "")
            .replacingOccurrences(of: "　", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

public struct CriterionResult: Codable, Sendable, Identifiable {
    public var criterionID: String
    public var title: String
    public var status: CriterionStatus
    public var awardedPoints: Double
    public var maxPoints: Double
    public var evidence: String
    public var reason: String

    public var id: String { criterionID }

    public init(criterionID: String,
                title: String,
                status: CriterionStatus,
                awardedPoints: Double,
                maxPoints: Double,
                evidence: String,
                reason: String) {
        self.criterionID = criterionID
        self.title = title
        self.status = status
        self.awardedPoints = awardedPoints
        self.maxPoints = maxPoints
        self.evidence = evidence
        self.reason = reason
    }
}

public struct GradingReport: Codable, Sendable {
    public var rubricID: String
    public var results: [CriterionResult]
    public var awardedPoints: Double
    public var maxPoints: Double
    public var certificate: CertificateLevel
    public var missingPrerequisites: [String]
    /// 给老师/学生直接看的中文摘要，不暴露内部状态码
    public var humanSummary: [String]

    public init(rubricID: String,
                results: [CriterionResult],
                awardedPoints: Double,
                maxPoints: Double,
                certificate: CertificateLevel,
                missingPrerequisites: [String],
                humanSummary: [String]) {
        self.rubricID = rubricID
        self.results = results
        self.awardedPoints = awardedPoints
        self.maxPoints = maxPoints
        self.certificate = certificate
        self.missingPrerequisites = missingPrerequisites
        self.humanSummary = humanSummary
    }
}

public struct RubricGrader: Sendable {
    private let verifier: any StepVerifier

    public init(verifier: any StepVerifier = NormalizedTextVerifier()) {
        self.verifier = verifier
    }

    public func grade(rubric: FRQRubric, solution: StudentSolution) -> GradingReport {
        var results: [CriterionResult] = []
        var statusByID: [String: CriterionStatus] = [:]

        for criterion in rubric.criteria {
            let result = evaluate(criterion, solution: solution)
            results.append(result)
            statusByID[criterion.id] = result.status
        }

        // 依赖只用于提示“跳步”，不把后续项判错；例如缺差值步骤，商仍可独立验证。
        var missing: [String] = []
        for criterion in rubric.criteria {
            for dependency in criterion.dependsOn {
                guard let status = statusByID[dependency] else { continue }
                if status == .notShown || status == .wrong || status == .needsHuman {
                    missing.append(dependency)
                }
            }
        }
        let missingUnique = Array(Set(missing)).sorted()

        let awarded = results.reduce(0) { $0 + $1.awardedPoints }
        let certificate = certificateLevel(rubric: rubric, results: results, statusByID: statusByID)
        let summary = humanSummary(results: results,
                                   awarded: awarded,
                                   maxPoints: rubric.maxPoints,
                                   certificate: certificate,
                                   missing: missingUnique)

        return GradingReport(rubricID: rubric.id,
                             results: results,
                             awardedPoints: awarded,
                             maxPoints: rubric.maxPoints,
                             certificate: certificate,
                             missingPrerequisites: missingUnique,
                             humanSummary: summary)
    }

    private func evaluate(_ criterion: RubricCriterion, solution: StudentSolution) -> CriterionResult {
        if criterion.requiresManualReview {
            return makeResult(criterion, status: .needsHuman, points: 0,
                              evidence: "", reason: "主观项，需老师复核")
        }

        if let expected = criterion.expectedExpression, !expected.isEmpty {
            let candidates = evidenceCandidates(criterion, solution: solution)
            guard !candidates.isEmpty else {
                return makeResult(criterion, status: .notShown, points: 0,
                                  evidence: "", reason: "未找到相关步骤或答案")
            }

            var sawUnknown = false
            for candidate in candidates {
                let verification = verifier.verify(student: candidate, expected: expected)
                switch verification.outcome {
                case .verified:
                    return makeResult(criterion, status: .met, points: criterion.maxPoints,
                                      evidence: candidate, reason: verification.detail)
                case .refuted:
                    continue
                case .unknown:
                    sawUnknown = true
                }
            }

            if sawUnknown {
                return makeResult(criterion, status: .needsHuman, points: 0,
                                  evidence: candidates.joined(separator: " | "),
                                  reason: "无法自动验证")
            }
            return makeResult(criterion, status: .wrong, points: 0,
                              evidence: candidates.joined(separator: " | "),
                              reason: "有相关表达但验证不一致")
        }

        if let keywords = criterion.keywords, !keywords.isEmpty {
            let text = allText(solution)
            let hits = keywords.filter { text.localizedCaseInsensitiveContains($0) }
            if hits.count == keywords.count {
                return makeResult(criterion, status: .met, points: criterion.maxPoints,
                                  evidence: hits.joined(separator: "、"), reason: "证据齐全")
            }
            if !hits.isEmpty {
                return makeResult(criterion, status: .partial, points: criterion.maxPoints / 2,
                                  evidence: hits.joined(separator: "、"), reason: "部分证据")
            }
            return makeResult(criterion, status: .notShown, points: 0,
                              evidence: "", reason: "未找到证据关键词")
        }

        return makeResult(criterion, status: .needsHuman, points: 0,
                          evidence: "", reason: "rubric 未配置自动验证规则")
    }

    private func evidenceCandidates(_ criterion: RubricCriterion, solution: StudentSolution) -> [String] {
        let stepExpressions = solution.steps.flatMap { $0.expressions }
        switch criterion.evidenceTarget {
        case .steps:
            return stepExpressions
        case .finalAnswer:
            return solution.finalAnswer.map { [$0] } ?? []
        case .any:
            return stepExpressions + (solution.finalAnswer.map { [$0] } ?? [])
        }
    }

    private func allText(_ solution: StudentSolution) -> String {
        var parts = solution.steps.map { "\($0.text) \($0.expressions.joined(separator: " "))" }
        if let finalAnswer = solution.finalAnswer, !finalAnswer.isEmpty {
            parts.append(finalAnswer)
        }
        return parts.joined(separator: "\n")
    }

    private func certificateLevel(rubric: FRQRubric,
                                  results: [CriterionResult],
                                  statusByID: [String: CriterionStatus]) -> CertificateLevel {
        if results.contains(where: { $0.status == .needsHuman }) {
            return .needsReview
        }
        if let finalCriterion = rubric.criteria.first(where: { $0.evidenceTarget == .finalAnswer }),
           let finalStatus = statusByID[finalCriterion.id],
           finalStatus == .notShown || finalStatus == .wrong {
            return .insufficientEvidence
        }
        if results.allSatisfy({ $0.status == .met }) {
            return .verified
        }
        return .partial
    }

    private func makeResult(_ criterion: RubricCriterion,
                            status: CriterionStatus,
                            points: Double,
                            evidence: String,
                            reason: String) -> CriterionResult {
        CriterionResult(criterionID: criterion.id,
                        title: criterion.title,
                        status: status,
                        awardedPoints: points,
                        maxPoints: criterion.maxPoints,
                        evidence: evidence,
                        reason: reason)
    }

    private func humanSummary(results: [CriterionResult],
                              awarded: Double,
                              maxPoints: Double,
                              certificate: CertificateLevel,
                              missing: [String]) -> [String] {
        var lines = results.map { result -> String in
            switch result.status {
            case .met:
                return "\(result.title)：通过（+\(format(result.awardedPoints)) 分）"
            case .partial:
                return "\(result.title)：部分通过（+\(format(result.awardedPoints)) 分），证据不完整。"
            case .notShown:
                return "\(result.title)：未展示，不判错（0 分）；如果是跳步，可补步骤或交老师复核。"
            case .wrong:
                return "\(result.title)：错误（0 分），与标准不一致。"
            case .needsHuman:
                return "\(result.title)：需要老师复核（暂不计分）。"
            }
        }
        if !missing.isEmpty {
            lines.append("跳步提示：缺少 \(missing.joined(separator: "、")) 的中间步骤，相关过程分未给。")
        }
        lines.append("合计：已验证 \(format(awarded))/\(format(maxPoints)) 分；证书状态：\(certificateText(certificate))。")
        return lines
    }

    private func format(_ value: Double) -> String {
        if value.rounded() == value {
            return String(Int(value))
        }
        return String(format: "%.1f", value)
    }

    private func certificateText(_ level: CertificateLevel) -> String {
        switch level {
        case .verified: return "已验证"
        case .partial: return "部分验证"
        case .needsReview: return "需老师复核"
        case .insufficientEvidence: return "证据不足"
        }
    }
}