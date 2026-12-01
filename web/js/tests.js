// Browser tests for the pure parts of the web app. Open /test.html; the title shows PASS or FAIL.
import { describeNote, diatonicStep, intervalName, midiToName, noteToMidi, staffPlace } from "./notes.js";
import { ledgerOffsets, yFor } from "./staff.js";
import { LEVELS, buildStats, pickNextNote, poolFor, weightedChoice } from "./modes/notes-drill.js";
import { buildSteps, isStepComplete, listenEvents } from "./song-steps.js";
import { LANGUAGES, MESSAGES, formatPercent, formatSeconds, setLanguage, t } from "./i18n.js";
import { pickPorts } from "./midi.js";

setLanguage("en", { save: false });   // the tests check English text; do not change the language you chose

const results = [];

function test(name, body) {
  try {
    body();
    results.push({ name, error: null });
  } catch (error) {
    results.push({ name, error: error.message });
  }
}

function equal(actual, expected) {
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  if (a !== e) throw new Error(`expected ${e}, got ${a}`);
}

test("every language has every text, with the same {values}", () => {
  const holes = (text) => [...new Set([...String(text).matchAll(/\{(\w+)\}/g)].map((m) => m[1]))].sort().join(",");
  const forms = { en: ["one", "other"], nl: ["one", "other"], ro: ["few", "one", "other"] };   // Intl.PluralRules
  for (const code of Object.keys(LANGUAGES)) {
    for (const [key, english] of Object.entries(MESSAGES.en)) {
      const message = MESSAGES[code][key];
      if (message === undefined) throw new Error(`${code} has no text for ${key}`);
      if (typeof english === "string") equal([code, key, holes(message)], [code, key, holes(english)]);
      if (typeof english === "object") {
        equal([code, key, Object.keys(message).sort()], [code, key, forms[code]]);
        for (const form of forms[code]) equal([code, key, form, holes(message[form])], [code, key, form, holes(english.other)]);
      }
    }
    for (const key of Object.keys(MESSAGES[code])) if (!(key in MESSAGES.en)) throw new Error(`${code}: unknown key ${key}`);
  }
});

test("Dutch and Romanian texts, plurals and numbers", () => {
  try {
    setLanguage("nl", { save: false });
    equal(staffPlace("C4", "treble"), "op de 1e hulplijn onder de notenbalk (vioolsleutel)");
    equal(describeNote(64), "Lijn 1 in de vioolsleutel. De lijnen in de vioolsleutel, van onder naar boven: E G B D F.");
    equal(intervalName(60, 64), "grote terts (4 halve tonen)");
    equal(formatSeconds(1250), "1,3");
    setLanguage("ro", { save: false });
    equal([1, 5, 20, 101].map((count) => t("songs.measures", { count })), ["1 măsură", "5 măsuri", "20 de măsuri", "101 măsuri"]);
    equal(intervalName(60, 84), "2 octave (24 de semitonuri)");
    equal(staffPlace("B3", "treble"), "sub linia suplimentară 1 de sub portativ (cheia sol)");
    equal(formatPercent(0.95).replace(/\s/g, " "), "95 %");
  } finally {
    setLanguage("en", { save: false });
  }
});

test("a language set with save: false is not stored", () => {
  const read = () => { try { return localStorage.getItem("piano-coach.lang"); } catch { return null; } };
  const before = read();
  setLanguage("ro", { save: false });
  setLanguage("en", { save: false });
  equal(read(), before);
});

test("MIDI ports: the preferred keyboard, else the first one with its own output", () => {
  const port = (name) => ({ name });
  const pick = (inputs, outputs) => pickPorts(inputs.map(port), outputs.map(port), "Digital Keyboard");
  equal(pick(["IAC Driver Bus 1", "Digital Keyboard"], ["IAC Driver Bus 1", "Digital Keyboard"]),
    { input: port("Digital Keyboard"), output: port("Digital Keyboard") });
  equal(pick(["Roland FP-10"], ["Roland FP-10"]), { input: port("Roland FP-10"), output: port("Roland FP-10") });
  equal(pick(["Arturia KeyStep"], ["IAC Driver Bus 1"]), { input: port("Arturia KeyStep"), output: null });
  equal(pick([], ["IAC Driver Bus 1"]), { input: null, output: null });
});

test("C4 is MIDI 60 and Bb3 is 58", () => {
  equal(noteToMidi("C4"), 60);
  equal(noteToMidi("Bb3"), 58);
  equal(noteToMidi("f#5"), 78);
});

test("names from MIDI numbers", () => {
  equal(midiToName(61), "C#4");
  equal(midiToName(70, { flats: true }), "Bb4");
});

test("diatonic steps", () => {
  equal(diatonicStep("C4"), 28);
  equal(diatonicStep("C#4"), 28);
  equal(diatonicStep("E4"), 30);
});

test("staff places", () => {
  equal(staffPlace("E4", "treble"), "line 1 of the treble staff");
  equal(staffPlace("F4", "treble"), "space 1 of the treble staff");
  equal(staffPlace("F5", "treble"), "line 5 of the treble staff");
  equal(staffPlace("A3", "bass"), "line 5 of the bass staff");
  equal(staffPlace("C4", "treble"), "on the 1st ledger line below the treble staff");
  equal(staffPlace("D4", "treble"), "just below the treble staff");
  equal(staffPlace("C4", "bass"), "on the 1st ledger line above the bass staff");
  equal(staffPlace("B3", "treble"), "below the 1st ledger line below the treble staff");
});

