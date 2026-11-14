// macOS 视频合成器：读 manifest.json，把 PNG 帧序列 + AAC 音频合成 H.264 MP4。
// 用法：swift assemble_video.swift <manifest.json>
// 采用官方 requestMediaDataWhenReady 回调模式（自旋等待 isReadyForMoreMediaData 会永久假死）。
import AVFoundation
import CoreVideo
import Foundation
import ImageIO

func log(_ msg: String) {
    FileHandle.standardError.write((msg + "\n").data(using: .utf8)!)
}

func fail(_ msg: String) -> Never {
    FileHandle.standardError.write(("失败: " + msg + "\n").data(using: .utf8)!)
    exit(1)
}

guard CommandLine.arguments.count >= 2 else { fail("用法: swift assemble_video.swift <manifest.json>") }
let manifestPath = CommandLine.arguments[1]
let root = (manifestPath as NSString).deletingLastPathComponent

guard let data = FileManager.default.contents(atPath: manifestPath),
      let manifest = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
      let fps = manifest["fps"] as? Int,
      let nFrames = manifest["n_frames"] as? Int,
      let framesDir = manifest["frames_dir"] as? String,
      let audioRel = manifest["audio"] as? String,
      let outRel = manifest["output"] as? String else { fail("manifest 解析失败") }

let srcFps = manifest["src_fps"] as? Int ?? fps
let framesPath = root + "/" + framesDir
let audioPath = root + "/" + audioRel
let outPath = root + "/" + outRel
let W = 1920, H = 1080

try? FileManager.default.removeItem(atPath: outPath)

let writer = try! AVAssetWriter(outputURL: URL(fileURLWithPath: outPath), fileType: .mp4)
let vSettings: [String: Any] = [
    AVVideoCodecKey: AVVideoCodecType.h264,
    AVVideoWidthKey: W,
    AVVideoHeightKey: H,
    AVVideoCompressionPropertiesKey: [AVVideoAverageBitRateKey: 8_000_000],
]
let vInput = AVAssetWriterInput(mediaType: .video, outputSettings: vSettings)
vInput.expectsMediaDataInRealTime = false
let adaptor = AVAssetWriterInputPixelBufferAdaptor(
    assetWriterInput: vInput,
    sourcePixelBufferAttributes: [
        kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
        kCVPixelBufferWidthKey as String: W,
        kCVPixelBufferHeightKey as String: H,
    ])
writer.add(vInput)

// 音频透传：outputSettings 必须为 nil（reader 交付压缩 AAC，若给输入配 AAC 输出设置会
// 报「Input buffer must be in an uncompressed format」异常；nil = 原样透传不重编码），
// nil 透传还必须在初始化时传 sourceFormatHint（m4a 封装要求格式提示）
let audioAsset = AVURLAsset(url: URL(fileURLWithPath: audioPath))
// macOS 13+ 起 AVURLAsset 的 tracks/duration 改为异步加载，同步读会偶发拿到空轨
let loadSem = DispatchSemaphore(value: 0)
var loadedTracks: [AVAssetTrack] = []
var loadedDuration = CMTime.zero
var loadedFmts: [CMFormatDescription] = []
Task {
    do {
        loadedTracks = try await audioAsset.loadTracks(withMediaType: .audio)
        loadedDuration = try await audioAsset.load(.duration)
        if let t = loadedTracks.first {
            loadedFmts = try await t.load(.formatDescriptions)
        }
    } catch {
        log("音频加载异常: \(error.localizedDescription)")
    }
    loadSem.signal()
}
loadSem.wait()
log("音频加载: tracks=\(loadedTracks.count) fmts=\(loadedFmts.count) dur=\(CMTimeGetSeconds(loadedDuration))")
guard let aTrack = loadedTracks.first,
      let aFmt = loadedFmts.first else { fail("m4a 无音轨/格式描述") }
let aInput = AVAssetWriterInput(mediaType: .audio, outputSettings: nil, sourceFormatHint: aFmt)
aInput.expectsMediaDataInRealTime = false
writer.add(aInput)

guard writer.startWriting() else { fail("startWriting: \(writer.error?.localizedDescription ?? "?")") }
writer.startSession(atSourceTime: .zero)
log("会话已启动 · status=\(writer.status.rawValue)")

let audioDuration = CMTimeGetSeconds(loadedDuration)
let videoDuration = Double(nFrames) / Double(fps)
log(String(format: "音频 %.2fs · 视频 %.2fs", audioDuration, videoDuration))

