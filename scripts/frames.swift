import Foundation
import AVFoundation
import AppKit
let file = URL(fileURLWithPath: CommandLine.arguments[1])
let asset = AVURLAsset(url: file)
let duration = asset.duration.seconds
guard duration.isFinite, duration > 0, let track = asset.tracks(withMediaType: .video).first else { exit(1) }
let gen = AVAssetImageGenerator(asset: asset)
gen.appliesPreferredTrackTransform = true
gen.maximumSize = CGSize(width: 800, height: 800)
gen.requestedTimeToleranceBefore = .zero
gen.requestedTimeToleranceAfter = .zero
let custom = CommandLine.arguments.dropFirst(2).compactMap { Double($0) }
let times = custom.isEmpty ? (0..<10).map { (Double($0)+0.5)*duration/10 } : custom
var frames = [[String:Any]]()
for t in times where t >= 0 && t < duration {
    var actual = CMTime.zero
    guard let img = try? gen.copyCGImage(at: CMTime(seconds:t, preferredTimescale:60000), actualTime:&actual) else { continue }
    let path = file.deletingPathExtension().appendingPathExtension("\(Int(actual.seconds*1000)).jpg")
    let jpeg = NSBitmapImageRep(cgImage:img).representation(using:.jpeg,properties:[.compressionFactor:0.88])!
    try jpeg.write(to:path)
    frames.append(["time":actual.seconds,"path":path.path])
}
guard !frames.isEmpty else { exit(2) }
let info: [String:Any] = ["duration":duration, "fps":track.nominalFrameRate, "audio": !asset.tracks(withMediaType:.audio).isEmpty, "frames":frames]
print(String(data:try JSONSerialization.data(withJSONObject:info),encoding:.utf8)!)
