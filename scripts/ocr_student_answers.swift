import Foundation
import PDFKit
import Vision
import AppKit

// 批量 OCR：AP Calculus BC Sample Student Responses PDF
// - 跳过有文本层的评分标准/commentary 页
// - 只渲染无文本层的“学生作答”页
// - Vision 离线 OCR（不联网）；输出 ocr_pages.jsonl 与页面 PNG

guard CommandLine.arguments.count >= 3 else {
    print("usage: ocr_student_answers <pdf-dir> <out-dir>")
    exit(2)
}
let pdfDir = CommandLine.arguments[1]
let outDir = CommandLine.arguments[2]
let fm = FileManager.default
let pageDir = URL(fileURLWithPath: outDir).appendingPathComponent("pages")
try? fm.createDirectory(at: pageDir, withIntermediateDirectories: true)
let jsonlURL = URL(fileURLWithPath: outDir).appendingPathComponent("ocr_pages.jsonl")
try? fm.removeItem(at: jsonlURL)

let files = try fm.contentsOfDirectory(atPath: pdfDir)
    .filter { $0.lowercased().hasSuffix(".pdf") }
    .sorted()
var handle: FileHandle?
fm.createFile(atPath: jsonlURL.path, contents: nil)
handle = try? FileHandle(forWritingTo: jsonlURL)

for file in files {
    let pdfURL = URL(fileURLWithPath: pdfDir).appendingPathComponent(file)
    guard let doc = PDFDocument(url: pdfURL) else { continue }
    print("PDF \(file) pages=\(doc.pageCount)")
    for i in 0..<doc.pageCount {
        guard let page = doc.page(at: i) else { continue }
        let existing = (page.string ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        // 评分标准/commentary 有文本层；学生页也可能带 OCR 文本层（如 2024 Q3）
        if existing.contains("Scoring Guidelines") || existing.contains("Scoring Commentary") { continue }
        if existing.contains("Inside:") { continue }
        // 学生页可能带扫描文本层（如 2024 Q3），不能因为已有文本就跳过渲染
        let box = page.bounds(for: .mediaBox)
        let size = NSSize(width: box.width * 2, height: box.height * 2)
        let image = page.thumbnail(of: size, for: .mediaBox)
        guard let tiff = image.tiffRepresentation,
              let rep = NSBitmapImageRep(data: tiff),
              let cg = rep.cgImage,
              let png = rep.representation(using: .png, properties: [:]) else { continue }
        let pageName = String(format: "%@-p%02d.png", (file as NSString).deletingPathExtension, i + 1)
        let pageURL = pageDir.appendingPathComponent(pageName)
        try? png.write(to: pageURL)

        let request = VNRecognizeTextRequest()
        request.recognitionLevel = .accurate
        request.usesLanguageCorrection = false
        request.recognitionLanguages = ["en-US"]
        let handler = VNImageRequestHandler(cgImage: cg, orientation: .up, options: [:])
        var text = ""
        var confidence = 0.0
        var count = 0
        var lines: [[String: Any]] = []
        do {
            try handler.perform([request])
            for obs in request.results ?? [] {
                guard let candidate = obs.topCandidates(1).first else { continue }
                text += candidate.string + "\n"
                confidence += Double(candidate.confidence)
                count += 1
                // Vision 的 boundingBox 原点在左下、已归一化；转成左上原点的像素框，
                // 供公式层按 y 坐标归属到 PART。
                let b = obs.boundingBox
                lines.append([
                    "text": candidate.string,
                    "confidence": Double(candidate.confidence),
                    "x": b.minX * Double(cg.width),
                    "y": (1 - b.maxY) * Double(cg.height),
                    "w": b.width * Double(cg.width),
                    "h": b.height * Double(cg.height),
                ])
            }
        } catch {
            text = "OCR_ERROR: \(error)"
        }
        let record: [String: Any] = [
            "pdf": file,
            "page": i + 1,
            "image": pageName,
            "text": text,
            "avg_confidence": count > 0 ? confidence / Double(count) : 0,
            "fragments": count,
            "width": cg.width,
            "height": cg.height,
            "lines": lines,
        ]
        if let data = try? JSONSerialization.data(withJSONObject: record, options: [.withoutEscapingSlashes]),
           let line = String(data: data, encoding: .utf8) {
            handle?.write((line + "\n").data(using: .utf8)!)
        }
        print("  page \(i + 1): \(count) fragments, conf \(String(format: "%.2f", count > 0 ? confidence / Double(count) : 0))")
    }
}
try? handle?.close()