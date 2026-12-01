// rec: record what you play on the MIDI keyboard into a take file (JSON).
//
// Build:  swiftc -O -swift-version 5 tools/rec.swift -o tools/rec
// Use:    tools/rec --label c-five-finger-rh
//
// The Mac plays "Tink" when it is ready and "Glass" when the take is saved.
// Recording stops when no key is down for --silence seconds, or --seconds after
// the first note. Ctrl-C stops early and keeps the take.
// Exit codes: 0 saved, 1 CoreMIDI or file error, 2 no matching MIDI source,
// 3 no notes played, 64 bad arguments.

import CoreMIDI
import Foundation

let usageText = """
usage: rec [--label NAME] [--source TEXT] [--wait S] [--seconds S] [--silence S] [--out DIR] [--quiet]
  --label NAME    name of the take; a pattern name (e.g. c-five-finger-rh) lets analyze.py check the notes
  --source TEXT   use the first MIDI source whose name contains TEXT (default "Digital Keyboard")
  --wait S        give up when no note comes within S seconds (default 90)
  --seconds S     stop S seconds after the first note (default 120)
  --silence S     stop when no key is down for S seconds (default 4)
  --out DIR       folder for the take (default: sessions/ next to tools/)
  --quiet         no start and stop sounds
"""

struct Options {
    var label = "take"
    var source = "Digital Keyboard"
    var wait = 90.0
    var seconds = 120.0
    var silence = 4.0
    var quiet = false
    var outDir: URL
}

func fail(_ message: String, code: Int32) -> Never {
    FileHandle.standardError.write(Data((message + "\n").utf8))
    exit(code)
}

func parseOptions() -> Options {
    let executable = URL(fileURLWithPath: CommandLine.arguments[0]).absoluteURL.resolvingSymlinksInPath()
    let projectDir = executable.deletingLastPathComponent().deletingLastPathComponent()
    var options = Options(outDir: projectDir.appendingPathComponent("sessions"))
    var args = Array(CommandLine.arguments.dropFirst())
    while !args.isEmpty {
        let flag = args.removeFirst()
        func value() -> String {
            if args.isEmpty { fail("rec: \(flag) needs a value\n\(usageText)", code: 64) }
            return args.removeFirst()
        }
        func positive() -> Double {
            let text = value()
            guard let number = Double(text), number > 0 else {
                fail("rec: \(flag) needs a positive number, got \"\(text)\"", code: 64)
            }
            return number
        }
        switch flag {
        case "--label": options.label = value()
        case "--source": options.source = value()
        case "--wait": options.wait = positive()
        case "--seconds": options.seconds = positive()
        case "--silence": options.silence = positive()
        case "--out": options.outDir = URL(fileURLWithPath: value()).absoluteURL
        case "--quiet": options.quiet = true
        case "-h", "--help": print(usageText); exit(0)
        default: fail("rec: unknown option \(flag)\n\(usageText)", code: 64)
        }
    }
    return options
}

func displayName(_ object: MIDIObjectRef) -> String {
    var name: Unmanaged<CFString>?
    if MIDIObjectGetStringProperty(object, kMIDIPropertyDisplayName, &name) == 0, let name {
        return name.takeRetainedValue() as String
    }
    return "(no name)"
}

func fileSafe(_ label: String) -> String {
    let allowed = Set("abcdefghijklmnopqrstuvwxyz0123456789-_")
    let cleaned = String(label.lowercased().map { allowed.contains($0) ? $0 : "-" }.prefix(40))
    return cleaned.isEmpty ? "take" : cleaned
}

func playSound(_ name: String, waitForEnd: Bool) {
    let path = "/System/Library/Sounds/\(name).aiff"
    guard FileManager.default.fileExists(atPath: path) else { return }
    let player = Process()
    player.executableURL = URL(fileURLWithPath: "/usr/bin/afplay")
    player.arguments = [path]
    guard (try? player.run()) != nil else { return }
    if waitForEnd { player.waitUntilExit() }
}

func secondsText(_ value: Double) -> String { String(format: "%g", value) }

