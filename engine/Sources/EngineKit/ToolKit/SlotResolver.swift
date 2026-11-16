import Foundation

/// 确定性槽位解析：日历/提醒的日期与时刻由规则计算，模型只负责工具选择与文本槽。
/// 与数学线「模型 + CAS」同一哲学：确定性槽位不交给模型算术。
/// 规则与探针一致（docs/评测/级联探针-20261116.md）；默认开关 off，A/B 后再默认开启。
public enum SlotResolver {
    /// 全局 A/B 开关；调用方显式开启后才覆盖模型输出。
    public static var isEnabled = false

    public struct DateParts: Equatable, Sendable {
        public let year: Int
        public let month: Int
        public let day: Int
    }

    public struct Clock: Equatable, Sendable {
        public let hour: Int
        public let minute: Int
    }

    public struct Resolved: Sendable {
        public let date: DateParts?
        public let time: Clock?
        public let rule: String
    }

    private struct DateHit {
        let parts: DateParts
        let rule: String
    }

    private struct TimeHit {
        let clock: Clock
        let rule: String
    }

    /// 只解析事件子句中的日期/时刻；多个不同候选或无法解析时返回 nil（不覆盖模型输出）。
    public static func resolve(_ text: String, now: Date, calendar: Calendar = .current) -> Resolved? {
        let date = resolveDate(text, now: now, calendar: calendar)
        let time = resolveTime(text)
        guard date != nil || time != nil else { return nil }
        let rule = [date?.rule, time?.rule].compactMap { $0 }.joined(separator: "+")
        return Resolved(date: date?.parts, time: time?.clock, rule: rule)
    }

    /// 用解析结果覆盖工具参数；日期/时刻之外（title/location/note）保持模型输出。
    public static func apply(to arguments: [String: Any], toolName: String,
                             resolved: Resolved, calendar: Calendar = .current) -> [String: Any] {
        var args = arguments
        switch toolName {
        case "add_calendar_event":
            guard let startRaw = args["start_time"] as? String,
                  let start = parseDateTime(startRaw, calendar: calendar) else { return args }
            let end = (args["end_time"] as? String).flatMap { parseDateTime($0, calendar: calendar) }
            // 保留模型给的时长（1 分钟到 12 小时），缺失时按训练契约的 1 小时
            let duration = max(60, min(12 * 3600, end?.timeIntervalSince(start) ?? 3600))
            var newStart = start
            if let d = resolved.date { newStart = replacingDate(newStart, with: d, calendar: calendar) }
            if let t = resolved.time { newStart = replacingTime(newStart, with: t, calendar: calendar) }
            args["start_time"] = format(newStart, calendar: calendar)
            args["end_time"] = format(newStart.addingTimeInterval(duration), calendar: calendar)
        case "set_reminder":
            guard let raw = args["remind_time"] as? String,
                  let dt = parseDateTime(raw, calendar: calendar) else { return args }
            var new = dt
            if let d = resolved.date { new = replacingDate(new, with: d, calendar: calendar) }
            if let t = resolved.time { new = replacingTime(new, with: t, calendar: calendar) }
            args["remind_time"] = format(new, calendar: calendar)
        default:
            break
        }
        return args
    }

    // MARK: - 日期

