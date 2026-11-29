import SwiftUI
import Foundation
import EngineKit

// FRQ 人工复核队列：只处理判分器标为 needsHuman / wrong 的得分点。
// 复核动作在本页只做本地标记，不写回训练数据（后续接确认落盘）。

struct FRQReviewQueueView: View {
    private enum Filter: String, CaseIterable, Identifiable {
        case pending = "待复核"
        case wrong = "判错"
        case missing = "缺证据"
        var id: String { rawValue }
    }

    @State private var items: [FRQReviewItem] = FRQReviewQueueView.demoItems()
    @State private var resolved: Set<String> = []
    @State private var filter: Filter = .pending

    private var pendingCount: Int { items.filter { $0.priority == "needsReview" }.count }
    private var wrongCount: Int { items.filter { $0.priority == "wrong" }.count }
    private var missingCount: Int { items.filter { $0.priority == "missingEvidence" }.count }
    private var visibleItems: [FRQReviewItem] {
        switch filter {
        case .pending: return items.filter { $0.priority == "needsReview" }
        case .wrong: return items.filter { $0.priority == "wrong" }
        case .missing: return items.filter { $0.priority == "missingEvidence" }
        }
    }

    var body: some View {
        ZStack {
            AppCanvas()
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    Text("复核队列")
                        .font(.title2.weight(.semibold))
                        .padding(.top, 8)

                    Picker("筛选", selection: $filter) {
                        Text("待复核 \(pendingCount)").tag(Filter.pending)
                        Text("判错 \(wrongCount)").tag(Filter.wrong)
                        Text("缺证据 \(missingCount)").tag(Filter.missing)
                    }
                    .pickerStyle(.segmented)

                    if visibleItems.isEmpty {
                        Text("没有待处理项")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                            .padding(.top, 30)
                            .frame(maxWidth: .infinity)
                    } else {
                        ForEach(Array(visibleItems.enumerated()), id: \.element.id) { index, item in
                            row(number: index + 1, item: item)
                        }
                    }
                }
                .padding(20)
            }
        }
    }

    private func row(number: Int, item: FRQReviewItem) -> some View {
        let done = resolved.contains(item.id)
        return VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Text(String(format: "%02d", number))
                    .font(.caption.monospacedDigit())
                    .foregroundStyle(.tertiary)
                Text("\(item.taskId) · \(item.unitId)")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                Spacer()
                Text(done ? "已处理" : statusText(item.priority))
                    .font(.caption2)
                    .foregroundStyle(done ? Color.secondary.opacity(0.6) : statusColor(item.priority))
            }
            Text(item.title)
                .font(.subheadline.weight(.medium))
                .foregroundStyle(done ? Color.secondary : Color.primary)
            Text(item.reason)
                .font(.footnote)
                .foregroundStyle(.secondary)
            if !item.evidence.isEmpty {
                Text(item.evidence)
                    .font(.caption.monospaced())
                    .foregroundStyle(.primary.opacity(0.85))
                    .padding(10)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Color.primary.opacity(0.04),
                                in: RoundedRectangle(cornerRadius: 10))
            }
            if !done {
                HStack(spacing: 10) {
                    Button("确认原判") { resolved.insert(item.id) }
                        .font(.footnote.weight(.medium))
                        .buttonStyle(.bordered)
                    Button("标为正确") { resolved.insert(item.id) }
                        .font(.footnote.weight(.medium))
                        .buttonStyle(.bordered)
                    Spacer()
                }
            }
        }
        .padding(16)
        .background(.regularMaterial,
                    in: RoundedRectangle(cornerRadius: AppTheme.cornerInner))
        .overlay(
            RoundedRectangle(cornerRadius: AppTheme.cornerInner)
                .stroke(Color.primary.opacity(0.06), lineWidth: 1)
        )
    }

    private func statusText(_ priority: String) -> String {
        switch priority {
        case "needsReview": return "待复核"
        case "wrong": return "判错"
        default: return "缺证据"
        }
    }

    private func statusColor(_ priority: String) -> Color {
        switch priority {
        case "needsReview": return AppTheme.warning
        case "wrong": return AppTheme.danger
        default: return .secondary
        }
    }

    private static func demoItems() -> [FRQReviewItem] {
        let results = [
            CriterionResult(criterionID: "P2", title: "答案 1.727（三位小数）",
                            status: .needsHuman, awardedPoints: 0, maxPoints: 1,
                            evidence: "1.72", reason: "学生答案只读到两位小数，需人工确认"),
            CriterionResult(criterionID: "P8", title: "平均值公式：正确的积分 + 体现除以 π/2",
                            status: .needsHuman, awardedPoints: 0, maxPoints: 1,
                            evidence: "∫ r(θ)² dθ", reason: "OCR 未读到 1/2 因子，需确认是否已体现"),
            CriterionResult(criterionID: "P9", title: "答案 15.465（三位小数）",
                            status: .wrong, awardedPoints: 0, maxPoints: 1,
                            evidence: "15.456", reason: "数值不一致（差 0.009 ≥ 0.0005）"),
            CriterionResult(criterionID: "P6", title: "θ = 0.554（或 0.553）",
                            status: .notShown, awardedPoints: 0, maxPoints: 1,
                            evidence: "", reason: "需要含「θ =」的作答（期望 0.554、0.553）"),
        ]
        let report = GradingReport(rubricID: "2025-Q2-D", results: results,
                                   awardedPoints: 0, maxPoints: 4,
                                   certificate: .needsReview,
                                   missingPrerequisites: [], humanSummary: [])
        return FRQReviewQueue.build(report: report, taskId: "2025-Q2-D")
    }
}
