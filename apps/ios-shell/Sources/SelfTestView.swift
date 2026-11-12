import SwiftUI
import EventKit

// ==================== 设备自检中心 ====================
// 把命令行 harness 搬进 App：同一套用例、同一份断言，用户自己按一下就能复跑。
// 快速自检 5 项（日期 + 4 个代表场景），全量回归 16 项（含语音与性能）。
struct SelfTestView: View {
    let model: DemoModel
    var autoStart = false
    @Environment(\.dismiss) private var dismiss
    @State private var profile: DemoHarness.Profile
    @State private var running = false
    @State private var results: [HarnessCaseResult] = []
    @State private var summary: HarnessSummary?
    @State private var startedAt = Date()
    @State private var calendarOK = SelfTestView.calendarAuthorized()
    @State private var requestingCalendar = false

    init(model: DemoModel, autoStart: Bool = false, initialProfile: DemoHarness.Profile = .quick) {
        self.model = model
        self.autoStart = autoStart
        _profile = State(initialValue: initialProfile)
    }

    private var expected: Int { DemoHarness.expectedCount(profile) }
    private var progress: Double {
        expected > 0 ? min(1, Double(results.count) / Double(expected)) : 0
    }

    var body: some View {
        ZStack {
            AppCanvas()
            ScrollView {
                VStack(spacing: 18) {
                    header
                    statusCard
                    profilePicker
                    runButton
                    if model.multiModelActive { multiModelNotice }
                    if !calendarOK { calendarNotice }
                    if !results.isEmpty { resultGroups }
                    footnote
                }
                .padding(.horizontal, 18)
                .padding(.top, 8)
                .padding(.bottom, 34)
                .frame(maxWidth: 620)
                .frame(maxWidth: .infinity)
            }
            .scrollIndicators(.hidden)
        }
        .presentationDetents([.large])
        .presentationDragIndicator(.visible)
        .presentationCornerRadius(34)
        .interactiveDismissDisabled(running)
        .onAppear {
            calendarOK = Self.calendarAuthorized()
            if autoStart, !running, results.isEmpty, summary == nil { start() }
        }
    }

    // MARK: 头部

    private var header: some View {
        HStack(alignment: .center, spacing: 13) {
            ZStack {
                RoundedRectangle(cornerRadius: 15, style: .continuous)
                    .fill(LinearGradient(colors: [AppTheme.accent, AppTheme.violet],
                                         startPoint: .topLeading, endPoint: .bottomTrailing))
                Image(systemName: "checkmark.seal.fill")
                    .font(.system(size: 24, weight: .semibold))
                    .foregroundStyle(.white)
            }
            .frame(width: 52, height: 52)
            .shadow(color: AppTheme.accent.opacity(0.30), radius: 12, y: 6)

            VStack(alignment: .leading, spacing: 3) {
                Text("设备自检")
                    .font(.title2.bold())
                Text("同一套用例，随时复跑 · 结果写本机")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            Button {
                dismiss()
            } label: {
                Image(systemName: "xmark")
                    .font(.system(size: 12, weight: .bold))
                    .foregroundStyle(.secondary)
                    .frame(width: 30, height: 30)
                    .background(.ultraThinMaterial, in: Circle())
                    .overlay(Circle().strokeBorder(.white.opacity(0.5), lineWidth: 1))
            }
            .buttonStyle(.plain)
            .disabled(running)
            .opacity(running ? 0.4 : 1)
            .accessibilityLabel("关闭")
        }
        .padding(.top, 4)
    }

    // MARK: 状态卡

    private var statusCard: some View {
        VStack(alignment: .leading, spacing: 14) {
            if running {
                HStack(spacing: 10) {
                    ProgressView()
                        .controlSize(.small)
                    Text("正在运行 \(results.count)/\(expected)")
                        .font(.subheadline.weight(.semibold))
                        .monospacedDigit()
                    Spacer()
                    Text(profile == .quick ? "快速自检" : "全量回归")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                ProgressView(value: progress)
                    .tint(AppTheme.accent)
                Text(results.last.map { Self.caseTitle($0.id) } ?? "准备中…")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineLimit(1)
            } else if let summary {
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text("\(summary.passed)")
                        .font(AppTheme.number(46, weight: .bold))
                        .foregroundStyle(summary.failed.isEmpty ? AppTheme.success : AppTheme.danger)
                        .contentTransition(.numericText())
                    Text("/ \(summary.total)")
                        .font(AppTheme.number(22))
                        .foregroundStyle(.secondary)
                        .monospacedDigit()
                    Spacer()
                    VStack(alignment: .trailing, spacing: 2) {
                        Text(summary.failed.isEmpty ? "全部通过" : "\(summary.failed.count) 项未通过")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(summary.failed.isEmpty ? AppTheme.success : AppTheme.danger)
                        Text("用时 \(String(format: "%.1f", Date().timeIntervalSince(startedAt))) 秒")
                            .font(.caption2.monospacedDigit())
                            .foregroundStyle(.tertiary)
                    }
                }
                if !summary.failed.isEmpty {
                    Text(summary.failed.map(Self.caseTitle).joined(separator: "、"))
                        .font(.caption)
                        .foregroundStyle(.secondary)
                        .lineSpacing(2)
                }
            } else {
                HStack(alignment: .top) {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("尚未运行")
                            .font(.title3.bold())
                        Text("快速自检覆盖日期解析、日历、翻译、问答与总结；\n全量回归再补语音链路、多轮和性能。")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                            .lineSpacing(3)
                    }
                    Spacer(minLength: 8)
                    Image(systemName: "waveform.path.ecg")
                        .font(.system(size: 26, weight: .light))
                        .foregroundStyle(.tertiary)
                }
            }
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .panel(radius: 20)
        .animation(.easeInOut(duration: 0.25), value: running)
        .animation(.easeInOut(duration: 0.25), value: results.count)
    }

    // MARK: 档位选择

    private var profilePicker: some View {
        HStack(spacing: 4) {
            ForEach(DemoHarness.Profile.allCases, id: \.self) { p in
                Button {
                    withAnimation(.snappy(duration: 0.22)) { profile = p }
                } label: {
                    VStack(spacing: 2) {
                        Text(p == .quick ? "快速自检" : "全量回归")
                            .font(.subheadline.weight(.semibold))
                        Text(p == .quick ? "\(DemoHarness.expectedCount(.quick)) 项 · 约 1 分钟"
                                         : "\(DemoHarness.expectedCount(.full)) 项 · 约 1 分钟")
                            .font(.caption2)
                            .opacity(0.7)
                    }
                    .foregroundStyle(profile == p ? .primary : .secondary)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 9)
                    .background {
                        if profile == p {
                            RoundedRectangle(cornerRadius: 13, style: .continuous)
                                .fill(.thickMaterial)
                                .shadow(color: .black.opacity(0.10), radius: 6, y: 2)
                        }
                    }
                }
                .buttonStyle(.plain)
                .disabled(running)
            }
        }
        .padding(4)
        .insetPanel(radius: 17)
        .opacity(running ? 0.55 : 1)
    }

