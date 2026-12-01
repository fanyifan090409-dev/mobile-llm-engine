import SwiftUI

// FRQ 抽取展示层：
// 模型只负责给出步骤和最终答案；展示时优先使用学生原文，避免量化后丢 ∫/√/上标。
// expressions 也从对齐后的学生原文提取，展示层不直接信任模型生成的 expressions。

struct FRQAlignedStep: Identifiable {
    let id: String
    let modelText: String
    let displayText: String
    let expressions: [String]
    let alignedToInput: Bool
}

struct FRQAlignedExtraction {
    let studentText: String
    let steps: [FRQAlignedStep]
    let finalAnswer: String?
}

private struct FRQRawStep: Decodable {
    let id: String?
    let text: String?
    let expressions: [String]?
}

private struct FRQRawOutput: Decodable {
    let steps: [FRQRawStep]?
    let finalAnswer: String?

    enum CodingKeys: String, CodingKey {
        case steps
        case finalAnswer = "final_answer"
    }
}

enum FRQTextAligner {
    static func align(studentSolution: String, modelOutput: String) -> FRQAlignedExtraction? {
        guard let raw = decode(modelOutput) else { return nil }
        let lines = studentLines(studentSolution)
        let final = raw.finalAnswer ?? studentFinal(studentSolution)
        let rawSteps = raw.steps ?? []

        if lines.isEmpty {
            return FRQAlignedExtraction(studentText: studentSolution, steps: [], finalAnswer: final)
        }

        let chosen = chooseLines(rawSteps, lines: lines)
        let steps = rawSteps.enumerated().compactMap { index, step -> FRQAlignedStep? in
            let modelText = normalize(step.text ?? "")
            guard !modelText.isEmpty else { return nil }
            let source = chosen[index]
            let display = source ?? modelText
            return FRQAlignedStep(
                id: step.id ?? "s\(index + 1)",
                modelText: modelText,
                displayText: display,
                expressions: source.map(MathExpressionExtractor.extract(from:)) ?? [],
                alignedToInput: source != nil
            )
        }
        return FRQAlignedExtraction(studentText: studentSolution, steps: steps, finalAnswer: final)
    }

    private static func decode(_ output: String) -> FRQRawOutput? {
        var text = output.trimmingCharacters(in: .whitespacesAndNewlines)
        if let start = text.firstIndex(of: "{"), let end = text.lastIndex(of: "}") {
            text = String(text[start...end])
        }
        return try? JSONDecoder().decode(FRQRawOutput.self, from: Data(text.utf8))
    }

    private static func studentLines(_ text: String) -> [String] {
        text.components(separatedBy: .newlines)
            .map(normalize)
            .filter { !$0.isEmpty && !isFinalLine($0) }
    }

