import AVFoundation
import Foundation
let path = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : ""
let asset = AVURLAsset(url: URL(fileURLWithPath: path))
Task {
    do {
        let dur = try await asset.load(.duration)
        let vt = try await asset.loadTracks(withMediaType: .video).first
        let at = try await asset.loadTracks(withMediaType: .audio).first
        var size = CGSize.zero, fps: Float = 0, rate: Float = 0
        if let vt {
            size = try await vt.load(.naturalSize)
            fps = try await vt.load(.nominalFrameRate)
            rate = try await vt.load(.estimatedDataRate)
        }
        print("duration=\(String(format: "%.3f", CMTimeGetSeconds(dur)))s size=\(Int(size.width))x\(Int(size.height)) fps=\(String(format: "%.1f", fps)) audio=\(at != nil) bitrate=\(Int(rate/1000))kbps")
    } catch { print("ERR \(error)") }
    exit(0)
}
RunLoop.main.run()
