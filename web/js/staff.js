// Grand staff as SVG: two staves, clefs, ledger lines and whole notes.
import { BOTTOM_LINE_STEP, diatonicStep, parseName } from "./notes.js";

const NS = "http://www.w3.org/2000/svg";
const GAP = 12;                                    // px between staff lines
const STEP = GAP / 2;                              // px per diatonic step
const LEFT = 16;
const RIGHT = 404;
const BOTTOM_LINE_Y = { treble: 118, bass: 238 };  // y of E4 (treble) and G2 (bass)
export const NOTE_X = 240;

/** y of a note's center on its staff. */
export function yFor(name, clef) {
  return BOTTOM_LINE_Y[clef] - (diatonicStep(name) - BOTTOM_LINE_STEP[clef]) * STEP;
}

/** Ledger lines a note needs, as steps from the bottom line (-2 = first line below, 10 = first line above). */
export function ledgerOffsets(name, clef) {
  const offset = diatonicStep(name) - BOTTOM_LINE_STEP[clef];
  const lines = [];
  for (let o = -2; o >= offset; o -= 2) lines.push(o);
  for (let o = 10; o <= offset; o += 2) lines.push(o);
  return lines;
}

function add(parent, tag, attributes = {}, text) {
  const node = document.createElementNS(NS, tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, String(value));
  if (text !== undefined) node.textContent = text;
  parent.appendChild(node);
  return node;
}

/**
 * Draw the grand staff with notes.
 * notes: [{ name: "E4", clef: "treble", tone: "ink" | "right" | "wrong" | "hint", x?, label? }]
 */
export function renderStaff(svg, notes = []) {
  svg.replaceChildren();
  for (const clef of ["treble", "bass"]) {
    for (let line = 0; line < 5; line++) {
      const y = BOTTOM_LINE_Y[clef] - line * GAP;
      add(svg, "line", { x1: LEFT, x2: RIGHT, y1: y, y2: y, class: "staff-line" });
    }
  }
  add(svg, "line", {
    x1: LEFT, x2: LEFT, y1: BOTTOM_LINE_Y.treble - 4 * GAP, y2: BOTTOM_LINE_Y.bass, class: "system-line",
  });
  // Unicode clefs: the G clef curls around the G4 line; the F clef's dots sit around the F3 line.
  add(svg, "text", { x: LEFT + 3, y: BOTTOM_LINE_Y.treble + 9, class: "clef treble" }, "\u{1D11E}");
  add(svg, "text", { x: LEFT + 5, y: BOTTOM_LINE_Y.bass - 8.5, class: "clef bass" }, "\u{1D122}");
  for (const note of shiftSeconds(notes)) drawNote(svg, note);
}

/** Two notes one step apart in one column would overlap: move the upper one to the right. */
function shiftSeconds(notes) {
  const placed = notes.map((note) => ({ ...note, x: note.x ?? NOTE_X }));
  const columns = new Map();
  for (const note of placed) {
    const key = `${note.clef}:${note.x}`;
    if (!columns.has(key)) columns.set(key, []);
    columns.get(key).push(note);
  }
  for (const column of columns.values()) {
    column.sort((a, b) => diatonicStep(a.name) - diatonicStep(b.name));
    let below = null;
    for (const note of column) {
      if (below && !below.shifted && diatonicStep(note.name) - diatonicStep(below.name) === 1) {
        note.x += 15;
        note.shifted = true;
      }
      below = note;
    }
  }
  return placed;
}

function drawNote(svg, { name, clef, x, tone = "ink", label }) {
  const y = yFor(name, clef);
  const group = add(svg, "g", { class: `note tone-${tone}` });
  for (const offset of ledgerOffsets(name, clef)) {
    const ledgerY = BOTTOM_LINE_Y[clef] - offset * STEP;
    add(group, "line", { x1: x - 13, x2: x + 13, y1: ledgerY, y2: ledgerY, class: "ledger" });
  }
  const { accidental } = parseName(name);
  if (accidental) add(group, "text", { x: x - 20, y: y + 6, class: "accidental" }, accidental > 0 ? "♯" : "♭");
  add(group, "ellipse", { cx: x, cy: y, rx: 7.6, ry: 5.4, class: "head" });
  add(group, "ellipse", { cx: x, cy: y, rx: 4.2, ry: 2.5, class: "hole", transform: `rotate(-55 ${x} ${y})` });
  if (label) add(group, "text", { x, y: y - 13, class: "note-label" }, label);
}
