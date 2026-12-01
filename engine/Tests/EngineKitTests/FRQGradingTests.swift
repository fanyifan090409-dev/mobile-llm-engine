import Testing
import Foundation
@testable import EngineKit

private struct MockStepVerifier: StepVerifier {
    let accepted: Set<String>

    func verify(student: String, expected: String) -> VerificationResult {
        let key = "\(student)|\(expected)"
        return VerificationResult(outcome: accepted.contains(key) ? .verified : .refuted,
                                  detail: accepted.contains(key) ? "mock verified" : "mock refuted")
    }
}

private struct MockUnknownVerifier: StepVerifier {
    func verify(student: String, expected: String) -> VerificationResult {
        VerificationResult(outcome: .unknown, detail: "mock unknown")
    }
}

@Suite("FRQ 判分层 v1")
struct FRQGradingTests {
    private func verifier() -> MockStepVerifier {
        MockStepVerifier(accepted: ["0.2|0.2", "0.0323|0.0323"])
    }

    private func rubric(includeExplain: Bool = false, includeManual: Bool = false) -> FRQRubric {
        var criteria: [RubricCriterion] = [
            RubricCriterion(id: "diff", kind: .symbolic, title: "差值", maxPoints: 1,
                            expectedExpression: "0.2", evidenceTarget: .steps),
            RubricCriterion(id: "quotient", kind: .symbolic, title: "商与单位", maxPoints: 1,
                            expectedExpression: "0.0323", evidenceTarget: .steps,
                            dependsOn: ["diff"]),
            RubricCriterion(id: "answer", kind: .numeric, title: "最终答案", maxPoints: 2,
                            expectedExpression: "0.0323", evidenceTarget: .finalAnswer),
        ]
        if includeExplain {
            criteria.append(RubricCriterion(id: "explain", kind: .justification, title: "解释",
                                            maxPoints: 1, keywords: ["厘米/厘米", "单位"],
                                            evidenceTarget: .any))
        }
        if includeManual {
            criteria.append(RubricCriterion(id: "manual", kind: .justification, title: "建模说明",
                                            maxPoints: 1, requiresManualReview: true))
        }
        return FRQRubric(id: "2022-Q1-A", title: "平均变化率", criteria: criteria)
    }

    private func fullSolution() -> StudentSolution {
        StudentSolution(
            steps: [StudentStep(id: "s1", text: "差值 0.2，单位：厘米/厘米",
                                expressions: ["0.2", "0.0323"])],
            finalAnswer: "0.0323")
    }

    @Test("完整解答：全 met，verified")
    func fullCredit() {
        let report = RubricGrader(verifier: verifier())
            .grade(rubric: rubric(includeExplain: true), solution: fullSolution())
        #expect(report.results.allSatisfy { $0.status == .met })
        #expect(report.awardedPoints == 5)
        #expect(report.certificate == .verified)
        #expect(report.humanSummary.contains { $0.contains("通过") })
    }

    @Test("跳步：只给最终答案，过程 notShown，不判错")
    func jumpStep() {
        let solution = StudentSolution(steps: [], finalAnswer: "0.0323")
        let report = RubricGrader(verifier: verifier())
            .grade(rubric: rubric(), solution: solution)
        #expect(report.results.first { $0.criterionID == "answer" }?.status == .met)
        #expect(report.results.first { $0.criterionID == "diff" }?.status == .notShown)
        #expect(report.results.first { $0.criterionID == "quotient" }?.status == .notShown)
        #expect(report.awardedPoints == 2)
        #expect(report.certificate == .partial)
        #expect(report.missingPrerequisites.contains("diff"))
        #expect(report.humanSummary.contains { $0.contains("未展示") })
        #expect(report.humanSummary.contains { $0.contains("跳步提示") })
    }

    @Test("错答案：wrong，证据不足")
    func wrongAnswer() {
        let solution = StudentSolution(
            steps: [StudentStep(id: "s1", text: "差值 0.2",
                                expressions: ["0.2", "0.0328"])],
            finalAnswer: "0.0328")
        let report = RubricGrader(verifier: verifier())
            .grade(rubric: rubric(), solution: solution)
        #expect(report.results.first { $0.criterionID == "diff" }?.status == .met)
        #expect(report.results.first { $0.criterionID == "quotient" }?.status == .wrong)
        #expect(report.results.first { $0.criterionID == "answer" }?.status == .wrong)
        #expect(report.awardedPoints == 1)
        #expect(report.certificate == .insufficientEvidence)
        #expect(report.humanSummary.contains { $0.contains("错误") })
    }

    @Test("主观项：needsHuman，证书 needsReview")
    func subjectiveNeedsReview() {
        let report = RubricGrader(verifier: verifier())
            .grade(rubric: rubric(includeManual: true), solution: fullSolution())
        #expect(report.results.first { $0.criterionID == "manual" }?.status == .needsHuman)
        #expect(report.certificate == .needsReview)
        #expect(report.awardedPoints == 4)
        #expect(report.maxPoints == 5)
        #expect(report.humanSummary.contains { $0.contains("需要老师复核") })
    }

    @Test("关键词部分命中：partial，半分")
    func partialEvidence() {
        let solution = StudentSolution(
            steps: [StudentStep(id: "s1", text: "差值 0.2，商 0.0323 厘米/厘米",
                                expressions: ["0.2", "0.0323"])],
            finalAnswer: "0.0323")
        let report = RubricGrader(verifier: verifier())
            .grade(rubric: rubric(includeExplain: true), solution: solution)
        #expect(report.results.first { $0.criterionID == "explain" }?.status == .partial)
        #expect(report.results.first { $0.criterionID == "explain" }?.awardedPoints == 0.5)
        #expect(report.certificate == .partial)
    }

    @Test("未知验证：needsHuman，不硬判错")
    func unknownVerification() {
        let solution = StudentSolution(steps: [], finalAnswer: "0.0323")
        let report = RubricGrader(verifier: MockUnknownVerifier())
            .grade(rubric: rubric(), solution: solution)
        #expect(report.results.first { $0.criterionID == "answer" }?.status == .needsHuman)
        #expect(report.certificate == .needsReview)
    }

    @Test("10 题 rubric JSON 可被 FRQRubric 解码")
    func decodesPrivateRubricJSON() throws {
        let url = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()   // EngineKitTests
            .deletingLastPathComponent()   // Tests
            .deletingLastPathComponent()   // engine
            .deletingLastPathComponent()   // repo root
            .appendingPathComponent("train/eval/private/frq_rubrics_v1.json")
        // 私有数据不入公开仓库；缺失时跳过，不把单测变成数据依赖。
        guard FileManager.default.fileExists(atPath: url.path) else { return }
        let data = try Data(contentsOf: url)
        let rubrics = try JSONDecoder().decode([FRQRubric].self, from: data)
        #expect(rubrics.count == 10)
        #expect(rubrics.allSatisfy { !$0.criteria.isEmpty })
        #expect(rubrics.contains { $0.id == "2024-Q1-A" })
    }
}