    private var runButton: some View {
        Button {
            start()
        } label: {
            HStack(spacing: 8) {
                if running {
                    ProgressView().tint(.white)
                } else {
                    Image(systemName: "play.fill")
                        .font(.caption.weight(.bold))
                }
                Text(running ? "正在运行…" : (profile == .quick ? "开始快速自检" : "开始全量回归"))
            }
            .frame(maxWidth: .infinity)
        }
        .buttonStyle(PrimaryActionButtonStyle())
        .disabled(running || model.running || !isReady)
        .opacity(isReady ? 1 : 0.5)
    }

    private var isReady: Bool {
        if case .ready = model.phase { return true }
        return false
    }

    // MARK: 日历权限提示

    private var multiModelNotice: some View {
        HStack(alignment: .top, spacing: 11) {
            Image(systemName: "person.2.badge.gearshape")
                .font(.system(size: 16, weight: .medium))
                .foregroundStyle(AppTheme.violet)
            VStack(alignment: .leading, spacing: 4) {
                Text("当前是多模型协作模式")
                    .font(.footnote.weight(.semibold))
                Text("自检按单模型口径断言，双模型下部分用例可能失败。想复现 16/16 基线，先在设置里关闭多模型协作。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineSpacing(2)
            }
            Spacer(minLength: 0)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .insetPanel()
    }

    private var calendarNotice: some View {
        HStack(alignment: .top, spacing: 11) {
            Image(systemName: "calendar.badge.exclamationmark")
                .font(.system(size: 16, weight: .medium))
                .foregroundStyle(AppTheme.warning)
            VStack(alignment: .leading, spacing: 6) {
                Text("日历未授权")
                    .font(.footnote.weight(.semibold))
                Text("工具类用例会直接判失败。先授权一次，自检才能验证「真的写进日历」。")
                    .font(.caption)
                    .foregroundStyle(.secondary)
                    .lineSpacing(2)
                Button {
                    requestCalendar()
                } label: {
                    if requestingCalendar {
                        ProgressView().controlSize(.mini)
                    } else {
                        Text("授权日历")
                            .font(.caption.weight(.semibold))
                            .foregroundStyle(AppTheme.accent)
                    }
                }
                .buttonStyle(.plain)
                .disabled(requestingCalendar)
            }
            Spacer(minLength: 0)
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .insetPanel()
    }

    // MARK: 结果分组

    private var resultGroups: some View {
        VStack(spacing: 14) {
            ForEach(Self.categoryOrder, id: \.key) { group in
                let items = results.filter { $0.category == group.key }
                if !items.isEmpty {
                    VStack(alignment: .leading, spacing: 10) {
                        HStack {
                            Eyebrow(text: group.title)
                            Spacer()
                            Text("\(items.filter(\.pass).count)/\(items.count)")
                                .font(.caption2.monospacedDigit())
                                .foregroundStyle(.tertiary)
                        }
                        VStack(spacing: 0) {
                            ForEach(Array(items.enumerated()), id: \.element.id) { index, item in
                                resultRow(item)
                                if index < items.count - 1 {
                                    SoftDivider().padding(.leading, 34)
                                }
                            }
                        }
                    }
                    .padding(14)
                    .panel(radius: 18, elevated: false)
                }
            }
        }
        .animation(.easeInOut(duration: 0.2), value: results.count)
    }

    private func resultRow(_ item: HarnessCaseResult) -> some View {
        HStack(alignment: .top, spacing: 10) {
            ZStack {
                Circle()
                    .fill(item.pass ? AppTheme.success.opacity(0.16) : AppTheme.danger.opacity(0.14))
                    .frame(width: 24, height: 24)
                Image(systemName: item.pass ? "checkmark" : "xmark")
                    .font(.system(size: 10, weight: .bold))
                    .foregroundStyle(item.pass ? AppTheme.success : AppTheme.danger)
            }
            VStack(alignment: .leading, spacing: 3) {
                Text(Self.caseTitle(item.id))
                    .font(.footnote.weight(.medium))
                if !item.reasons.isEmpty {
                    Text(item.reasons.joined(separator: "；"))
                        .font(.caption2)
                        .foregroundStyle(AppTheme.danger.opacity(0.9))
                        .lineSpacing(2)
                } else if let tps = item.decodeTps, tps > 0 {
                    Text("\(String(format: "%.1f", tps)) tok/s")
                        .font(.caption2.monospacedDigit())
                        .foregroundStyle(.tertiary)
                }
            }
            Spacer(minLength: 6)
            if item.elapsedS > 0 {
                Text(String(format: "%.1fs", item.elapsedS))
                    .font(.caption2.monospacedDigit())
                    .foregroundStyle(.tertiary)
            }
        }
        .padding(.vertical, 9)
    }

    private var footnote: some View {
        Text("自检创建的日历事件会在用例结束后自动删除；推理与识别全部在本机完成。\n结果写入 Documents/\(profile.resultFileName)，可导出对照历史。")
            .font(.caption2)
            .foregroundStyle(.tertiary)
            .multilineTextAlignment(.center)
            .lineSpacing(3)
            .padding(.top, 2)
    }

    // MARK: 执行

    private func start() {
        guard !running, !model.running, isReady else { return }
        running = true
        results = []
        summary = nil
        startedAt = Date()
        let selected = profile
        Task {
            let result = await model.runSelfTest(profile: selected) { item in
                withAnimation(.easeInOut(duration: 0.2)) { results.append(item) }
            }
            summary = result
            running = false
        }
    }

    private func requestCalendar() {
        requestingCalendar = true
        Task {
            let store = EKEventStore()
            _ = try? await store.requestFullAccessToEvents()
            calendarOK = Self.calendarAuthorized()
            requestingCalendar = false
        }
    }

    private static func calendarAuthorized() -> Bool {
        let status = EKEventStore.authorizationStatus(for: .event)
        if #available(iOS 17.0, *) { return status == .fullAccess }
        return status == .authorized
    }

    // 分组顺序按演示叙事走：先本地逻辑，再模型能力，最后性能与语音
    private static let categoryOrder: [(key: String, title: String)] = [
        ("time", "日期解析"),
        ("tool", "工具调用"),
        ("chat", "对话能力"),
        ("router", "意图路由"),
        ("multiTurn", "多轮上下文"),
        ("perf", "性能"),
        ("voice", "语音链路"),
    ]

    static func caseTitle(_ id: String) -> String {
        switch id {
        case "time-hints-selftest": return "日期与相对时间解析"
        case "voice-models": return "语音模型就绪"
        case "voice-tts-synth": return "语音合成"
        case "voice-asr-roundtrip": return "语音识别回环"
        case "cal-parent-meeting": return "日历：家长会 · 明天下午三点"
        case "cal-friday-class": return "日历：健身课 · 周五晚七点"
        case "cal-explicit-date": return "日历：绝对日期 11 月 25 日"
        case "cal-tomorrow-2pm": return "日历：雅思考试 · 明天下午两点"
        case "translate-express": return "翻译：中译英"
        case "translate-with-calendar-word": return "翻译含「会议」不误触发"
        case "qa-yasi": return "问答：雅思写作评分"
        case "summarize-300": return "总结：三句话"
        case "router-auto-calendar": return "路由：自动识别日历意图"
        case "router-auto-chat": return "路由：闲聊不挂工具"
        case "multi-turn-followup": return "多轮：追问刚加的事件"
        case "perf-short-essay": return "性能：300 字短文"
        default: return id
        }
    }
}