test("middle C description", () => {
  equal(describeNote(60), "Middle C. On the 1st ledger line below the treble staff.");
});

test("staff geometry: 5 lines 12 px apart", () => {
  equal(yFor("E4", "treble") - yFor("F5", "treble"), 48);
  equal(yFor("G2", "bass") - yFor("A3", "bass"), 48);
});

test("ledger lines", () => {
  equal(ledgerOffsets("C4", "treble"), [-2]);
  equal(ledgerOffsets("A3", "treble"), [-2, -4]);
  equal(ledgerOffsets("C4", "bass"), [10]);
  equal(ledgerOffsets("G4", "treble"), []);
});

test("intervals", () => {
  equal(intervalName(60, 64), "major 3rd (4 half steps)");
  equal(intervalName(60, 72), "octave (12 half steps)");
  equal(intervalName(60, 76), "major 3rd plus 1 octave (16 half steps)");
});

test("every level note is a valid name", () => {
  for (const level of Object.keys(LEVELS)) for (const item of poolFor(level)) noteToMidi(item.name);
});

test("stats count wrong answers per staff place", () => {
  const pool = poolFor("L1");
  const stats = buildStats(pool, [{ target: "E4", clef: "treble", correct: false, ms: 900 }],
    [{ target: "E4", clef: "treble", correct: true, ms: 1200 }]);
  equal(stats.get("treble:E4"), { seen: 2, wrong: 1, avgMs: 1200, cardsAgo: 1 });
  equal(stats.get("bass:C3"), { seen: 0, wrong: 0, avgMs: null, cardsAgo: null });
});

test("weightedChoice never picks a zero weight", () => {
  for (let i = 0; i < 200; i++) equal(weightedChoice(["a", "b", "c"], [0, 1, 0]), "b");
});

test("pickNextNote always returns an item of the pool", () => {
  const pool = poolFor("L2");
  const stats = buildStats(pool, [], []);
  for (let i = 0; i < 500; i++) {
    const item = pickNextNote(pool, stats);
    if (!pool.includes(item)) throw new Error(`not from the pool: ${JSON.stringify(item)}`);
  }
});

// Two measures of 4/4: left hand C3 + right hand E4 together, then F4; measure 2 has G4 and G2.
const SONG = {
  tempo_bpm: 120,
  measures: [{ n: "1", t: 0, len: 4 }, { n: "2", t: 4, len: 4 }],
  notes: [
    { t: 0, dur: 4, midi: 48, hand: "L", m: 0, staff: 1 },
    { t: 0, dur: 1, midi: 64, hand: "R", m: 0, staff: 0 },
    { t: 1, dur: 1, midi: 65, hand: "R", m: 0, staff: 0 },
    { t: 4, dur: 2, midi: 43, hand: "L", m: 1, staff: 1 },
    { t: 4, dur: 2, midi: 67, hand: "R", m: 1, staff: 0 },
  ],
};
const plain = (steps) => steps.map(({ t, m, off, notes, staves }) => ({ t, m, off, notes, staves: [...staves] }));

test("song steps join notes that start together", () => {
  equal(plain(buildSteps(SONG, { hands: "RL" })), [
    { t: 0, m: 0, off: 0, notes: [48, 64], staves: [1, 0] },
    { t: 1, m: 0, off: 1, notes: [65], staves: [0] },
    { t: 4, m: 1, off: 0, notes: [43, 67], staves: [1, 0] },
  ]);
});

test("song steps keep only the chosen hand and measures", () => {
  equal(plain(buildSteps(SONG, { hands: "R", from: 1, to: 1 })), [{ t: 4, m: 1, off: 0, notes: [67], staves: [0] }]);
  equal(buildSteps(SONG, { hands: "L", from: 0, to: 0 }).map((s) => s.notes), [[48]]);
});

test("isStepComplete: all keys played counts, a missing key does not", () => {
  equal(isStepComplete(new Set([48, 64]), new Set([48, 64]), new Set([48, 64])), true);
  equal(isStepComplete(new Set([48, 64]), new Set([64]), new Set([64])), false);
  equal(isStepComplete(new Set([65]), new Set([67]), new Set([67])), false);
});

test("listen events: times at the tempo, a note-off before a note-on at the same time", () => {
  const events = listenEvents(SONG, { hands: "R", from: 0, to: 0, bpm: 120 });
  equal(events, [
    { at: 0, on: true, midi: 64 },
    { at: 485, on: false, midi: 64 },
    { at: 500, on: true, midi: 65 },
    { at: 985, on: false, midi: 65 },
  ]);
  equal(listenEvents(SONG, { hands: "R", from: 1, to: 1, bpm: 60 })[0], { at: 0, on: true, midi: 67 });
});

const failures = results.filter((r) => r.error);
const list = document.getElementById("results");
for (const { name, error } of results) {
  const item = document.createElement("li");
  item.className = error ? "fail" : "pass";
  item.textContent = error ? `${name}: ${error}` : name;
  list.append(item);
}
document.getElementById("summary").textContent = failures.length
  ? `${failures.length} of ${results.length} tests failed.`
  : `All ${results.length} tests passed.`;
document.title = failures.length ? `FAIL ${failures.length}/${results.length}` : `PASS ${results.length}/${results.length}`;
console.log(document.title, failures);
