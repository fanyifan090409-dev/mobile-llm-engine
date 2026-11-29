import Foundation

// FRQ 人工复核队列：把判分报告里 needsHuman / wrong 的得分点排成待处理项。
// 只做确定性排序与分组，不引入新的判分逻辑。

public struct FRQReviewItem: Identifiable, Codable, Sendable {
    public var id: String { "\(taskId)/\(unitId)" }
    public var taskId: String
    public var unitId: String
    public var title: String
    public var status: CriterionStatus
    public var priority: String   // needsReview / wrong
    public var reason: String
    public var evidence: String

    public init(taskId: String, unitId: String, title: String,
                status: CriterionStatus, priority: String,
                reason: String, evidence: String) {
        self.taskId = taskId
        self.unitId = unitId
        self.title = title
        self.status = status
        self.priority = priority
        self.reason = reason
        self.evidence = evidence
    }
}

public enum FRQReviewQueue {
    /// 待复核优先，其次判错，最后缺证据；met/partial 不进队列。
    public static func build(report: GradingReport, taskId: String) -> [FRQReviewItem] {
        let review = report.results.filter { $0.status == .needsHuman }.map { result in
            FRQReviewItem(taskId: taskId, unitId: result.criterionID, title: result.title,
                          status: result.status, priority: "needsReview",
                          reason: result.reason, evidence: result.evidence)
        }
        let wrong = report.results.filter { $0.status == .wrong }.map { result in
            FRQReviewItem(taskId: taskId, unitId: result.criterionID, title: result.title,
                          status: result.status, priority: "wrong",
                          reason: result.reason, evidence: result.evidence)
        }
        let missing = report.results.filter { $0.status == .notShown }.map { result in
            FRQReviewItem(taskId: taskId, unitId: result.criterionID, title: result.title,
                          status: result.status, priority: "missingEvidence",
                          reason: "缺证据：\(result.reason)", evidence: result.evidence)
        }
        return review + wrong + missing
    }
}
