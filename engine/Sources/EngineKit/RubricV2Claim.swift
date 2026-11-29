import Foundation

// Rubric v2 typed claim 端侧模型与确定性验证器（M4）。
//
// 端侧已移植：numeric / interval / manual。
// symbolic / shape / justification 明确返回 unknown（需 Python 参考实现或人工复核），
// 不假装端侧能判，避免把“未移植”误当成“学生做错”。

public enum RubricClaimKind: String, Codable, Sendable {
    case numeric
    case symbolic
    case shape
    case interval
    case justification
    case manual
    case equationValue = "equation_value"
    case valueSet = "value_set"
}

public enum RubricEvidenceTarget: String, Codable, Sendable {
    case steps
    case finalAnswer
    case any
}

public struct RubricExpectedValue: Codable, Sendable {
    public var ref: String
    public var value: String
}

public struct RubricTolerance: Codable, Sendable {
    public var abs: Double
    public var rel: Double?
}

public struct RubricIntervalSpec: Codable, Sendable {
    public var lo: String
    public var hi: String
    public var loClosed: Bool
    public var hiClosed: Bool
    public var closedOptional: Bool? = nil
}

public struct RubricV2Unit: Codable, Sendable, Identifiable {
    public var id: String
    public var kind: RubricClaimKind
    public var title: String
    public var points: Double
    public var evidenceTarget: RubricEvidenceTarget
    public var expected: RubricExpectedValue?
    public var tolerance: RubricTolerance?
    public var pattern: String?
    public var interval: RubricIntervalSpec?
    public var keywords: [String]?
    public var requiresManualReview: Bool?
    public var dependsOn: [String]?
    public var origin: String?
    public var compileNote: String?
    public var lhs: String? = nil
    public var compare: String? = nil
    public var allowBareValue: Bool? = nil
    public var values: [String]? = nil
    public var mode: String? = nil
    public var allowed: [String]? = nil
    public var variable: String? = nil
}

public struct RubricV2Task: Codable, Sendable {
    public var taskId: String
    public var title: String
    public var units: [RubricV2Unit]
}

public struct RubricV2File: Codable, Sendable {
    public var schemaVersion: Int
    public var tasks: [RubricV2Task]
}

public enum ClaimOutcome: String, Codable, Sendable {
    case verified
    case refuted
    case unknown
}

public struct ClaimVerdict: Codable, Sendable {
    public var outcome: ClaimOutcome
    public var verifier: String
    public var detail: String
    public var certificate: [String: String]

    public init(outcome: ClaimOutcome, verifier: String, detail: String,
                certificate: [String: String] = [:]) {
        self.outcome = outcome
        self.verifier = verifier
        self.detail = detail
        self.certificate = certificate
    }
}

// MARK: - 数值表达式解析（无变量，安全子集）

public struct NumericExpressionParser {
    private let chars: [Character]
    private var index = 0

    public init(_ text: String) {
        let normalized = text
            .replacingOccurrences(of: "−", with: "-")
            .replacingOccurrences(of: "–", with: "-")
            .replacingOccurrences(of: "×", with: "*")
            .replacingOccurrences(of: "·", with: "*")
            .replacingOccurrences(of: "÷", with: "/")
        self.chars = Array(normalized)
    }

    /// 只接受纯数值表达式；允许中文/单位尾巴（12.305 厘米/秒），拒绝多值（4.5, 1.5）。
    public static func evaluate(_ text: String) -> Double? {
        var parser = NumericExpressionParser(text)
        guard let value = parser.parseExpression(), value.isFinite,
              parser.consumeTrailingUnit() else { return nil }
        return value
    }

    private mutating func skipSpaces() {
        while index < chars.count, chars[index] == " " || chars[index] == "\t" {
            index += 1
        }
    }

    private mutating func peek() -> Character? {
        skipSpaces()
        return index < chars.count ? chars[index] : nil
    }

