// Web MIDI: find the keyboard and report its keys. Chrome only; Safari has no Web MIDI.
// Events: "status" {state, name, inputs}, "note" {type: on|off, note, vel, ch, t}, "pedal" {down, value, ch, t}.
// t is event.timeStamp, the same clock as performance.now().

/**
 * The input and output to use: the ports whose name contains preferredName; else the first input, and the
 * output with that input's name (a USB keyboard has both). No output is better than notes sent to another device.
 */
export function pickPorts(inputs, outputs, preferredName) {
  const preferred = (port) => (port.name ?? "").toLowerCase().includes(preferredName.toLowerCase());
  const input = inputs.find(preferred) ?? inputs[0] ?? null;
  const output = outputs.find(preferred) ?? outputs.find((port) => input !== null && port.name === input.name) ?? null;
  return { input, output };
}

export class Midi extends EventTarget {
  constructor(preferredName = "Digital Keyboard") {
    super();
    this.preferredName = preferredName.toLowerCase();
    this.access = null;
    this.input = null;
    this.output = null;
    this.down = new Map();      // note -> channel of the key that is down now
    this.lastOn = new Map();    // note -> {t, ch} of its last note-on (to drop Dual-voice copies)
  }

  async connect() {
    if (!navigator.requestMIDIAccess) return this.setStatus("unsupported");
    this.setStatus("starting");
    try {
      this.access = await navigator.requestMIDIAccess({ sysex: false });
    } catch {
      return this.setStatus("denied");
    }
    this.access.onstatechange = () => this.choosePorts();   // the keyboard was plugged in or out
    this.choosePorts();
  }

  choosePorts() {
    const connected = (ports) => [...ports.values()].filter((port) => port.state === "connected");
    const inputs = connected(this.access.inputs);
    const { input, output } = pickPorts(inputs, connected(this.access.outputs), this.preferredName);
    if (input !== this.input) {
      if (this.input) this.input.onmidimessage = null;
      this.releaseAll();
      this.input = input;
      if (input) input.onmidimessage = (event) => this.onMessage(event);
    }
    this.output = output;
    this.setStatus(input ? "ok" : "none", input?.name ?? "", inputs.map((port) => port.name));
  }

  setStatus(state, name = "", inputs = []) {
    this.dispatchEvent(new CustomEvent("status", { detail: { state, name, inputs } }));
  }

  onMessage(event) {
    const [status, data1 = 0, data2 = 0] = event.data;
    const type = status & 0xf0;
    const ch = (status & 0x0f) + 1;
    const t = event.timeStamp;
    if (type === 0x90 && data2 > 0) {
      const last = this.lastOn.get(data1);
      if (last && last.ch !== ch && t - last.t < 5) return;   // Dual voice sends the same key on a 2nd channel
      this.lastOn.set(data1, { t, ch });
      this.down.set(data1, ch);
      this.emit("note", { type: "on", note: data1, vel: data2, ch, t });
    } else if (type === 0x80 || type === 0x90) {               // note-on with velocity 0 = note-off
      if (this.down.get(data1) !== ch) return;                 // the copy's note-off, or a key we did not see
      this.down.delete(data1);
      this.emit("note", { type: "off", note: data1, ch, t });
    } else if (type === 0xb0 && data1 === 64) {
      this.emit("pedal", { down: data2 >= 64, value: data2, ch, t });
    }
  }

  emit(name, detail) {
    this.dispatchEvent(new CustomEvent(name, { detail }));
  }

  /** Report every key as released (window lost focus, or the keyboard changed). */
  releaseAll() {
    const t = performance.now();
    for (const [note, ch] of this.down) this.emit("note", { type: "off", note, ch, t });
    this.down.clear();
  }

  /** Send MIDI bytes to the keyboard, optionally at a performance.now() time. */
  send(bytes, at) {
    this.output?.send(bytes, at);
  }
}
