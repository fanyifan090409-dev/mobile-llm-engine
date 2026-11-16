import Testing
import Foundation
@testable import EngineKit

private func slotCalendar() -> Calendar {
    var cal = Calendar(identifier: .gregorian)
    cal.timeZone = TimeZone(identifier: "Asia/Shanghai")!
    return cal
}

private func slotNow() -> Date {
    slotCalendar().date(from: DateComponents(year: 2026, month: 11, day: 16, hour: 8, minute: 0))!
}

@Suite("SlotResolver 确定性槽位")
struct SlotResolverTests {
    private let calendar = slotCalendar()
    private var now: Date { slotNow() }

    @Test("相对日期与时刻")
    func relativeDates() {
        let cases: [(String, Int, Int, Int, Int, Int)] = [
            ("明天下午三点开会", 2026, 11, 17, 15, 0),
            ("后天上午十点", 2026, 11, 18, 10, 0),
            ("大后天晚上七点", 2026, 11, 19, 19, 0),
            ("今晚九点", 2026, 11, 16, 21, 0),
            ("这周六中午", 2026, 11, 21, 12, 0),
            ("下周一早上八点半", 2026, 11, 23, 8, 30),
            ("下周三下午两点", 2026, 11, 25, 14, 0),
            ("周日傍晚六点", 2026, 11, 22, 18, 0),
            ("这个月20号晚上八点", 2026, 11, 20, 20, 0),
            ("12月8号下午两点", 2026, 12, 8, 14, 0),
            ("明年1月5日上午九点", 2027, 1, 5, 9, 0),
        ]
        for (text, year, month, day, hour, minute) in cases {
            let r = SlotResolver.resolve(text, now: now, calendar: calendar)
            #expect(r?.date?.year == year, "\(text) 年")
            #expect(r?.date?.month == month, "\(text) 月")
            #expect(r?.date?.day == day, "\(text) 日")
            #expect(r?.time?.hour == hour, "\(text) 时")
            #expect(r?.time?.minute == minute, "\(text) 分")
        }
    }

    @Test("冲突与无关日期不覆盖")
    func conflicts() {
        #expect(SlotResolver.resolve("明天下午三点，后天上午十点", now: now, calendar: calendar) == nil)
        let unrelated = SlotResolver.resolve("明天开会，地点是上周去的那家", now: now, calendar: calendar)
        #expect(unrelated?.date?.day == 17)
        #expect(unrelated?.time == nil)
        #expect(SlotResolver.resolve("帮我写一段话", now: now, calendar: calendar) == nil)
        // 「上周五」不是本周五，不覆盖
        #expect(SlotResolver.resolve("上周五下午三点的会", now: now, calendar: calendar)?.date == nil)
    }

    @Test("apply 保留模型时长并覆盖日期/时刻")
    func applyCalendar() {
        let args: [String: Any] = [
            "title": "开会",
            "start_time": "2026-01-01 15:00",
            "end_time": "2026-01-01 16:30",
            "location": "",
            "note": "",
        ]
        let resolved = SlotResolver.resolve("明天下午三点开会", now: now, calendar: calendar)!
        let out = SlotResolver.apply(to: args, toolName: "add_calendar_event",
                                     resolved: resolved, calendar: calendar)
        #expect(out["start_time"] as? String == "2026-11-17 15:00")
        #expect(out["end_time"] as? String == "2026-11-17 16:30")
        #expect(out["title"] as? String == "开会")
    }

    @Test("apply 提醒时间")
    func applyReminder() {
        let args: [String: Any] = ["content": "吃药", "remind_time": "2026-01-01 09:00"]
        let resolved = SlotResolver.resolve("后天上午十点提醒我吃药", now: now, calendar: calendar)!
        let out = SlotResolver.apply(to: args, toolName: "set_reminder",
                                     resolved: resolved, calendar: calendar)
        #expect(out["remind_time"] as? String == "2026-11-18 10:00")
    }

    @Test("WorkerDispatcher 集成：开关开时覆盖，关时保持原值")
    func dispatcherIntegration() async throws {
        let model = """
        <tool_call>
        {"name": "add_calendar_event", "arguments": {"title": "开会", "start_time": "2026-01-01 15:00", "end_time": "2026-01-01 16:00", "location": "", "note": ""}}
        </tool_call>
        """
        let profile = WorkerProfile(
            name: "calendar_worker",
            systemPrompt: "SYS",
            modelURL: URL(fileURLWithPath: "/tmp/not-used.gguf"),
            quant: "Q5_K_M",
            context: 2048,
            thinkTags: true,
            needsDateTable: false)
        let dispatcher = WorkerDispatcher(profiles: [profile], runner: { _, _ in model })

        let on = try await dispatcher.dispatch(
            worker: "calendar_worker", task: "明天下午三点开会", now: now, enableSlots: true)
        #expect(on.arguments["start_time"] == "2026-11-17 15:00")
        #expect(on.slotRule != nil)
        #expect(on.originalArguments?["start_time"] == "2026-01-01 15:00")

        let off = try await dispatcher.dispatch(
            worker: "calendar_worker", task: "明天下午三点开会", now: now, enableSlots: false)
        #expect(off.arguments["start_time"] == "2026-01-01 15:00")
        #expect(off.slotRule == nil)
    }
}
