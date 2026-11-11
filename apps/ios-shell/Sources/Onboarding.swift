import SwiftUI
import EngineKit
import Darwin

// ==================== 首启跑分 ====================

struct BenchmarkResult {
    let score: Int
    let speedScore: Int
    let stabilityScore: Int
    let memoryScore: Int
    let stableTps: Double
    let peakMB: Int
    let availableGB: Double
    let rounds: [Double]
    let modelLabel: String
}

struct BenchmarkRecommendation {
    let modelFile: String?
    let title: String
    let reason: String
    let cost: String
    let contextTokens: Int
    let speed: SpeedTier
}

// 设备分四档：80–100 强 / 60–79 稳 / 40–59 够用 / 0–39 轻量。
// 分档只决定推荐配置，不改变跑分算法本身（算法见下方 DeviceBenchmark 注释）。
enum BenchmarkTier: String {
    case strong = "强"
    case steady = "稳"
    case enough = "够用"
    case light = "轻量"

    static func of(_ score: Int) -> BenchmarkTier {
        switch score {
        case 80...: return .strong
        case 60..<80: return .steady
        case 40..<60: return .enough
        default: return .light
        }
    }

    var rangeText: String {
        switch self {
        case .strong: return "80–100"
        case .steady: return "60–79"
        case .enough: return "40–59"
        case .light: return "0–39"
        }
    }

    var title: String { "\(rawValue) · \(rangeText)" }
}

// 评分沿用 docs/plans/设备跑分与模型池推荐.md v0.1：
// 速度分 S = min(100, 稳定 tok/s × 2)，稳定分 T = 100 × 后半段 / 前半段，
// 内存分 M = min(100, 可用内存 GB × 10)，总分 = 0.6S + 0.25T + 0.15M。
// 负载固定 4 轮 300 字短文（输出必触 256 token 上限），取后 3 轮稳定值。
enum DeviceBenchmark {
    static let prompt = "写一篇300字左右的短文，介绍你理想中的一天，从早上起床写到晚上睡觉。"

    @MainActor
    static func measure(engine: EngineCore, modelLabel: String,
                        onRound: @escaping @MainActor (Int) -> Void) async -> BenchmarkResult {
        var tps: [Double] = []
        var peaks: [Int] = []
        for round in 1...4 {
            onRound(round)
            var decode: Double?
            var peak: Int?
            do {
                for try await event in engine.generate(GenerationRequest(
                    messages: [Message(role: "user", content: prompt)],
                    maxTokens: 256, temperature: 0.7, speed: .balanced, tools: nil)) {
                    if case .stats(let s) = event {
                        decode = s.tokensPerSecond
                        peak = s.peakMemoryMB
                    }
                }
            } catch {
                // 单轮失败不中断；全失败时结果为空，由 UI 提示重试
            }
            if let decode, decode > 0 { tps.append(decode) }
            if let peak { peaks.append(peak) }
        }

        let stable = tps.count >= 4 ? mean(Array(tps.suffix(3))) : mean(tps)
        let firstHalf = mean(Array(tps.prefix(2)))
        let secondHalf = mean(Array(tps.suffix(2)))
        let stability = firstHalf > 0 ? min(100, secondHalf / firstHalf * 100) : 0
        let speedScore = min(100, stable * 2)
        let availableGB = Double(os_proc_available_memory()) / 1_000_000_000
        let memoryScore = min(100, availableGB * 10)
        let total = 0.6 * speedScore + 0.25 * stability + 0.15 * memoryScore

        return BenchmarkResult(
            score: tps.isEmpty ? 0 : max(0, min(100, Int(total.rounded()))),
            speedScore: Int(speedScore.rounded()),
            stabilityScore: Int(stability.rounded()),
            memoryScore: Int(memoryScore.rounded()),
            stableTps: (stable * 10).rounded() / 10,
            peakMB: peaks.max() ?? 0,
            availableGB: (availableGB * 10).rounded() / 10,
            rounds: tps.map { ($0 * 10).rounded() / 10 },
            modelLabel: modelLabel)
    }

    private static func mean(_ xs: [Double]) -> Double {
        xs.isEmpty ? 0 : xs.reduce(0, +) / Double(xs.count)
    }
}

// ==================== 首启引导页 ====================

struct OnboardingView: View {
    @Bindable var model: DemoModel
    @State private var shownScore = 0
    @State private var applying = false

    var body: some View {
        ZStack {
            AppCanvas()
            ScrollView {
                VStack(spacing: 20) {
                    header
                    if let result = model.benchmark, !model.onboardingRunning {
                        resultView(result)
                    } else {
                        runningView
                    }
                }
                .padding(.horizontal, 22)
                .padding(.top, 16)
                .padding(.bottom, 34)
                .frame(maxWidth: 560)
                .frame(maxWidth: .infinity)
            }
            .scrollIndicators(.hidden)
        }
    }