/// Number of 32-bit words in a Universal MIDI Packet of this message type.
func umpWordCount(messageType: UInt32) -> Int {
    switch messageType {
    case 0x0, 0x1, 0x2, 0x6, 0x7: return 1
    case 0x3, 0x4, 0x8, 0x9, 0xA: return 2
    case 0xB, 0xC: return 3
    default: return 4
    }
}

/// Thread-safe store for the events of one take. CoreMIDI calls receive() on its own thread.
final class Recorder {
    private let lock = NSLock()
    private var events: [[String: Any]] = []
    private var firstHost: UInt64 = 0
    private var lastKeyHost: UInt64 = 0
    private var keysDown = Set<Int>()
    private var noteCount = 0
    private let msPerTick: Double

    init() {
        var timebase = mach_timebase_info_data_t()
        mach_timebase_info(&timebase)
        msPerTick = Double(timebase.numer) / Double(timebase.denom) / 1_000_000
    }

    func receive(host rawHost: MIDITimeStamp, status: Int, channel: Int, data1: Int, data2: Int) {
        // Use the packet's own timestamp; thread scheduling would add jitter.
        let host = rawHost == 0 ? mach_absolute_time() : rawHost
        let isNoteOn = status == 0x90 && data2 > 0
        lock.lock(); defer { lock.unlock() }
        if noteCount == 0 && !isNoteOn { return }    // ignore everything before the first note
        if firstHost == 0 { firstHost = host }
        let ticks = host >= firstHost ? host - firstHost : 0
        let t = Int((Double(ticks) * msPerTick).rounded())   // whole ms: enough for human timing, clean JSON
        let key = channel * 128 + data1
        switch status {
        case 0x90 where data2 > 0:
            events.append(["t": t, "type": "on", "note": data1, "vel": data2, "ch": channel])
            keysDown.insert(key)
            noteCount += 1
            lastKeyHost = host
        case 0x80, 0x90:   // a note-on with velocity 0 is a note-off
            events.append(["t": t, "type": "off", "note": data1, "ch": channel])
            keysDown.remove(key)
            lastKeyHost = host
        case 0xB0 where data1 == 64:   // sustain pedal
            events.append(["t": t, "type": "cc", "cc": 64, "value": data2, "ch": channel])
        default:
            break
        }
    }

    func state() -> (notes: Int, keysDown: Int, quietSeconds: Double) {
        lock.lock(); defer { lock.unlock() }
        let now = mach_absolute_time()
        let quiet = (lastKeyHost == 0 || now < lastKeyHost) ? 0 : Double(now - lastKeyHost) * msPerTick / 1000
        return (noteCount, keysDown.count, quiet)
    }

    func allEvents() -> [[String: Any]] {
        lock.lock(); defer { lock.unlock() }
        return events
    }
}

final class StopFlag {
    private let lock = NSLock()
    private var stopped = false
    func set() { lock.lock(); stopped = true; lock.unlock() }
    var isSet: Bool { lock.lock(); defer { lock.unlock() }; return stopped }
}

// MARK: - main

let options = parseOptions()

var sources: [(endpoint: MIDIEndpointRef, name: String)] = []
for index in 0..<MIDIGetNumberOfSources() {
    let endpoint = MIDIGetSource(index)
    sources.append((endpoint, displayName(endpoint)))
}
guard let source = sources.first(where: { $0.name.localizedCaseInsensitiveContains(options.source) }) else {
    let list = sources.isEmpty ? "  (none)" : sources.map { "  " + $0.name }.joined(separator: "\n")
    fail("rec: no MIDI source matches \"\(options.source)\". Sources now:\n\(list)\nCheck the USB cable and that the keyboard is on.", code: 2)
}

let recorder = Recorder()
let wordsOffset = MemoryLayout<MIDIEventPacket>.offset(of: \MIDIEventPacket.words) ?? 12