func makePixelBuffer(_ img: CGImage) -> CVPixelBuffer {
    var pb: CVPixelBuffer?
    if let pool = adaptor.pixelBufferPool {
        CVPixelBufferPoolCreatePixelBuffer(nil, pool, &pb)
    }
    if pb == nil {
        CVPixelBufferCreate(nil, W, H, kCVPixelFormatType_32BGRA, nil, &pb)
    }
    guard let buf = pb else { fail("PixelBuffer 创建失败") }
    CVPixelBufferLockBaseAddress(buf, [])
    let ctx = CGContext(
        data: CVPixelBufferGetBaseAddress(buf), width: W, height: H,
        bitsPerComponent: 8, bytesPerRow: CVPixelBufferGetBytesPerRow(buf),
        space: CGColorSpaceCreateDeviceRGB(),
        bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
    )!
    ctx.draw(img, in: CGRect(x: 0, y: 0, width: W, height: H))
    CVPixelBufferUnlockBaseAddress(buf, [])
    return buf
}

let videoQueue = DispatchQueue(label: "video.writer")
let audioQueue = DispatchQueue(label: "audio.writer")
let doneGroup = DispatchGroup()

// 视频：回调驱动，逐帧读 PNG 灌入
doneGroup.enter()
var frameIdx = 0
vInput.requestMediaDataWhenReady(on: videoQueue) {
    while frameIdx < nFrames {
        guard vInput.isReadyForMoreMediaData else { return }
        if writer.status == .failed {
            doneGroup.leave()
            return
        }
        let srcIdx = frameIdx * srcFps / fps
        let path = String(format: "%@/帧_%06d.jpg", framesPath, srcIdx)
        guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
              let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { fail("读取帧失败: \(path)") }
        let buf = makePixelBuffer(img)
        let t = CMTime(value: Int64(frameIdx), timescale: Int32(fps))
        if !adaptor.append(buf, withPresentationTime: t) {
            log("视频帧写入失败: \(writer.error?.localizedDescription ?? "?")")
        }
        frameIdx += 1
        if frameIdx % 250 == 0 { log("视频帧 \(frameIdx)/\(nFrames)") }
    }
    if audioDuration > videoDuration {
        // 音长于画：最后一帧补到音频结束
        let path = String(format: "%@/帧_%06d.jpg", framesPath, (nFrames - 1) * srcFps / fps)
        if let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
           let img = CGImageSourceCreateImageAtIndex(src, 0, nil) {
            let buf = makePixelBuffer(img)
            let t = CMTime(seconds: audioDuration, preferredTimescale: Int32(fps))
            _ = adaptor.append(buf, withPresentationTime: t)
        }
    }
    vInput.markAsFinished()
    log("视频完成 \(frameIdx) 帧")
    doneGroup.leave()
}

// 音频：AVAssetReader 顺序灌入（passthrough AAC）。
// reader/output 必须声明在回调外：回调会多次触发，闭包内声明会导致每次重建 reader 从头读。
doneGroup.enter()
var aReader: AVAssetReader?
var aOutput: AVAssetReaderTrackOutput?
aInput.requestMediaDataWhenReady(on: audioQueue) {
    while true {
        guard aInput.isReadyForMoreMediaData else { return }
        if writer.status == .failed {
            doneGroup.leave()
            return
        }
        if aReader == nil {
            let r = try! AVAssetReader(asset: audioAsset)
            let o = AVAssetReaderTrackOutput(track: aTrack, outputSettings: nil)
            r.add(o)
            guard r.startReading() else { fail("音频读取失败: \(r.error?.localizedDescription ?? "?")") }
            aReader = r
            aOutput = o
        }
        if let sb = aOutput!.copyNextSampleBuffer() {
            if !aInput.append(sb) {
                log("音频写入失败: \(writer.error?.localizedDescription ?? "?")")
            }
        } else {
            aInput.markAsFinished()
            log("音频完成")
            doneGroup.leave()
            return
        }
    }
}

let waitResult = doneGroup.wait(timeout: .now() + 600)
if waitResult == .timedOut {
    fail("合成超时 · status=\(writer.status.rawValue) err=\(writer.error?.localizedDescription ?? "nil")")
}
log("两路输入完成 · writer status=\(writer.status.rawValue)")

let sem = DispatchSemaphore(value: 0)
writer.finishWriting { sem.signal() }
sem.wait()
if writer.status != .completed { fail("合成失败: \(writer.error?.localizedDescription ?? "?")") }
log("完成: \(outPath)")