    private static func resolveDate(_ text: String, now: Date, calendar: Calendar) -> DateHit? {
        let startOfDay = calendar.startOfDay(for: now)
        let weekday = calendar.component(.weekday, from: startOfDay) // 1=周日 … 7=周六
        let mondayOffset = (weekday + 5) % 7
        guard let monday = calendar.date(byAdding: .day, value: -mondayOffset, to: startOfDay) else {
            return nil
        }
        let work = NSMutableString(string: text)
        var hits: [DateHit] = []

        func add(days: Int, rule: String) {
            guard let d = calendar.date(byAdding: .day, value: days, to: startOfDay) else { return }
            hits.append(DateHit(parts: parts(d, calendar: calendar), rule: rule))
        }
        func addWeekday(_ index: Int, weekOffset: Int, rule: String) {
            guard let d = calendar.date(byAdding: .day, value: weekOffset + index, to: monday) else { return }
            // 「这周五/周五」若已过，顺延到下周；下周/下下周不做过期顺延
            let fixed = (weekOffset == 0 && d < startOfDay)
                ? (calendar.date(byAdding: .day, value: 7, to: d) ?? d) : d
            hits.append(DateHit(parts: parts(fixed, calendar: calendar), rule: rule))
        }
        func addAbsolute(_ year: Int, _ month: Int, _ day: Int, rule: String) {
            guard let d = calendar.date(from: DateComponents(year: year, month: month, day: day)) else { return }
            // 今年已过去的绝对日期不覆盖（避免把「11月8号」推成明年）
            let currentYear = calendar.component(.year, from: startOfDay)
            if year == currentYear && d < startOfDay { return }
            hits.append(DateHit(parts: parts(d, calendar: calendar), rule: rule))
        }

        applyRule(#"大后天"#, in: work) { _ in add(days: 3, rule: "大后天") }
        applyRule(#"后天"#, in: work) { _ in add(days: 2, rule: "后天") }
        applyRule(#"明天|明早|明晚"#, in: work) { _ in add(days: 1, rule: "明天") }
        applyRule(#"今天|今晚"#, in: work) { _ in add(days: 0, rule: "今天") }
        applyRule(#"下下周([一二三四五六日天])"#, in: work) { g in
            if let i = weekdayIndex(g.first ?? "") { addWeekday(i, weekOffset: 14, rule: "下下周") }
        }
        applyRule(#"下周([一二三四五六日天])"#, in: work) { g in
            if let i = weekdayIndex(g.first ?? "") { addWeekday(i, weekOffset: 7, rule: "下周") }
        }
        applyRule(#"(?:这周|本周)([一二三四五六日天])"#, in: work) { g in
            if let i = weekdayIndex(g.first ?? "") { addWeekday(i, weekOffset: 0, rule: "这周") }
        }
        applyRule(#"(?:星期|(?<!上)周)([一二三四五六日天])"#, in: work) { g in
            if let i = weekdayIndex(g.first ?? "") { addWeekday(i, weekOffset: 0, rule: "周X") }
        }
        applyRule(#"明年\s*(\d{1,2})月\s*(\d{1,2})[号日]"#, in: work) { g in
            guard g.count >= 2, let m = Int(g[0]), let d = Int(g[1]),
                  let year = calendar.dateComponents([.year], from: startOfDay).year else { return }
            addAbsolute(year + 1, m, d, rule: "明年")
        }
        applyRule(#"这个月\s*(\d{1,2})[号日]"#, in: work) { g in
            let comps = calendar.dateComponents([.year, .month], from: startOfDay)
            guard let d = Int(g.first ?? ""), let y = comps.year, let m = comps.month else { return }
            addAbsolute(y, m, d, rule: "这个月")
        }
        applyRule(#"(\d{1,2})月\s*(\d{1,2})[号日]"#, in: work) { g in
            guard g.count >= 2, let m = Int(g[0]), let d = Int(g[1]),
                  let y = calendar.dateComponents([.year], from: startOfDay).year else { return }
            let currentMonth = calendar.component(.month, from: startOfDay)
            // 月份已过 → 明年（如 11 月说「1月5日」）；当月已过的日子由 addAbsolute 拒绝
            addAbsolute(m < currentMonth ? y + 1 : y, m, d, rule: "N月N日")
        }

        let distinct = Set(hits.map { "\($0.parts.year)-\($0.parts.month)-\($0.parts.day)" })
        guard distinct.count == 1, let hit = hits.first else { return nil }
        return hit
    }

    /// 在可变串上匹配并遮蔽（保持长度不变，后续规则不会重复命中同一段）
    private static func applyRule(_ pattern: String, in work: NSMutableString,
                                  handler: ([String]) -> Void) {
        guard let re = try? NSRegularExpression(pattern: pattern) else { return }
        let current = work as String
        let ns = current as NSString
        let matches = re.matches(in: current, range: NSRange(location: 0, length: ns.length))
        for m in matches {
            var groups: [String] = []
            if m.numberOfRanges > 1 {
                for i in 1..<m.numberOfRanges {
                    let r = m.range(at: i)
                    groups.append(r.location == NSNotFound ? "" : ns.substring(with: r))
                }
            }
            handler(groups)
            work.replaceCharacters(in: m.range, with: String(repeating: " ", count: m.range.length))
        }
    }

    // MARK: - 时刻

    private static func resolveTime(_ text: String) -> TimeHit? {
        let pattern = #"(上午|下午|晚上|傍晚|中午|早上|明早|今晚|明晚)?\s*([零一二两三四五六七八九十\d]{1,3})\s*点\s*(半|\d{1,2}分)?"#
        guard let re = try? NSRegularExpression(pattern: pattern) else { return nil }
        let ns = text as NSString
        var hits: [TimeHit] = []
        for m in re.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
            let period = m.range(at: 1).location == NSNotFound ? "" : ns.substring(with: m.range(at: 1))
            let numStr = ns.substring(with: m.range(at: 2))
            guard let n = chineseNumber(numStr), n >= 0, n <= 24 else { continue }
            var hour = n
            if ["下午", "晚上", "今晚", "明晚", "傍晚"].contains(period), hour < 12 { hour += 12 }
            let frac = m.range(at: 3).location == NSNotFound ? "" : ns.substring(with: m.range(at: 3))
            let minute: Int
            if frac == "半" {
                minute = 30
            } else if frac.hasSuffix("分") {
                minute = Int(frac.dropLast()) ?? 0
            } else {
                minute = 0
            }
            hits.append(TimeHit(clock: Clock(hour: hour % 24, minute: minute), rule: "时刻"))
        }
        if hits.isEmpty, text.contains("中午") {
            return TimeHit(clock: Clock(hour: 12, minute: 0), rule: "中午")
        }
        let distinct = Set(hits.map { "\($0.clock.hour):\($0.clock.minute)" })
        guard distinct.count == 1, let hit = hits.first else { return nil }
        return hit
    }

    private static func chineseNumber(_ s: String) -> Int? {
        if let n = Int(s) { return n }
        let map: [Character: Int] = ["零": 0, "一": 1, "二": 2, "两": 2, "三": 3,
                                     "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9]
        if s == "十" { return 10 }
        if let idx = s.firstIndex(of: "十") {
            let tensPart = String(s[..<idx])
            let onesPart = String(s[s.index(after: idx)...])
            let tens = tensPart.isEmpty ? 1 : (map[tensPart.first!] ?? 1)
            let ones = onesPart.isEmpty ? 0 : (map[onesPart.first!] ?? 0)
            return tens * 10 + ones
        }
        guard s.count == 1, let c = s.first else { return nil }
        return map[c]
    }

    private static func weekdayIndex(_ s: String) -> Int? {
        switch s {
        case "一": return 0
        case "二": return 1
        case "三": return 2
        case "四": return 3
        case "五": return 4
        case "六": return 5
        case "日", "天": return 6
        default: return nil
        }
    }

    // MARK: - 日期工具

    private static func parts(_ date: Date, calendar: Calendar) -> DateParts {
        let c = calendar.dateComponents([.year, .month, .day], from: date)
        return DateParts(year: c.year ?? 0, month: c.month ?? 0, day: c.day ?? 0)
    }

    private static func parseDateTime(_ s: String, calendar: Calendar) -> Date? {
        formatter(calendar: calendar).date(from: s)
    }

    private static func format(_ d: Date, calendar: Calendar) -> String {
        formatter(calendar: calendar).string(from: d)
    }

    private static func formatter(calendar: Calendar) -> DateFormatter {
        let f = DateFormatter()
        f.calendar = calendar
        f.timeZone = calendar.timeZone
        f.locale = Locale(identifier: "en_US_POSIX")
        f.dateFormat = "yyyy-MM-dd HH:mm"
        return f
    }

    private static func replacingDate(_ d: Date, with p: DateParts, calendar: Calendar) -> Date {
        var c = calendar.dateComponents([.hour, .minute], from: d)
        c.year = p.year
        c.month = p.month
        c.day = p.day
        c.second = 0
        return calendar.date(from: c) ?? d
    }

    private static func replacingTime(_ d: Date, with t: Clock, calendar: Calendar) -> Date {
        var c = calendar.dateComponents([.year, .month, .day], from: d)
        c.hour = t.hour
        c.minute = t.minute
        c.second = 0
        return calendar.date(from: c) ?? d
    }
}
