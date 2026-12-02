import Foundation

// Scheduler v0：tok/s 领先信号 + 热/内存/电源硬约束 + 迟滞，决定下一题/下一步的运行档位。
//
// 为什么不是只看 thermalState：
// 2026-11-16 iPhone 18 Pro Max 干净冷机 FRQ 长跑里，84 题全程 thermal=nominal，
// 但解码从 ~70 tok/s 掉到 ~44.7（-36%）。thermalState 是滞后、粗粒度的保护信号，
// 不能等它报警才降档；tok/s 滑窗才是更早、更稳定的控制信号。
//
// v0 只做 3 个执行旋钮：模型档位、spec on/off、decode cap（外加 delay）。
// 任务感知降级（最终答案/步骤校验不降太小）放到 v1；v0 先验证“tok/s 领先信号 + 主动降档”成立。

public enum ThermalLevel: Int, Comparable, Sendable {
    case nominal = 0
    case fair = 1
    case serious = 2
    case critical = 3

    public static func < (lhs: ThermalLevel, rhs: ThermalLevel) -> Bool {
        lhs.rawValue < rhs.rawValue
    }
}

public enum SchedulerMode: String, Comparable, Sendable {
    case cool
    case warm
    case hot
    case critical

    private var rank: Int {
        switch self {
        case .cool: return 0
        case .warm: return 1
        case .hot: return 2
        case .critical: return 3
        }
    }

    public static func < (lhs: SchedulerMode, rhs: SchedulerMode) -> Bool {
        lhs.rank < rhs.rank
    }
}

public enum ModelChoice: String, Comparable, Sendable {
    case small
    case medium
    case large

    private var rank: Int {
        switch self {
        case .small: return 0
        case .medium: return 1
        case .large: return 2
        }
    }

    public static func < (lhs: ModelChoice, rhs: ModelChoice) -> Bool {
        lhs.rank < rhs.rank
    }
}

public enum TaskKind: String, Sendable {
    case finalAnswer
    case verification
    case explanation
}

public struct SpeculationDecision: Equatable, Sendable {
    public var mode: SpeculationMode
    public var maxDraft: Int
    public var reason: String

    public var enabled: Bool { mode != .off }

    public init(mode: SpeculationMode, maxDraft: Int = 0, reason: String) {
        self.mode = mode
        self.maxDraft = maxDraft
        self.reason = reason
    }
}

public struct SchedulingSignal: Sendable {
    /// 最近一轮解码速度（0 = 未知）
    public var tokensPerSecond: Double
    /// 近期长窗/中位解码速度（0 = 无历史）
    public var tokensPerSecondLong: Double
    /// 最近 P90 延迟（秒；0 = 未知）
    public var latencyP90: Double
    public var thermal: ThermalLevel
    public var charging: Bool
    public var lowPowerMode: Bool
    /// 0...1；负数 = 未知
    public var batteryLevel: Double
    /// 0 = 未知
    public var availableMemoryMB: Int
    public var taskKind: TaskKind
    /// 007：任务特征与模型/历史接受率
    public var usesTools: Bool
    public var usesGrammar: Bool
    public var expectedOutputTokens: Int
    public var acceptanceRate: Double
    public var modelWeightGB: Double

    public init(tokensPerSecond: Double = 0,
                tokensPerSecondLong: Double = 0,
                latencyP90: Double = 0,
                thermal: ThermalLevel = .nominal,
                charging: Bool = false,
                lowPowerMode: Bool = false,
                batteryLevel: Double = -1,
                availableMemoryMB: Int = 0,
                taskKind: TaskKind = .finalAnswer,
                usesTools: Bool = false,
                usesGrammar: Bool = false,
                expectedOutputTokens: Int = 0,
                acceptanceRate: Double = -1,
                modelWeightGB: Double = 0) {
        self.tokensPerSecond = tokensPerSecond
        self.tokensPerSecondLong = tokensPerSecondLong
        self.latencyP90 = latencyP90
        self.thermal = thermal
        self.charging = charging
        self.lowPowerMode = lowPowerMode
        self.batteryLevel = batteryLevel
        self.availableMemoryMB = availableMemoryMB
        self.taskKind = taskKind
        self.usesTools = usesTools
        self.usesGrammar = usesGrammar
        self.expectedOutputTokens = expectedOutputTokens
        self.acceptanceRate = acceptanceRate
        self.modelWeightGB = modelWeightGB
    }
}

public struct SchedulingDecision: Equatable, Sendable {
    public var mode: SchedulerMode
    public var model: ModelChoice
    public var specDecode: Bool
    /// 007：投机策略（off/ngram + 自适应 n_max + 可解释原因）
    public var speculation: SpeculationDecision
    /// nil = 不额外限制；执行侧与题目自身 maxTokens 取 min
    public var maxTokensCap: Int?
    /// 下一题前的主动让热时间；v0 只有 hot/critical 非零
    public var delayBeforeNext: TimeInterval
    public var reason: String