var client = MIDIClientRef()
guard MIDIClientCreateWithBlock("piano-coach rec" as CFString, &client, nil) == 0 else {
    fail("rec: cannot create a CoreMIDI client", code: 1)
}
var port = MIDIPortRef()
let portStatus = MIDIInputPortCreateWithProtocol(client, "rec input" as CFString, ._1_0, &port) { list, _ in
    for packet in list.unsafeSequence() {
        let host = packet.pointee.timeStamp
        let wordCount = Int(packet.pointee.wordCount)
        let words = UnsafeRawPointer(packet).advanced(by: wordsOffset)
        var index = 0
        while index < wordCount {
            let word = words.load(fromByteOffset: index * 4, as: UInt32.self)
            let messageType = word >> 28
            if messageType == 0x2 {   // MIDI 1.0 channel voice message
                recorder.receive(host: host,
                                 status: Int((word >> 16) & 0xF0),
                                 channel: Int((word >> 16) & 0x0F) + 1,
                                 data1: Int((word >> 8) & 0x7F),
                                 data2: Int(word & 0x7F))
            }
            index += umpWordCount(messageType: messageType)
        }
    }
}
guard portStatus == 0 else { fail("rec: cannot create a MIDI input port (error \(portStatus))", code: 1) }
guard MIDIPortConnectSource(port, source.endpoint, nil) == 0 else {
    fail("rec: cannot connect to \(source.name)", code: 1)
}

let stopFlag = StopFlag()
signal(SIGINT, SIG_IGN)
let interrupt = DispatchSource.makeSignalSource(signal: SIGINT, queue: .global())
interrupt.setEventHandler { stopFlag.set() }
interrupt.resume()

print("Recording from \(source.name). Play after the sound.")
print("Stops \(secondsText(options.silence)) s after your last key, or \(secondsText(options.seconds)) s after your first note.")
if !options.quiet { playSound("Tink", waitForEnd: false) }

let waitStart = Date()
var firstNoteAt: Date?
var endReason = "silence"
while true {
    Thread.sleep(forTimeInterval: 0.05)
    if stopFlag.isSet { endReason = "Ctrl-C"; break }
    let now = recorder.state()
    if now.notes == 0 {
        if Date().timeIntervalSince(waitStart) > options.wait { endReason = "no notes"; break }
        continue
    }
    if firstNoteAt == nil { firstNoteAt = Date() }
    if let first = firstNoteAt, Date().timeIntervalSince(first) > options.seconds { endReason = "time limit"; break }
    if now.keysDown == 0 && now.quietSeconds >= options.silence { break }
}
MIDIPortDisconnectSource(port, source.endpoint)
if !options.quiet { playSound("Glass", waitForEnd: true) }

let events = recorder.allEvents()
let noteCount = events.filter { ($0["type"] as? String) == "on" }.count
guard noteCount > 0 else {
    fail("rec: no notes within \(secondsText(options.wait)) s. Nothing saved.", code: 3)
}

let startedAt = firstNoteAt ?? Date()
let isoFormatter = ISO8601DateFormatter()
isoFormatter.timeZone = .current
let stampFormatter = DateFormatter()
stampFormatter.locale = Locale(identifier: "en_US_POSIX")
stampFormatter.dateFormat = "yyyyMMdd-HHmmss"

let take: [String: Any] = [
    "version": 1,
    "source": "rec",
    "mode": "rec",
    "label": options.label,
    "started_at": isoFormatter.string(from: startedAt),
    "device": source.name,
    "events": events,
]
let file = options.outDir.appendingPathComponent("\(stampFormatter.string(from: startedAt))-rec-\(fileSafe(options.label)).json")
do {
    try FileManager.default.createDirectory(at: options.outDir, withIntermediateDirectories: true)
    let data = try JSONSerialization.data(withJSONObject: take, options: [.sortedKeys])
    try data.write(to: file, options: .atomic)
} catch {
    fail("rec: cannot save the take: \(error.localizedDescription)", code: 1)
}
let lengthSeconds = Double(events.last?["t"] as? Int ?? 0) / 1000
print("Saved \(noteCount) notes, \(String(format: "%.1f", lengthSeconds)) s (ended by \(endReason)): \(file.path)")
