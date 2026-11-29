import Testing
import Foundation
@testable import EngineKit

private struct GoldenFile: Codable {
    let cases: [GoldenCase]
}

private struct GoldenCase: Codable {
    let name: String
    let kind: String
    let student: String
    let expectedValue: String?
    let toleranceAbs: Double?
    let interval: RubricIntervalSpec?
    let lhs: String?
    let compare: String?
    let allowBareValue: Bool?
    let values: [String]?
    let mode: String?
    let allowed: [String]?
    let variable: String?
    let expectedOutcome: String
}

@Suite("端侧 claim 验证器 golden（Python 参考实现）")
struct ClaimVerifierGoldenTests {
    @Test("Swift 与 Python 逐条一致")
    func matchesPythonReference() throws {
        let url = try #require(Bundle.module.url(forResource: "claim_verifier_golden",
                                                withExtension: "json"))
        let file = try JSONDecoder().decode(GoldenFile.self,
                                            from: Data(contentsOf: url))
        var failures: [String] = []
        for item in file.cases {
            let unit = RubricV2Unit(
                id: item.name,
                kind: try #require(RubricClaimKind(rawValue: item.kind)),
                title: item.name,
                points: 1,
                evidenceTarget: .any,
                expected: item.expectedValue.map { RubricExpectedValue(ref: "literal", value: $0) },
                tolerance: item.toleranceAbs.map { RubricTolerance(abs: $0, rel: nil) },
                pattern: nil,
                interval: item.interval,
                keywords: nil,
                requiresManualReview: nil,
                dependsOn: nil,
                origin: nil,
                compileNote: nil,
                lhs: item.lhs,
                compare: item.compare,
                allowBareValue: item.allowBareValue,
                values: item.values,
                mode: item.mode,
                allowed: item.allowed,
                variable: item.variable
            )
            let verdict = ClaimVerifier.verify(unit: unit, student: item.student)
            if verdict.outcome.rawValue != item.expectedOutcome {
                failures.append("\(item.name): \(verdict.outcome.rawValue) != \(item.expectedOutcome) (\(verdict.detail))")
            }
        }
        #expect(failures.isEmpty, "\(failures.joined(separator: "; "))")
        #expect(file.cases.count == 30)
    }
}

@Suite("端侧 claim 验证器边界")
struct ClaimVerifierEdgeTests {
    @Test("manual / symbolic / shape 不冒充已验证")
    func unsupportedKindsStayUnknown() throws {
        let manual = RubricV2Unit(id: "P1", kind: .manual, title: "解释", points: 1,
                                  evidenceTarget: .any, expected: nil, tolerance: nil,
                                  pattern: nil, interval: nil, keywords: nil,
                                  requiresManualReview: nil, dependsOn: nil,
                                  origin: nil, compileNote: nil)
        #expect(ClaimVerifier.verify(unit: manual, student: "任意").outcome == .unknown)

        let symbolic = RubricV2Unit(id: "P2", kind: .symbolic, title: "原函数", points: 1,
                                    evidenceTarget: .steps,
                                    expected: RubricExpectedValue(ref: "literal", value: "48"),
                                    tolerance: nil, pattern: nil, interval: nil,
                                    keywords: nil, requiresManualReview: nil,
                                    dependsOn: nil, origin: nil, compileNote: nil)
        let verdict = ClaimVerifier.verify(unit: symbolic, student: "48")
        #expect(verdict.outcome == .unknown)
        #expect(verdict.detail.contains("暂未移植"))
    }

    @Test("数值解析拒绝多值与英文尾巴")
    func numericParserStrictness() {
        #expect(NumericExpressionParser.evaluate("1/2") == 0.5)
        #expect(NumericExpressionParser.evaluate("−0.47") == -0.47)
        #expect(NumericExpressionParser.evaluate("626·2") == 1252)
        #expect(NumericExpressionParser.evaluate("12.305 厘米/秒") == 12.305)
        #expect(NumericExpressionParser.evaluate("8.25 gallons") == nil)
        #expect(NumericExpressionParser.evaluate("4.5, 1.5") == nil)
    }

    @Test("symbolic 方程端侧不冒充已验证")
    func symbolicEquationStaysUnknown() {
        let unit = RubricV2Unit(
            id: "P9", kind: .equationValue, title: "解出 H(t)", points: 1,
            evidenceTarget: .finalAnswer,
            expected: RubricExpectedValue(ref: "literal", value: "20+55e^(-t/15)"),
            tolerance: RubricTolerance(abs: 5e-4, rel: nil),
            pattern: nil, interval: nil, keywords: nil, requiresManualReview: nil,
            dependsOn: nil, origin: nil, compileNote: nil,
            lhs: "H(t)", compare: "symbolic", allowBareValue: true,
            values: nil, mode: nil, allowed: nil, variable: nil
        )
        let verdict = ClaimVerifier.verify(unit: unit, student: "H(t)=20+55e^(-t/15)")
        #expect(verdict.outcome == .unknown)
        #expect(verdict.detail.contains("暂未移植"))
    }
}