    public init(mode: SchedulerMode,
                model: ModelChoice,
                specDecode: Bool,
                speculation: SpeculationDecision? = nil,
                maxTokensCap: Int?,
                delayBeforeNext: TimeInterval,
                reason: String) {
        self.mode = mode
        self.model = model
        self.specDecode = specDecode
        self.speculation = speculation ?? SpeculationDecision(
            mode: specDecode ? .ngram : .off, reason: specDecode ? "legacy spec flag" : "legacy off")
        self.maxTokensCap = maxTokensCap
        self.delayBeforeNext = delayBeforeNext
        self.reason = reason
    }
}

public struct SchedulerConfig: Sendable {
    /// 低于此值视为“已经掉速”，连续 downgradeWindows 次后降一档
    public var floorTPS: Double
    /// 高于此值才允许回升；避免在 44–50 平台附近来回抖
    public var recoverTPS: Double
    /// 连续多少个决策窗口低于 floorTPS 才降档（app 每道题调用一次）
    public var downgradeWindows: Int
    /// 高 TPS 持续多久才升一档
    public var upgradeHold: TimeInterval
    /// 可用内存低于此值直接至少 hot
    public var lowMemoryMB: Int
    /// 电量低于此值直接 critical
    public var criticalBattery: Double

    public init(floorTPS: Double = 50,
                recoverTPS: Double = 62,
                downgradeWindows: Int = 2,
                upgradeHold: TimeInterval = 20,
                lowMemoryMB: Int = 800,
                criticalBattery: Double = 0.15) {
        self.floorTPS = floorTPS
        self.recoverTPS = recoverTPS
        self.downgradeWindows = downgradeWindows
        self.upgradeHold = upgradeHold
        self.lowMemoryMB = lowMemoryMB
        self.criticalBattery = criticalBattery
    }
}

public final class ThermalScheduler {
    public private(set) var mode: SchedulerMode = .cool
    private let config: SchedulerConfig
    private var lowStreak = 0
    private var highSince: Date?
    private var specLowStreak = 0
    private var specAutoDisabled = false

    public init(config: SchedulerConfig = SchedulerConfig()) {
        self.config = config
    }

    public func reset() {
        mode = .cool
        lowStreak = 0
        highSince = nil
        specLowStreak = 0
        specAutoDisabled = false
    }

    /// 007：每次投机请求结束后回报 accepted/proposed；连续 50 轮接受率 <25% 自动降级。
    public func recordSpeculation(accepted: Int, proposed: Int) {
        guard proposed > 0 else { return }
        let rate = Double(accepted) / Double(proposed)
        if rate < 0.25 {
            specLowStreak += 1
            if specLowStreak >= 50 { specAutoDisabled = true }
        } else {
            specLowStreak = 0
        }
    }

    /// 每个题/步骤边界调用一次；执行侧不要在 token 中间切模型（KV/加载代价）。
    public func decide(signal: SchedulingSignal, now: Date = Date()) -> SchedulingDecision {
        var reasons: [String] = []

        // 硬约束：这些条件下不允许比 hardFloor 更“快/更省”的档位。
        // 注意 charging 只抬到 warm，不直接 hot——充电确实更差，但不应一插电就把模型打小。
        var hardFloor: SchedulerMode = .cool
        if signal.thermal >= .critical {
            hardFloor = .critical
            reasons.append("thermal=critical")
        } else if signal.thermal >= .serious {
            hardFloor = max(hardFloor, .hot)
            reasons.append("thermal=serious")
        } else if signal.thermal >= .fair {
            hardFloor = max(hardFloor, .warm)
            reasons.append("thermal=fair")
        }
        if signal.batteryLevel >= 0 && signal.batteryLevel < config.criticalBattery {
            hardFloor = .critical
            reasons.append("battery<15%")
        }
        if signal.availableMemoryMB > 0 && signal.availableMemoryMB < config.lowMemoryMB {
            hardFloor = max(hardFloor, .hot)
            reasons.append("memory<\(config.lowMemoryMB)MB")
        }
        if signal.lowPowerMode {
            hardFloor = max(hardFloor, .warm)
            reasons.append("lowPower")
        }
        if signal.charging {
            hardFloor = max(hardFloor, .warm)
            reasons.append("charging")
        }

        var candidate = max(mode, hardFloor)
        let tps = signal.tokensPerSecondLong

        if tps > 0 {
            if tps < config.floorTPS {
                // 领先信号：thermal 还没报，速度已经掉了；连续 N 次才降档，避免单题抖动
                lowStreak += 1
                highSince = nil
                if lowStreak >= config.downgradeWindows {
                    candidate = max(candidate, nextLower(mode))
                    lowStreak = 0
                    reasons.append("tps<\(Int(config.floorTPS))x\(config.downgradeWindows)")
                }
            } else if tps >= config.recoverTPS, canUpgrade(signal: signal, hardFloor: hardFloor) {
                lowStreak = 0
                if highSince == nil {
                    highSince = now
                }
                // 迟滞：必须持续 upgradeHold 秒，防止在平台边缘来回切模型
                if let since = highSince, now.timeIntervalSince(since) >= config.upgradeHold {
                    candidate = max(previousHigher(mode), hardFloor)
                    highSince = nil
                    reasons.append("tps>=\(Int(config.recoverTPS)) for \(Int(config.upgradeHold))s")
                }
            } else {
                lowStreak = 0
                highSince = nil
            }
        } else {
            reasons.append("tps=unknown")
            highSince = nil
        }

        mode = max(hardFloor, candidate)
        let spec = speculationDecision(signal: signal, mode: mode)
        return decision(for: mode, spec: spec, reasons: reasons)
    }