    private static func isFinalLine(_ line: String) -> Bool {
        line.range(of: #"^(最终答案|答案)\s*[：:]"#, options: .regularExpression) != nil
    }

    private static func studentFinal(_ text: String) -> String? {
        for line in text.components(separatedBy: .newlines).reversed() {
            let value = normalize(line)
            guard let range = value.range(of: #"^(最终答案|答案)\s*[：:]\s*"#, options: .regularExpression) else { continue }
            let result = String(value[range.upperBound...]).trimmingCharacters(in: .whitespacesAndNewlines)
            if !result.isEmpty { return result }
        }
        return nil
    }

    private static func chooseLines(_ steps: [FRQRawStep], lines: [String]) -> [String?] {
        if lines.count == 1 { return Array(repeating: lines[0], count: steps.count) }
        if steps.count == lines.count { return lines }
        var used = Set<Int>()
        return steps.map { step in
            let text = normalize(step.text ?? "")
            var best: (Int, Double)?
            for (index, line) in lines.enumerated() where !used.contains(index) {
                let score = similarity(text, line)
                if best == nil || score > best!.1 { best = (index, score) }
            }
            guard let best, best.1 >= 0.35 else { return nil }
            used.insert(best.0)
            return lines[best.0]
        }
    }

    private static func similarity(_ lhs: String, _ rhs: String) -> Double {
        if lhs.isEmpty || rhs.isEmpty { return 0 }
        if lhs.contains(rhs) || rhs.contains(lhs) { return 1 }
        let a = Array(lhs.replacingOccurrences(of: " ", with: ""))
        let b = Array(rhs.replacingOccurrences(of: " ", with: ""))
        guard !a.isEmpty, !b.isEmpty else { return 0 }
        var previous = Array(repeating: 0, count: b.count + 1)
        var current = previous
        for i in 1...a.count {
            for j in 1...b.count {
                current[j] = a[i - 1] == b[j - 1]
                    ? previous[j - 1] + 1
                    : max(previous[j], current[j - 1])
            }
            previous = current
        }
        return Double(2 * previous[b.count]) / Double(a.count + b.count)
    }

    private static func normalize(_ value: String) -> String {
        value.replacingOccurrences(of: "\u{3000}", with: " ")
            .replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

enum MathExpressionExtractor {
    private static let block = try! NSRegularExpression(pattern: #"\$([^$]+)\$"#)
    private static let run = try! NSRegularExpression(pattern: #"[0-9A-Za-zπ∞∫√′²³⁴⁰¹⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉\s+\-*/^().,≈=<>|]+"#)

    static func extract(from text: String) -> [String] {
        let ns = text as NSString
        var values: [String] = []
        for match in block.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
            if match.numberOfRanges > 1 {
                values.append(ns.substring(with: match.range(at: 1)))
            }
        }
        if values.isEmpty {
            for match in run.matches(in: text, range: NSRange(location: 0, length: ns.length)) {
                let value = normalize(ns.substring(with: match.range))
                guard value.rangeOfCharacter(from: CharacterSet(charactersIn: "0123456789∫√=≈")) != nil else { continue }
                guard value.range(of: #"^\d+[.、)]?$"#, options: .regularExpression) == nil else { continue }
                values.append(value)
            }
        }
        var seen = Set<String>()
        return values.map(normalize).filter { !$0.isEmpty && seen.insert($0).inserted }
    }

    private static func normalize(_ value: String) -> String {
        value.replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }
}

struct FRQExtractionPreviewView: View {
    private struct Sample: Identifiable {
        let id: String
        let title: String
        let student: String
        let output: String
    }

    private let samples = [
        Sample(
            id: "integral",
            title: "积分 · 丢符号",
            student: "按标准步骤计算 ∫₁⁴ |x′(t)| dt\n最终答案：10.556",
            output: #"{"steps":[{"id":"s1","text":"按标准步骤计算₁ |x′(t)| dt","expressions":["₁ |x′(t)| dt"]}],"final_answer":"10.556"}"#
        ),
        Sample(
            id: "sqrt",
            title: "根式",
            student: "写出过程 √(x′(2)²+y′(2)²)\n最终答案：12.305",
            output: #"{"steps":[{"id":"s1","text":"写出过程(x′(2)²+y′(2)²)","expressions":["(x′(2)²+y′(2)²)"]}],"final_answer":"12.305"}"#
        ),
        Sample(
            id: "jump",
            title: "跳步",
            student: "最终答案：2.778",
            output: #"{"steps":[],"final_answer":"2.778"}"#
        ),
    ]

    @Environment(\.dismiss) private var dismiss
    @State private var student = ""
    @State private var output = ""
    @State private var selected = "integral"
    @State private var aligned: FRQAlignedExtraction?

    var body: some View {
        ZStack {
            AppCanvas()
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    header
                    samplePicker
                    editorPanel("学生原文", text: $student, height: 120)
                    editorPanel("模型 JSON", text: $output, height: 150)
                    resultPanel
                }
                .padding(.horizontal, 18)
                .padding(.vertical, 14)
                .frame(maxWidth: 700)
                .frame(maxWidth: .infinity)
            }
            .scrollIndicators(.hidden)
        }
        .navigationTitle("FRQ 抽取展示")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .confirmationAction) {
                Button("完成") { dismiss() }
            }
        }
        .onAppear {
            if student.isEmpty, output.isEmpty { apply(samples[0]) }
            align()
        }
        .onChange(of: student) { _, _ in align() }
        .onChange(of: output) { _, _ in align() }
    }

    private var header: some View {
        HStack(alignment: .center, spacing: 12) {
            ZStack {
                RoundedRectangle(cornerRadius: 14, style: .continuous)
                    .fill(LinearGradient(colors: [AppTheme.accent, AppTheme.violet],
                                         startPoint: .topLeading, endPoint: .bottomTrailing))
                Image(systemName: "doc.text.magnifyingglass")
                    .font(.system(size: 22, weight: .semibold))
                    .foregroundStyle(.white)
            }
            .frame(width: 48, height: 48)
            VStack(alignment: .leading, spacing: 3) {
                Text("原文优先")
                    .font(.title3.bold())
                Text("模型给步骤，展示与表达式回到学生原文")
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }
            Spacer()
        }
    }

    private var samplePicker: some View {
        HStack(spacing: 8) {
            Text("示例")
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
            ForEach(samples) { sample in
                Button(sample.title) {
                    selected = sample.id
                    apply(sample)
                }
                .font(.caption.weight(.medium))
                .buttonStyle(.plain)
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
                .background(
                    selected == sample.id ? AppTheme.accent.opacity(0.14) : Color.primary.opacity(0.05),
                    in: Capsule())
                .overlay(Capsule().strokeBorder(
                    selected == sample.id ? AppTheme.accent.opacity(0.35) : Color.clear,
                    lineWidth: 1))
            }
            Spacer()
        }
    }

    private func editorPanel(_ title: String, text: Binding<String>, height: CGFloat) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(title)
                .font(.caption.weight(.semibold))
                .foregroundStyle(.secondary)
            TextEditor(text: text)
                .font(.system(.footnote, design: .monospaced))
                .scrollContentBackground(.hidden)
                .frame(minHeight: height)
                .padding(8)
                .insetPanel(radius: 12)
        }
    }

