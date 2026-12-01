// Plays timed notes on the keyboard through MIDI out.
// Each note goes out up to LOOK_AHEAD_MS early with its exact time stamp, so the timing stays exact
// when the page is busy (drawing the score). stop() ends every note that was sent.

const LOOK_AHEAD_MS = 120;
const TICK_MS = 25;
const START_DELAY_MS = 150;

export class Player {
  constructor(midi, { channel = 0, velocity = 72 } = {}) {
    this.midi = midi;
    this.channel = channel;
    this.velocity = velocity;
    this.timer = null;
    this.sounding = new Map();   // key -> note-ons sent without their note-off
  }

  get playing() {
    return this.timer !== null;
  }

  /**
   * events: [{ at, on, midi }] in time order, at = ms after the start.
   * cues:   [{ at, run }] in time order: screen changes, run when their time comes (not early).
   * onEnd:  called after the last event and cue (not after stop()).
   */
  play(events, cues, onEnd) {
    this.stop();
    const start = performance.now() + START_DELAY_MS;
    let e = 0;
    let c = 0;
    const tick = () => {
      const now = performance.now();
      for (; e < events.length && start + events[e].at <= now + LOOK_AHEAD_MS; e++) {
        const { at, on, midi } = events[e];
        if (on) {
          this.midi.send([0x90 | this.channel, midi, this.velocity], start + at);
          this.sounding.set(midi, (this.sounding.get(midi) ?? 0) + 1);
        } else {
          this.midi.send([0x80 | this.channel, midi, 0], start + at);
          const left = (this.sounding.get(midi) ?? 1) - 1;
          if (left > 0) this.sounding.set(midi, left);
          else this.sounding.delete(midi);
        }
      }
      for (; c < cues.length && start + cues[c].at <= now; c++) cues[c].run();
      if (e >= events.length && c >= cues.length) {
        clearInterval(this.timer);
        this.timer = null;
        onEnd?.();
      }
    };
    this.timer = setInterval(tick, TICK_MS);
    tick();
  }

  /** Stop now. The note-offs go out after the note-ons that were already sent ahead. */
  stop() {
    if (this.timer === null) return;
    clearInterval(this.timer);
    this.timer = null;
    const at = performance.now() + LOOK_AHEAD_MS + 30;
    for (const midi of this.sounding.keys()) this.midi.send([0x80 | this.channel, midi, 0], at);
    this.midi.send([0xb0 | this.channel, 123, 0], at);   // All Notes Off
    this.sounding.clear();
  }
}
