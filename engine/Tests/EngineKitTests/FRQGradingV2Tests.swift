import Testing
import Foundation
@testable import EngineKit

private struct ExactVerifier: StepVerifier {
    func verify(student: String, expected: String) -> VerificationResult {
        let lhs = student.trimmingCharacters(in: .whitespacesAndNewlines)
        let rhs = expected.trimmingCharacters(in: .whitespacesAndNewlines)
        return VerificationResult(outcome: lhs == rhs ? .verified : .refuted,
                                  detail: lhs == rhs ? "exact" : "exact mismatch")
    }
}

private struct GradeCase: Codable {
    let id: String
    let rubricID: String
    let variant: String
    let solution: StudentSolution
    let expected: Expected

    struct Expected: Codable {
        let statuses: [String: CriterionStatus]
        let certificate: CertificateLevel
        let awardedPoints: Double
        let maxPoints: Double
        let missingPrerequisites: [String]
    }
}

private struct CaseReport: Codable {
    let id: String
    let variant: String
    let certificate: CertificateLevel
    let awardedPoints: Double
    let maxPoints: Double
    let statuses: [String: CriterionStatus]
    let humanSummary: [String]
}

@Suite("FRQ 判分 10×4 确定性回归")
struct FRQGradingV2Tests {
    @Test("40 个 case：full/jump/wrong/subjective")
    func runAllCases() throws {
        let root = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent()   // EngineKitTests
            .deletingLastPathComponent()   // Tests
            .deletingLastPathComponent()   // engine
            .deletingLastPathComponent()   // repo root
        let rubricsURL = root.appendingPathComponent("train/eval/private/frq_rubrics_v1.json")
        let casesURL = root.appendingPathComponent("train/eval/private/frq_grade_10x4_cases.json")

        let rubrics = try JSONDecoder().decode([FRQRubric].self, from: Data(contentsOf: rubricsURL))
        let cases = try JSONDecoder().decode([GradeCase].self, from: Data(contentsOf: casesURL))
        var reports: [CaseReport] = []
        var failures: [String] = []

        for item in cases {
            guard var rubric = rubrics.first(where: { $0.id == item.rubricID }) else {
                failures.append("\(item.id): missing rubric \(item.rubricID)")
                continue
            }
            if item.variant == "subjective" {
                rubric.criteria.append(RubricCriterion(
                    id: "explanation",
                    kind: .justification,
                    title: "解释/建模说明",
                    maxPoints: 1,
                    requiresManualReview: true
                ))
            }

            let report = RubricGrader(verifier: ExactVerifier())
                .grade(rubric: rubric, solution: item.solution)

            if report.certificate != item.expected.certificate {
                failures.append("\(item.id): certificate \(report.certificate.rawValue) != \(item.expected.certificate.rawValue)")
            }
            if abs(report.awardedPoints - item.expected.awardedPoints) > 1e-9 {
                failures.append("\(item.id): awarded \(report.awardedPoints) != \(item.expected.awardedPoints)")
            }
            if abs(report.maxPoints - item.expected.maxPoints) > 1e-9 {
                failures.append("\(item.id): max \(report.maxPoints) != \(item.expected.maxPoints)")
            }
            if report.missingPrerequisites != item.expected.missingPrerequisites {
                failures.append("\(item.id): missing \(report.missingPrerequisites) != \(item.expected.missingPrerequisites)")
            }
            for (criterionID, expectedStatus) in item.expected.statuses {
                guard let result = report.results.first(where: { $0.criterionID == criterionID }) else {
                    failures.append("\(item.id): missing result \(criterionID)")
                    continue
                }
                if result.status != expectedStatus {
                    failures.append("\(item.id): \(criterionID) \(result.status.rawValue) != \(expectedStatus.rawValue)")
                }
            }

            reports.append(CaseReport(
                id: item.id,
                variant: item.variant,
                certificate: report.certificate,
                awardedPoints: report.awardedPoints,
                maxPoints: report.maxPoints,
                statuses: Dictionary(uniqueKeysWithValues: report.results.map { ($0.criterionID, $0.status) }),
                humanSummary: report.humanSummary
            ))
        }

        let out = URL(fileURLWithPath: "/tmp/iosthermal/frq_grade_10x4_report.json")
        try FileManager.default.createDirectory(at: out.deletingLastPathComponent(),
                                                withIntermediateDirectories: true)
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys, .withoutEscapingSlashes]
        try encoder.encode(reports).write(to: out)

        print("10x4 cases: \(reports.count), failures: \(failures.count), report: \(out.path)")
        #expect(reports.count == 40)
        #expect(failures.isEmpty, "\(failures.joined(separator: "; "))")
    }
}