    private var resultPanel: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack {
                Text("对齐结果")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(.secondary)
                Spacer()
                if let aligned {
                    Text("\(aligned.steps.count) 步")
                        .font(.caption.monospacedDigit())
                        .foregroundStyle(.tertiary)
                }
            }

            if let aligned {
                if aligned.steps.isEmpty {
                    Label("学生只给了最终答案，展示层保持 steps = []", systemImage: "arrow.turn.down.right")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                ForEach(Array(aligned.steps.enumerated()), id: \.element.id) { index, step in
                    stepCard(index: index + 1, step: step)
                }
                HStack(spacing: 8) {
                    Text("最终答案")
                        .font(.caption.weight(.semibold))
                        .foregroundStyle(.secondary)
                    Text(aligned.finalAnswer ?? "null")
                        .font(.system(.callout, design: .rounded).weight(.semibold))
                        .textSelection(.enabled)
                    Spacer()
                }
                .padding(12)
                .insetPanel(radius: 12)
            } else {
                Label("模型 JSON 无法解析", systemImage: "exclamationmark.triangle")
                    .font(.footnote)
                    .foregroundStyle(AppTheme.danger)
            }
        }
    }

    private func stepCard(index: Int, step: FRQAlignedStep) -> some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 8) {
                Text("\(index)")
                    .font(.caption2.weight(.bold).monospacedDigit())
                    .foregroundStyle(.white)
                    .frame(width: 20, height: 20)
                    .background(AppTheme.accent, in: Circle())
                Text(step.alignedToInput ? "原文对齐" : "模型原文")
                    .font(.caption.weight(.semibold))
                    .foregroundStyle(step.alignedToInput ? AppTheme.success : AppTheme.warning)
                Spacer()
            }
            Text(step.displayText)
                .font(.subheadline)
                .lineSpacing(2)
                .textSelection(.enabled)
            if step.alignedToInput, step.displayText != step.modelText {
                Text("模型原文：\(step.modelText)")
                    .font(.caption2)
                    .foregroundStyle(.tertiary)
                    .textSelection(.enabled)
            }
            if !step.expressions.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) {
                        ForEach(step.expressions, id: \.self) { expression in
                            Text(expression)
                                .font(.caption.monospaced())
                                .padding(.horizontal, 8)
                                .padding(.vertical, 4)
                                .background(AppTheme.violet.opacity(0.10), in: Capsule())
                        }
                    }
                }
            }
        }
        .padding(12)
        .insetPanel(radius: 12)
    }

    private func apply(_ sample: Sample) {
        student = sample.student
        output = sample.output
        align()
    }

    private func align() {
        aligned = FRQTextAligner.align(studentSolution: student, modelOutput: output)
    }
}