    // MARK: 页头

    private var header: some View {
        HStack(spacing: 13) {
            ZStack {
                RoundedRectangle(cornerRadius: 15, style: .continuous)
                    .fill(LinearGradient(colors: [AppTheme.accent, AppTheme.violet],
                                         startPoint: .topLeading, endPoint: .bottomTrailing))
                Image(systemName: "gauge.with.dots.needle.67percent")
                    .font(.system(size: 23, weight: .semibold))
                    .foregroundStyle(.white)
            }
            .frame(width: 52, height: 52)
            .shadow(color: AppTheme.accent.opacity(0.30), radius: 12, y: 6)

            VStack(alignment: .leading, spacing: 3) {
                Text("设备跑分")
                    .font(.title2.bold())
                Text("离线 · 数据不出设备 · 只用于本机配置推荐")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Spacer(minLength: 8)
            if model.onboardingRunning {
                Button {
                    model.skipOnboarding()
                } label: {
                    Text("跳过")
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(.secondary)
                        .padding(.horizontal, 12)
                        .padding(.vertical, 7)
                        .background(.ultraThinMaterial, in: Capsule())
                        .overlay(Capsule().strokeBorder(.white.opacity(0.5), lineWidth: 1))
                }
                .buttonStyle(.plain)
            }
        }
    }

    // MARK: 跑分进行中

    private var runningView: some View {
        VStack(spacing: 24) {
            ZStack {
                Circle()
                    .stroke(Color.primary.opacity(0.08), lineWidth: 14)
                Circle()
                    .trim(from: 0, to: CGFloat(model.onboardingProgress) / 4)
                    .stroke(AngularGradient(colors: [AppTheme.accent, AppTheme.violet,
                                                     AppTheme.success, AppTheme.accent], center: .center),
                            style: StrokeStyle(lineWidth: 14, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                    .shadow(color: AppTheme.accent.opacity(0.30), radius: 10, y: 3)
                    .animation(.easeInOut(duration: 0.6), value: model.onboardingProgress)
                VStack(spacing: 2) {
                    Text("\(model.onboardingProgress)/4")
                        .font(AppTheme.number(48, weight: .bold))
                        .monospacedDigit()
                        .contentTransition(.numericText())
                    Text("轮次")
                        .font(.caption2.weight(.semibold))
                        .tracking(1.4)
                        .foregroundStyle(.secondary)
                }
            }
            .frame(width: 200, height: 200)

            HStack(spacing: 6) {
                ForEach(1...4, id: \.self) { i in
                    Capsule()
                        .fill(i <= model.onboardingProgress ? AppTheme.accent : Color.primary.opacity(0.10))
                        .frame(width: 26, height: 4)
                }
            }
            .animation(.easeInOut(duration: 0.25), value: model.onboardingProgress)

            VStack(spacing: 5) {
                Text("正在测试本机解码性能")
                    .font(.headline)
                Text("\(model.modelShortLabel) · \(model.contextTokens / 1024)K · 标准短文负载")
                    .font(.footnote)
                    .foregroundStyle(.secondary)
                Text("约 20 秒 · 全程离线 · 不上传任何数据")
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
            }
            .multilineTextAlignment(.center)
        }
        .padding(.top, 26)
    }

    // MARK: 跑分结果

    private func resultView(_ result: BenchmarkResult) -> some View {
        VStack(spacing: 18) {
            if result.rounds.isEmpty {
                failureCard
            } else {
                ScoreDial(score: shownScore, caption: "设备分", size: 200)
                    .padding(.top, 2)
                VStack(spacing: 5) {
                    Text(scoreTitle(result.score))
                        .font(.title3.weight(.semibold))
                    Text("基于 \(result.modelLabel)")
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
                metrics(result)
                if let rec = model.recommendation(for: result) {
                    recommendationCard(rec)
                    applyButton(rec)
                    subScores(result)
                    secondaryRow
                } else {
                    subScores(result)
                }
            }
        }
        .task(id: result.score) {
            shownScore = 0
            guard result.score > 0 else { return }
            for i in 1...result.score {
                try? await Task.sleep(nanoseconds: 15_000_000)
                shownScore = i
            }
        }
    }

    private var failureCard: some View {
        VStack(spacing: 10) {
            Image(systemName: "exclamationmark.triangle")
                .font(.system(size: 30, weight: .light))
                .foregroundStyle(AppTheme.warning)
            Text("跑分失败")
                .font(.title3.bold())
            Text("模型未能完成标准负载，请检查模型是否加载正常后重试。")
                .font(.footnote)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
            Button {
                model.startBenchmark()
            } label: {
                Text("重新跑分")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(PrimaryActionButtonStyle())
            .padding(.top, 6)
        }
        .padding(22)
        .frame(maxWidth: .infinity)
        .panel()
    }

    // 四项实测指标：速度 / 峰值 / 可用内存 / 四轮区间
    private func metrics(_ result: BenchmarkResult) -> some View {
        LazyVGrid(columns: [GridItem(.flexible(), spacing: 10),
                            GridItem(.flexible(), spacing: 10)], spacing: 10) {
            MetricTile(label: "稳定解码", value: String(format: "%.1f", result.stableTps),
                       unit: "tok/s", hint: "后 3 轮均值", tint: AppTheme.accent)
            MetricTile(label: "峰值内存", value: "\(result.peakMB)",
                       unit: "MB", hint: "推理解码峰值", tint: AppTheme.violet)
            MetricTile(label: "可用内存", value: String(format: "%.1f", result.availableGB),
                       unit: "GB", hint: "跑分结束时", tint: AppTheme.success)
            MetricTile(label: "四轮区间", value: roundRange(result.rounds),
                       unit: "tok/s", hint: "最低 → 最高", tint: AppTheme.warning)
        }
    }

    private func roundRange(_ rounds: [Double]) -> String {
        guard let low = rounds.min(), let high = rounds.max() else { return "—" }
        return String(format: "%.0f–%.0f", low, high)
    }

    private func subScores(_ result: BenchmarkResult) -> some View {
        VStack(alignment: .leading, spacing: 11) {
            Eyebrow(text: "分数构成")
            subScore("速度", result.speedScore, weight: "60%", color: AppTheme.accent)
            subScore("稳定", result.stabilityScore, weight: "25%", color: AppTheme.success)
            subScore("内存", result.memoryScore, weight: "15%", color: AppTheme.warning)
        }
        .padding(15)
        .frame(maxWidth: .infinity, alignment: .leading)
        .panel(radius: 18, elevated: false)
    }

    private func subScore(_ title: String, _ value: Int, weight: String, color: Color) -> some View {
        HStack(spacing: 10) {
            Text(title)
                .font(.caption)
                .foregroundStyle(.secondary)
                .frame(width: 30, alignment: .leading)
            ProgressView(value: Double(value), total: 100)
                .tint(color)
            Text("\(value)")
                .font(.caption.monospacedDigit())
                .foregroundStyle(.secondary)
                .frame(width: 26, alignment: .trailing)
            Text(weight)
                .font(.caption2.monospacedDigit())
                .foregroundStyle(.tertiary)
                .frame(width: 32, alignment: .trailing)
        }
    }

    private func recommendationCard(_ rec: BenchmarkRecommendation) -> some View {
        VStack(alignment: .leading, spacing: 9) {
            HStack {
                Eyebrow(text: "推荐配置")
                Spacer()
                Image(systemName: "sparkles")
                    .font(.caption)
                    .foregroundStyle(AppTheme.accent)
            }
            Text(rec.title)
                .font(.headline)
            Text(rec.reason)
                .font(.footnote)
                .foregroundStyle(.secondary)
                .lineSpacing(2)
            Text(rec.cost)
                .font(.caption2.monospacedDigit())
                .foregroundStyle(.tertiary)
        }
        .padding(16)
        .frame(maxWidth: .infinity, alignment: .leading)
        .panel(radius: 20)
    }

    private func applyButton(_ rec: BenchmarkRecommendation) -> some View {
        Button {
            Task {
                applying = true
                await model.applyRecommendation(rec)
                applying = false
            }
        } label: {
            HStack(spacing: 8) {
                if applying { ProgressView().tint(.white) }
                Text(applying ? "正在应用…" : "使用推荐配置")
            }
            .frame(maxWidth: .infinity)
        }
        .buttonStyle(PrimaryActionButtonStyle())
        .disabled(applying || model.running)
    }

    private var secondaryRow: some View {
        HStack(spacing: 10) {
            Button {
                model.startBenchmark()
            } label: {
                Text("重新跑分")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(SecondaryActionButtonStyle(compact: true))
            .disabled(model.onboardingRunning || model.running)

            Button {
                model.showOnboarding = false
                Task {
                    try? await Task.sleep(nanoseconds: 400_000_000)
                    model.showContextPicker = true
                }
            } label: {
                Text("手动选择")
                    .frame(maxWidth: .infinity)
            }
            .buttonStyle(SecondaryActionButtonStyle(compact: true))
        }
    }

    private func scoreTitle(_ score: Int) -> String {
        BenchmarkTier.of(score).title
    }
}