    private mutating func parseExpression() -> Double? {
        guard var value = parseTerm() else { return nil }
        while let op = peek(), op == "+" || op == "-" {
            index += 1
            guard let rhs = parseTerm() else { return nil }
            value = op == "+" ? value + rhs : value - rhs
        }
        return value
    }

    private mutating func parseTerm() -> Double? {
        guard var value = parsePower() else { return nil }
        while let op = peek(), op == "*" || op == "/" {
            index += 1
            guard let rhs = parsePower() else { return nil }
            if op == "/" {
                guard rhs != 0 else { return nil }
                value /= rhs
            } else {
                value *= rhs
            }
        }
        return value
    }

    private mutating func parsePower() -> Double? {
        guard let base = parseUnary() else { return nil }
        if peek() == "^" {
            index += 1
            guard let exponent = parsePower() else { return nil }
            return pow(base, exponent)
        }
        return base
    }

    private mutating func parseUnary() -> Double? {
        guard let op = peek() else { return nil }
        if op == "+" {
            index += 1
            return parseUnary()
        }
        if op == "-" {
            index += 1
            return parseUnary().map { -$0 }
        }
        return parsePrimary()
    }

    private mutating func parsePrimary() -> Double? {
        skipSpaces()
        guard index < chars.count else { return nil }
        if chars[index] == "(" {
            index += 1
            guard let value = parseExpression(), peek() == ")" else { return nil }
            index += 1
            return value
        }
        var token = ""
        while index < chars.count, chars[index].isNumber || chars[index] == "." {
            token.append(chars[index])
            index += 1
        }
        guard !token.isEmpty, let value = Double(token) else { return nil }
        return value
    }

    private mutating func consumeTrailingUnit() -> Bool {
        skipSpaces()
        guard index < chars.count else { return true }
        guard let scalar = chars[index].unicodeScalars.first else { return false }
        let isCJK = (0x4E00...0x9FFF).contains(scalar.value) || (0x3000...0x303F).contains(scalar.value)
        return isCJK || scalar == "°" || scalar == "%"
    }
}

// MARK: - claim 验证器

public enum ClaimVerifier {
    public static func verify(unit: RubricV2Unit, student: String) -> ClaimVerdict {
        if unit.kind == .manual || unit.requiresManualReview == true {
            return ClaimVerdict(outcome: .unknown, verifier: "manual",
                                detail: "人工项，需老师复核")
        }
        switch unit.kind {
        case .numeric:
            return verifyNumeric(unit: unit, student: student)
        case .equationValue:
            return verifyEquationValue(unit: unit, student: student)
        case .valueSet:
            return verifyValueSet(unit: unit, student: student)
        case .interval:
            return verifyInterval(unit: unit, student: student)
        case .symbolic, .shape, .justification:
            return ClaimVerdict(outcome: .unknown, verifier: unit.kind.rawValue,
                                detail: "端侧暂未移植 \(unit.kind.rawValue) 验证器，需参考实现/人工复核")
        case .manual:
            return ClaimVerdict(outcome: .unknown, verifier: "manual", detail: "人工项，需老师复核")
        }
    }

    private static func verifyNumeric(unit: RubricV2Unit, student: String) -> ClaimVerdict {
        guard let expectedText = unit.expected?.value,
              let expected = NumericExpressionParser.evaluate(expectedText) else {
            return ClaimVerdict(outcome: .unknown, verifier: "numeric",
                                detail: "标准值不可解析")
        }
        guard let value = NumericExpressionParser.evaluate(student) else {
            return ClaimVerdict(outcome: .unknown, verifier: "numeric",
                                detail: "学生表达式解析失败",
                                certificate: ["raw": String(student.prefix(60))])
        }
        let absTolerance = unit.tolerance?.abs ?? 5e-4
        let relTolerance = unit.tolerance?.rel ?? 0
        let limit = max(absTolerance, relTolerance * abs(expected))
        let diff = abs(value - expected)
        let certificate = ["student": format(value), "expected": format(expected),
                           "abs_diff": format(diff), "limit": format(limit)]
        if diff < limit {
            return ClaimVerdict(outcome: .verified, verifier: "numeric",
                                detail: "数值一致（差 \(format(diff)) < \(format(limit))）",
                                certificate: certificate)
        }
        return ClaimVerdict(outcome: .refuted, verifier: "numeric",
                            detail: "数值不一致（差 \(format(diff)) ≥ \(format(limit))）",
                            certificate: certificate)
    }

