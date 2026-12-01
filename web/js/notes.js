// Note names, intervals and staff places.
// Middle C = C4 = MIDI 60 (scientific pitch notation). Yamaha manuals call it "C3".
// Note names are the same in every language; the words around them come from i18n.js.
import { t } from "./i18n.js";

const LETTERS = ["C", "D", "E", "F", "G", "A", "B"];
const PITCH_CLASS = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"];
const MNEMONICS = {
  treble: { lines: "E G B D F", spaces: "F A C E" },
  bass: { lines: "G B D F A", spaces: "A C E G" },
};

/** Diatonic step of the bottom line of each staff: E4 (treble) and G2 (bass). */
export const BOTTOM_LINE_STEP = { treble: 30, bass: 18 };

export function parseName(name) {
  const match = /^([A-Ga-g])(#|b)?(-?\d)$/.exec(String(name).trim());
  if (!match) throw new Error(`not a note name: ${name}`);
  const accidental = match[2] === "#" ? 1 : match[2] === "b" ? -1 : 0;
  return { letter: match[1].toUpperCase(), accidental, octave: Number(match[3]) };
}

export function noteToMidi(name) {
  const { letter, accidental, octave } = parseName(name);
  return (octave + 1) * 12 + PITCH_CLASS[letter] + accidental;
}

export function midiToName(midi, { flats = false } = {}) {
  return `${(flats ? FLAT_NAMES : SHARP_NAMES)[midi % 12]}${Math.floor(midi / 12) - 1}`;
}

export const isBlackKey = (midi) => [1, 3, 6, 8, 10].includes(midi % 12);

/** Diatonic step: C0 = 0, D0 = 1, ... C4 = 28. Sharps and flats sit on the step of their letter. */
export function diatonicStep(name) {
  const { letter, octave } = parseName(name);
  return octave * 7 + LETTERS.indexOf(letter);
}

/** Name and clef for a key played in free play: middle C and higher go on the treble staff. */
export function spellForStaff(midi) {
  return { name: midiToName(midi), clef: midi >= 60 ? "treble" : "bass" };
}

/** Where a note sits, e.g. "line 1 of the treble staff" or "on the 1st ledger line below the bass staff". */
export function staffPlace(name, clef) {
  const offset = diatonicStep(name) - BOTTOM_LINE_STEP[clef];   // 0 = bottom line, 8 = top line
  const words = { clef: t(`clef.${clef}`) };
  if (offset >= 0 && offset <= 8) {
    return offset % 2 === 0
      ? t("place.line", { ...words, n: offset / 2 + 1 })
      : t("place.space", { ...words, n: (offset + 1) / 2 });
  }
  const side = offset < 0 ? "Below" : "Above";
  const distance = offset < 0 ? -offset : offset - 8;           // steps outside the staff
  if (distance === 1) return t(`place.just${side}`, words);
  const ledger = Math.floor(distance / 2);
  const where = distance % 2 === 0 ? "onLedger" : "beyondLedger";
  return t(`place.${where}${side}`, { ...words, ordinal: t("ordinal", { n: ledger }) });
}

/** Short sentences about one key, for Explore. */
export function describeNote(midi) {
  const { name, clef } = spellForStaff(midi);
  const sentences = [];
  if (midi === 60) sentences.push(t("note.middleC"));
  if (isBlackKey(midi)) sentences.push(t("note.blackKey", { name: midiToName(midi, { flats: true }) }));
  const place = staffPlace(name, clef);
  sentences.push(`${place[0].toUpperCase()}${place.slice(1)}.`);
  const offset = diatonicStep(name) - BOTTOM_LINE_STEP[clef];
  if (offset >= 0 && offset <= 8) {
    const kind = offset % 2 === 0 ? "lines" : "spaces";
    sentences.push(t(`note.${kind}`, { clef: t(`clef.${clef}`), letters: MNEMONICS[clef][kind] }));
  }
  return sentences.join(" ");
}

/** Interval between two keys, counted in half steps, e.g. "major 3rd (4 half steps)". */
export function intervalName(a, b) {
  const halfSteps = Math.abs(b - a);
  const steps = t("halfSteps", { count: halfSteps });
  if (halfSteps <= 12) return t("interval.count", { interval: t(`interval.${halfSteps}`), steps });
  const octaves = t("octaves", { count: Math.floor(halfSteps / 12) });
  const rest = halfSteps % 12;
  return rest === 0
    ? t("interval.octaves", { octaves, steps })
    : t("interval.plus", { interval: t(`interval.${rest}`), octaves, steps });
}
