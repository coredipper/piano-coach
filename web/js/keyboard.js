// On-screen keyboard (SVG), in the same left-to-right order as the real keys.
import { isBlackKey, midiToName } from "./notes.js";

const NS = "http://www.w3.org/2000/svg";
const WHITE_W = 22;
const WHITE_H = 110;
const BLACK_W = 13;
const BLACK_H = 68;
const LABEL_H = 18;
const TONES = ["right", "wrong", "hint", "play"];

function add(parent, tag, attributes = {}, text) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  if (text !== undefined) node.textContent = text;
  parent.appendChild(node);
  return node;
}

export class Keyboard {
  /** low/high: MIDI range drawn; 36-96 = C2-C7, the 61 keys of most portable keyboards. */
  constructor(svg, { low = 36, high = 96 } = {}) {
    this.svg = svg;
    this.low = low;
    this.high = high;
    this.down = new Set();
    this.marks = new Map();
    this.keys = new Map();
    this.draw();
  }

  /** Grow the drawing by whole octaves when a key outside the range is played. */
  include(midi) {
    if (midi >= this.low && midi <= this.high) return;
    this.low = Math.min(this.low, midi - (midi % 12));
    this.high = Math.max(this.high, midi + ((12 - (midi % 12)) % 12));
    this.draw();
  }

  draw() {
    this.svg.replaceChildren();
    this.keys.clear();
    const whiteX = new Map();
    let whites = 0;
    for (let m = this.low; m <= this.high; m++) if (!isBlackKey(m)) whiteX.set(m, (whites++) * WHITE_W);
    this.svg.setAttribute("viewBox", `0 0 ${whites * WHITE_W} ${WHITE_H + LABEL_H}`);
    for (const [m, x] of whiteX) {
      this.keys.set(m, add(this.svg, "rect", { x, y: 0, width: WHITE_W, height: WHITE_H, rx: 2, class: "white-key" }));
      if (m % 12 === 0) {
        const label = add(this.svg, "text", { x: x + WHITE_W / 2, y: WHITE_H + 13, class: "key-label" }, midiToName(m));
        if (m === 60) {
          label.classList.add("middle-c");
          add(this.svg, "circle", { cx: x + WHITE_W / 2, cy: WHITE_H - 10, r: 3, class: "middle-c-dot" });
        }
      }
    }
    for (let m = this.low; m <= this.high; m++) {
      if (!isBlackKey(m)) continue;
      const x = whiteX.get(m - 1) + WHITE_W - BLACK_W / 2;
      this.keys.set(m, add(this.svg, "rect", { x, y: 0, width: BLACK_W, height: BLACK_H, rx: 1.5, class: "black-key" }));
    }
    for (const m of this.keys.keys()) this.paint(m);
  }

  paint(midi) {
    const key = this.keys.get(midi);
    if (!key) return;
    key.classList.toggle("is-down", this.down.has(midi));
    const tone = this.marks.get(midi);
    for (const t of TONES) key.classList.toggle(`is-${t}`, tone === t);
  }

  press(midi) { this.down.add(midi); this.include(midi); this.paint(midi); }

  release(midi) { this.down.delete(midi); this.paint(midi); }

  /** Color a key: "right", "wrong", "hint" or "play" (the computer plays it). */
  mark(midi, tone) { this.marks.set(midi, tone); this.include(midi); this.paint(midi); }

  unmark(midi) { this.marks.delete(midi); this.paint(midi); }

  tone(midi) { return this.marks.get(midi); }

  clearMarks() {
    const marked = [...this.marks.keys()];
    this.marks.clear();
    for (const m of marked) this.paint(m);
  }
}