    private static func verifyEquationValue(unit: RubricV2Unit, student: String) -> ClaimVerdict {
        if (unit.compare ?? "numeric") == "symbolic" {
            return ClaimVerdict(outcome: .unknown, verifier: "equation_value",
                                detail: "端侧暂未移植 symbolic 方程比较，需参考实现/人工复核")
        }
        guard let expectedText = unit.expected?.value,
              let expected = NumericExpressionParser.evaluate(expectedText) else {
            return ClaimVerdict(outcome: .unknown, verifier: "equation_value",
                                detail: "标准值不可解析")
        }
        let raw = student.trimmingCharacters(in: .whitespacesAndNewlines)
        let parts = raw.components(separatedBy: "=")
        var valueText = raw
        var certificate: [String: String] = ["expected": expectedText]
        if parts.count == 2 {
            let studentLhs = parts[0].trimmingCharacters(in: .whitespacesAndNewlines)
            certificate["student_lhs"] = studentLhs
            if let lhs = unit.lhs, normalizeLHS(studentLhs) != normalizeLHS(lhs) {
                return ClaimVerdict(outcome: .unknown, verifier: "equation_value",
                                    detail: "左侧写法不一致（学生 \(studentLhs)，标准 \(lhs)）",
                                    certificate: certificate)
            }
            valueText = parts[1]
        } else if parts.count > 2 {
            return ClaimVerdict(outcome: .unknown, verifier: "equation_value",
                                detail: "含多个等号", certificate: certificate)
        } else {
            let lhs = unit.lhs ?? ""
            guard (unit.allowBareValue ?? true), lhs.isEmpty || isSimpleSymbol(normalizeLHS(lhs)) else {
                return ClaimVerdict(outcome: .unknown, verifier: "equation_value",
                                    detail: "未找到单个等式的作答", certificate: certificate)
            }
        }
        guard let value = NumericExpressionParser.evaluate(valueText) else {
            if valueText.range(of: #",\s*[-−]?\d"#, options: .regularExpression) != nil {
                return ClaimVerdict(outcome: .unknown, verifier: "equation_value",
                                    detail: "右侧为多值作答，需人工确认", certificate: certificate)
            }
            return ClaimVerdict(outcome: .unknown, verifier: "equation_value",
                                detail: "右侧表达式解析失败", certificate: certificate)
        }
        let absTolerance = unit.tolerance?.abs ?? 5e-4
        let relTolerance = unit.tolerance?.rel ?? 0
        let limit = max(absTolerance, relTolerance * abs(expected))
        let diff = abs(value - expected)
        certificate["student_value"] = format(value)
        certificate["abs_diff"] = format(diff)
        certificate["limit"] = format(limit)
        if diff < limit {
            return ClaimVerdict(outcome: .verified, verifier: "equation_value",
                                detail: "方程右侧数值一致", certificate: certificate)
        }
        return ClaimVerdict(outcome: .refuted, verifier: "equation_value",
                            detail: "方程右侧数值不一致", certificate: certificate)
    }

