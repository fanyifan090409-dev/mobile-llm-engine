import Testing
import Foundation
@testable import EngineKit

@Suite("ThermalScheduler 多旋钮调度")
struct ThermalSchedulerTests {
    private func signal(_ tps: Double,
                        thermal: ThermalLevel = .nominal,
                        charging: Bool = false,
                        lowPower: Bool = false,
                        battery: Double = -1,
                        memory: Int = 0,
                        modelGB: Double = 0.55,
                        tools: Bool = false,
                        grammar: Bool = false,
                        expected: Int = 0,
                        acceptance: Double = -1) -> SchedulingSignal {
        SchedulingSignal(tokensPerSecond: tps,
                         tokensPerSecondLong: tps,
                         thermal: thermal,
                         charging: charging,
                         lowPowerMode: lowPower,
                         batteryLevel: battery,
                         availableMemoryMB: memory,
                         usesTools: tools,
                         usesGrammar: grammar,
                         expectedOutputTokens: expected,
                         acceptanceRate: acceptance,
                         modelWeightGB: modelGB)
    }

    @Test("初始无历史：cool / large / spec on / 不 cap")
    func initialCool() {
        let scheduler = ThermalScheduler()
        let decision = scheduler.decide(signal: signal(0))
        #expect(decision.mode == .cool)
        #expect(decision.model == .large)
        #expect(decision.specDecode)
        #expect(decision.maxTokensCap == nil)
        #expect(decision.delayBeforeNext == 0)
    }

    @Test("thermal nominal 但 tps 连续两次低于 floor：降到 warm")
    func lowTPSWarms() {
        let scheduler = ThermalScheduler()
        let first = scheduler.decide(signal: signal(40))
        #expect(first.mode == .cool)
        let second = scheduler.decide(signal: signal(40))
        #expect(second.mode == .warm)
        #expect(second.model == .medium)
        #expect(second.specDecode == false)
        #expect(second.maxTokensCap == 384)
    }

    @Test("充电至少 warm，不允许 cool")
    func chargingAtLeastWarm() {
        let scheduler = ThermalScheduler()
        let decision = scheduler.decide(signal: signal(70, charging: true))
        #expect(decision.mode == .warm)
        #expect(decision.specDecode == false)
    }

    @Test("serious→hot，critical→critical")
    func thermalHardConstraints() {
        let serious = ThermalScheduler().decide(signal: signal(70, thermal: .serious))
        #expect(serious.mode == .hot)
        #expect(serious.model == .small)
        #expect(serious.maxTokensCap == 256)
        #expect(serious.delayBeforeNext == 0.8)

        let critical = ThermalScheduler().decide(signal: signal(70, thermal: .critical))
        #expect(critical.mode == .critical)
        #expect(critical.model == .small)
        #expect(critical.maxTokensCap == 128)
        #expect(critical.delayBeforeNext == 2.0)
    }

    @Test("低电量→critical，低内存→至少 hot")
    func powerAndMemoryConstraints() {
        let battery = ThermalScheduler().decide(signal: signal(70, battery: 0.10))
        #expect(battery.mode == .critical)

        let memory = ThermalScheduler().decide(signal: signal(70, memory: 500))
        #expect(memory.mode == .hot)
    }

    @Test("高 TPS 要持续 upgradeHold 才回升")
    func upgradeHysteresis() {
        let scheduler = ThermalScheduler()
        _ = scheduler.decide(signal: signal(40))
        _ = scheduler.decide(signal: signal(40))
        #expect(scheduler.mode == .warm)

        let t0 = Date()
        let at0 = scheduler.decide(signal: signal(70), now: t0)
        #expect(at0.mode == .warm)   // 刚开始高，不立刻升

        let at10 = scheduler.decide(signal: signal(70), now: t0.addingTimeInterval(10))
        #expect(at10.mode == .warm)

        let at21 = scheduler.decide(signal: signal(70), now: t0.addingTimeInterval(21))
        #expect(at21.mode == .cool)
    }

    @Test("高 TPS 不能覆盖 serious 硬约束")
    func highTPSDoesNotOverrideSerious() {
        let scheduler = ThermalScheduler()
        let t0 = Date()
        _ = scheduler.decide(signal: signal(70, thermal: .serious), now: t0)
        let later = scheduler.decide(signal: signal(70, thermal: .serious), now: t0.addingTimeInterval(30))
        #expect(later.mode == .hot)
    }

    @Test("纯掉速最多到 hot，不因速度进 critical")
    func speedDropNeverCritical() {
        let scheduler = ThermalScheduler()
        for _ in 0..<6 {
            _ = scheduler.decide(signal: signal(40))
        }
        #expect(scheduler.mode == .hot)
    }

    @Test("reset 回 cool")
    func resetReturnsCool() {
        let scheduler = ThermalScheduler()
        _ = scheduler.decide(signal: signal(40))
        _ = scheduler.decide(signal: signal(40))
        #expect(scheduler.mode == .warm)
        scheduler.reset()
        let decision = scheduler.decide(signal: signal(0))
        #expect(decision.mode == .cool)
    }

    @Test("007：0.6B cool 才开 ngram，1.7B/工具/grammar/短答关闭")
    func speculationPolicyMatrix() {
        let scheduler = ThermalScheduler()
        let small = scheduler.decide(signal: signal(70))
        #expect(small.speculation.mode == .ngram)
        #expect(small.speculation.maxDraft == 8)

        let large = ThermalScheduler().decide(signal: signal(70, modelGB: 1.47))
        #expect(large.speculation.mode == .off)
        #expect(large.speculation.reason.contains("模型权重"))

        let tool = ThermalScheduler().decide(signal: signal(70, tools: true))
        #expect(tool.speculation.mode == .off)
        let grammar = ThermalScheduler().decide(signal: signal(70, grammar: true))
        #expect(grammar.speculation.mode == .off)
        let short = ThermalScheduler().decide(signal: signal(70, expected: 64))
        #expect(short.speculation.mode == .off)
    }

    @Test("007：热/内存/低电关闭，接受率低时降 maxDraft")
    func speculationConstraints() {
        #expect(ThermalScheduler().decide(signal: signal(70, thermal: .serious)).speculation.mode == .off)
        #expect(ThermalScheduler().decide(signal: signal(70, memory: 500)).speculation.mode == .off)
        #expect(ThermalScheduler().decide(signal: signal(70, lowPower: true)).speculation.mode == .off)
        let lowAccept = ThermalScheduler().decide(signal: signal(70, acceptance: 0.2))
        #expect(lowAccept.speculation.mode == .ngram)
        #expect(lowAccept.speculation.maxDraft == 4)
    }

    @Test("007：连续 50 轮低接受率自动降级")
    func lowAcceptanceAutoOff() {
        let scheduler = ThermalScheduler()
        for _ in 0..<49 {
            scheduler.recordSpeculation(accepted: 1, proposed: 8)
        }
        #expect(scheduler.decide(signal: signal(70)).speculation.mode == .ngram)
        scheduler.recordSpeculation(accepted: 1, proposed: 8)
        let disabled = scheduler.decide(signal: signal(70))
        #expect(disabled.speculation.mode == .off)
        #expect(disabled.speculation.reason.contains("50"))
    }
}