    private func speculationDecision(signal: SchedulingSignal, mode: SchedulerMode) -> SpeculationDecision {
        if specAutoDisabled {
            return SpeculationDecision(mode: .off, reason: "连续 50 轮接受率<25%，自动降级")
        }
        if signal.usesTools {
            return SpeculationDecision(mode: .off, reason: "tool_call 禁用投机")
        }
        if signal.usesGrammar {
            return SpeculationDecision(mode: .off, reason: "JSON/grammar 禁用投机")
        }
        if signal.expectedOutputTokens > 0 && signal.expectedOutputTokens < 100 {
            return SpeculationDecision(mode: .off, reason: "预计输出<100 token")
        }
        if signal.thermal >= .serious {
            return SpeculationDecision(mode: .off, reason: "thermal=\(signal.thermal)")
        }
        if signal.lowPowerMode {
            return SpeculationDecision(mode: .off, reason: "低电量模式")
        }
        if signal.availableMemoryMB > 0 && signal.availableMemoryMB < 800 {
            return SpeculationDecision(mode: .off, reason: "可用内存<800MB")
        }
        if mode != .cool {
            return SpeculationDecision(mode: .off, reason: "调度模式=\(mode.rawValue)")
        }
        // 006 实测：1.7B 负收益；只对 0.6B 级权重开放，未知权重保守关闭
        guard signal.modelWeightGB > 0 && signal.modelWeightGB <= 1.0 else {
            return SpeculationDecision(mode: .off, reason: "模型权重不适用（\(String(format: "%.2f", signal.modelWeightGB))GB）")
        }
        let maxDraft = signal.acceptanceRate >= 0 && signal.acceptanceRate < 0.4 ? 4 : 8
        return SpeculationDecision(mode: .ngram, maxDraft: maxDraft,
                                   reason: "0.6B+cool，接受率\(signal.acceptanceRate < 0 ? "unknown" : String(format: "%.0f%%", signal.acceptanceRate * 100))")
    }

    private func canUpgrade(signal: SchedulingSignal, hardFloor: SchedulerMode) -> Bool {
        guard hardFloor == .cool else { return false }
        guard signal.thermal == .nominal, !signal.charging, !signal.lowPowerMode else { return false }
        if signal.availableMemoryMB > 0 && signal.availableMemoryMB < config.lowMemoryMB { return false }
        if signal.batteryLevel >= 0 && signal.batteryLevel < config.criticalBattery { return false }
        return true
    }

    /// 掉速时一次只降一档；hot 不再因纯速度掉到 critical（critical 只由硬约束触发）
    private func nextLower(_ mode: SchedulerMode) -> SchedulerMode {
        switch mode {
        case .cool: return .warm
        case .warm: return .hot
        case .hot: return .hot
        case .critical: return .critical
        }
    }

    private func previousHigher(_ mode: SchedulerMode) -> SchedulerMode {
        switch mode {
        case .cool: return .cool
        case .warm: return .cool
        case .hot: return .warm
        case .critical: return .hot
        }
    }

    private func decision(for mode: SchedulerMode, spec: SpeculationDecision,
                          reasons: [String]) -> SchedulingDecision {
        let reason = reasons.isEmpty ? "stable" : reasons.joined(separator: "; ")
        switch mode {
        case .cool:
            return SchedulingDecision(mode: .cool, model: .large, specDecode: spec.enabled,
                                      speculation: spec,
                                      maxTokensCap: nil, delayBeforeNext: 0, reason: reason)
        case .warm:
            return SchedulingDecision(mode: .warm, model: .medium, specDecode: false,
                                      speculation: spec,
                                      maxTokensCap: 384, delayBeforeNext: 0, reason: reason)
        case .hot:
            return SchedulingDecision(mode: .hot, model: .small, specDecode: false,
                                      speculation: spec,
                                      maxTokensCap: 256, delayBeforeNext: 0.8, reason: reason)
        case .critical:
            return SchedulingDecision(mode: .critical, model: .small, specDecode: false,
                                      speculation: spec,
                                      maxTokensCap: 128, delayBeforeNext: 2.0, reason: reason)
        }
    }
}