    private static func verifyValueSet(unit: RubricV2Unit, student: String) -> ClaimVerdict {
        let valueTexts = unit.values ?? []
        let required = valueTexts.compactMap { NumericExpressionParser.evaluate($0) }
        guard !required.isEmpty, required.count == valueTexts.count else {
            return ClaimVerdict(outcome: .unknown, verifier: "value_set", detail: "标准值不可解析")
        }
        let allowed = (unit.allowed ?? []).compactMap { NumericExpressionParser.evaluate($0) }
        let mode = unit.mode ?? "exact"
        let studentValues = extractStudentValues(student, variable: unit.variable,
                                                 includeBare: mode == "anyOf")
        let tolerance = unit.tolerance?.abs ?? 5e-4
        var certificate = ["mode": mode,
                           "required": required.map(format).joined(separator: ","),
                           "student": studentValues.map(format).joined(separator: ",")]
        if !allowed.isEmpty {
            certificate["allowed"] = allowed.map(format).joined(separator: ",")
        }
        guard !studentValues.isEmpty else {
            return ClaimVerdict(outcome: .unknown, verifier: "value_set",
                                detail: "未提取到学生答案值", certificate: certificate)
        }
        func present(_ value: Double) -> Bool {
            studentValues.contains { abs($0 - value) < tolerance }
        }
        let ok: Bool
        switch mode {
        case "exact":
            ok = studentValues.count == required.count && required.allSatisfy(present)
        case "contains":
            ok = required.allSatisfy(present)
        case "anyOf":
            ok = required.contains(where: present)
        case "allowedExtra":
            let pool = allowed.isEmpty ? required : allowed
            ok = required.allSatisfy(present)
                && studentValues.allSatisfy { value in pool.contains { abs(value - $0) < tolerance } }
        default:
            return ClaimVerdict(outcome: .unknown, verifier: "value_set",
                                detail: "未知集合模式：\(mode)", certificate: certificate)
        }
        if ok {
            return ClaimVerdict(outcome: .verified, verifier: "value_set",
                                detail: "答案集合符合要求", certificate: certificate)
        }
        return ClaimVerdict(outcome: .refuted, verifier: "value_set",
                            detail: "答案集合不符合要求", certificate: certificate)
    }

    private static func normalizeLHS(_ text: String) -> String {
        text.replacingOccurrences(of: "′", with: "'")
            .replacingOccurrences(of: "−", with: "-")
            .replacingOccurrences(of: "（", with: "(")
            .replacingOccurrences(of: "）", with: ")")
            .replacingOccurrences(of: " ", with: "")
    }

    private static func isSimpleSymbol(_ text: String) -> Bool {
        guard text.count == 1, let first = text.first else { return false }
        return first.isLetter || first == "θ"
    }

    private static func extractStudentValues(_ text: String, variable: String?,
                                             includeBare: Bool) -> [Double] {
        let normalized = text.replacingOccurrences(of: "−", with: "-")
        let number = "([-]?\\d+(?:\\.\\d+)?(?:/\\d+)?)"
        var patterns: [String] = []
        if let variable, !variable.isEmpty {
            patterns.append("\(NSRegularExpression.escapedPattern(for: variable))\\s*[′']?\\s*=\\s*\(number)")
        }
        patterns.append("[A-Za-zθ]\\s*[′']?\\s*=\\s*\(number)")
        var values: [Double] = []
        for pattern in patterns {
            values = captureEvaluated(pattern, in: normalized)
            if !values.isEmpty { break }
        }
        if includeBare || values.isEmpty {
            values = captureEvaluated("[-]?\\d+(?:\\.\\d+)?(?:/\\d+)?", in: normalized, group: 0)
        }
        var unique: [Double] = []
        for value in values where !unique.contains(where: { abs($0 - value) <= 1e-9 }) {
            unique.append(value)
        }
        return unique
    }

