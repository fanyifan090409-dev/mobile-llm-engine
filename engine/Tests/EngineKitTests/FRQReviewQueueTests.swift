import Testing
import Foundation
@testable import EngineKit

@Suite("FRQ 复核队列")
struct FRQReviewQueueTests {
    @Test("needsHuman 优先，wrong 其次，notShown 进缺证据")
    func buildsOrderedQueue() {
        let results = [
            CriterionResult(criterionID: "P1", title: "答案", status: .met,
                            awardedPoints: 1, maxPoints: 1, evidence: "2.778", reason: "一致"),
            CriterionResult(criterionID: "P2", title: "论证", status: .needsHuman,
                            awardedPoints: 0, maxPoints: 1, evidence: "因为连续", reason: "主观项"),
            CriterionResult(criterionID: "P3", title: "斜率", status: .wrong,
                            awardedPoints: 0, maxPoints: 1, evidence: "3", reason: "数值不一致"),
            CriterionResult(criterionID: "P4", title: "方程答案", status: .notShown,
                            awardedPoints: 0, maxPoints: 1, evidence: "", reason: "需要含 t= 的作答"),
        ]
        let report = GradingReport(rubricID: "2025-Q1-A", results: results,
                                   awardedPoints: 1, maxPoints: 4,
                                   certificate: .needsReview,
                                   missingPrerequisites: [], humanSummary: [])
        let queue = FRQReviewQueue.build(report: report, taskId: "2025-Q1-A")
        #expect(queue.count == 3)
        #expect(queue[0].priority == "needsReview")
        #expect(queue[0].unitId == "P2")
        #expect(queue[1].priority == "wrong")
        #expect(queue[1].unitId == "P3")
        #expect(queue[2].priority == "missingEvidence")
        #expect(queue[2].unitId == "P4")
        #expect(queue[2].reason.contains("缺证据"))
        #expect(queue[0].id == "2025-Q1-A/P2")
    }
}