    private static func captureEvaluated(_ pattern: String, in text: String,
                                         group: Int = 1) -> [Double] {
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return [] }
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        return regex.matches(in: text, range: range).compactMap { match in
            guard match.numberOfRanges > group,
                  let range = Range(match.range(at: group), in: text) else { return nil }
            return NumericExpressionParser.evaluate(String(text[range]))
        }
    }

    private static func verifyInterval(unit: RubricV2Unit, student: String) -> ClaimVerdict {
        guard let spec = unit.interval,
              let expectedLo = parseBound(spec.lo), let expectedHi = parseBound(spec.hi) else {
            return ClaimVerdict(outcome: .unknown, verifier: "interval", detail: "标准区间非法")
        }
        guard let got = parseInterval(student) else {
            return ClaimVerdict(outcome: .unknown, verifier: "interval",
                                detail: "学生区间解析失败",
                                certificate: ["raw": String(student.prefix(60))])
        }
        let certificate = ["student_lo": format(got.lo), "student_hi": format(got.hi),
                           "student_lo_closed": got.loClosed ? "true" : "false",
                           "student_hi_closed": got.hiClosed ? "true" : "false",
                           "expected_lo": format(expectedLo), "expected_hi": format(expectedHi)]
        guard boundsClose(got.lo, expectedLo), boundsClose(got.hi, expectedHi) else {
            return ClaimVerdict(outcome: .refuted, verifier: "interval",
                                detail: "端点数值不一致", certificate: certificate)
        }
        if spec.closedOptional != true {
            guard got.loClosed == spec.loClosed else {
                return ClaimVerdict(outcome: .refuted, verifier: "interval",
                                    detail: "左端点开闭不一致", certificate: certificate)
            }
            guard got.hiClosed == spec.hiClosed else {
                return ClaimVerdict(outcome: .refuted, verifier: "interval",
                                    detail: "右端点开闭不一致", certificate: certificate)
            }
        }
        return ClaimVerdict(outcome: .verified, verifier: "interval",
                            detail: "端点与开闭一致", certificate: certificate)
    }

    // MARK: interval 解析

    private static let bracketRegex = try! NSRegularExpression(
        pattern: #"^\s*([\[(])\s*(.+?)\s*,\s*(.+?)\s*([\])])\s*$"#)
    private static let chainRegex = try! NSRegularExpression(
        pattern: #"^\s*(.+?)\s*(<=|<)\s*[A-Za-z]\s*(<=|<)\s*(.+?)\s*$"#)

    private static func captures(_ regex: NSRegularExpression, _ text: String) -> [String]? {
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        guard let match = regex.firstMatch(in: text, range: range) else { return nil }
        return (0..<match.numberOfRanges).map { index in
            guard let range = Range(match.range(at: index), in: text) else { return "" }
            return String(text[range])
        }
    }

    private static func normalizeIntervalText(_ text: String) -> String {
        text.replacingOccurrences(of: "≤", with: "<=")
            .replacingOccurrences(of: "≥", with: ">=")
            .replacingOccurrences(of: "＜", with: "<")
            .replacingOccurrences(of: "＞", with: ">")
            .replacingOccurrences(of: "∞", with: "oo")
            .replacingOccurrences(of: "−", with: "-")
    }

    private static func parseBound(_ text: String) -> Double? {
        let value = normalizeIntervalText(text).trimmingCharacters(in: .whitespacesAndNewlines)
        if ["oo", "+oo", "inf", "+inf"].contains(value) { return .infinity }
        if ["-oo", "-inf"].contains(value) { return -.infinity }
        return NumericExpressionParser.evaluate(value)
    }

    private static func parseInterval(_ text: String) -> (lo: Double, hi: Double,
                                                         loClosed: Bool, hiClosed: Bool)? {
        let normalized = normalizeIntervalText(text)
        if let groups = captures(bracketRegex, normalized), groups.count == 5,
           let lo = parseBound(groups[2]), let hi = parseBound(groups[3]) {
            return (lo, hi, groups[1] == "[", groups[4] == "]")
        }
        if let groups = captures(chainRegex, normalized), groups.count == 5,
           let lo = parseBound(groups[1]), let hi = parseBound(groups[4]) {
            return (lo, hi, groups[2] == "<=", groups[3] == "<=")
        }
        return nil
    }

    private static func boundsClose(_ lhs: Double, _ rhs: Double) -> Bool {
        if lhs.isInfinite || rhs.isInfinite { return lhs == rhs }
        return abs(lhs - rhs) <= 1e-6
    }

    private static func format(_ value: Double) -> String {
        if value.isInfinite { return value > 0 ? "oo" : "-oo" }
        return String(format: "%.6g", value)
    }
}
