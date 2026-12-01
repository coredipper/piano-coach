// Song practice without the page: steps, the "step done" rule, and the notes to play for Listen.
// Pure functions, tested in /test.html. A song is the JSON from /api/songs/<id>; times are in
// quarter-note beats, m is a measure index, staff counts the staves of the score from the top.

const SAME_TIME = 1e-4;   // beats: notes closer than this start together

/**
 * The notes to play, in order. A step is all notes of the chosen hands that start together.
 * hands: "R", "L" or "RL". from, to: measure indices (both included).
 * Returns [{ t, m, off, notes: [midi, ...], staves: Set }]; off = beats after the start of measure m.
 */
export function buildSteps(song, { hands = "RL", from = 0, to = song.measures.length - 1 } = {}) {
  const steps = [];
  for (const note of song.notes) {
    if (!hands.includes(note.hand) || note.m < from || note.m > to) continue;
    const last = steps[steps.length - 1];
    if (last && Math.abs(note.t - last.t) < SAME_TIME) {
      if (!last.notes.includes(note.midi)) last.notes.push(note.midi);
      last.staves.add(note.staff);
    } else {
      steps.push({ t: note.t, m: note.m, off: note.t - song.measures[note.m].t, notes: [note.midi], staves: new Set([note.staff]) });
    }
  }
  for (const step of steps) step.notes.sort((a, b) => a - b);
  return steps;
}

/**
 * Is this step played? YOUR PART (learning mode): write the body, 5-10 lines.
 *
 * expected: Set of the MIDI numbers in the step (one note, or several for a chord or both hands).
 * struck:   Set of the keys pressed since the step began (wrong keys too).
 * held:     Set of the keys that are down now.
 * Return true to go on to the next step. The app calls this after every key press.
 *
 * Trade-offs: "each expected key pressed once" accepts a chord played one key after the other,
 * which is kind to a beginner but lets a broken chord pass. "All expected keys down at the same
 * time" trains real chords and both hands together, but feels strict at first. Also decide
 * whether a wrong key that is still down must come up before the step counts.
 */
export function isStepComplete(expected, struck, held) {
  // TODO(you): choose the rule. Until then: each expected key pressed at least once.
  return [...expected].every((note) => struck.has(note));
}

/**
 * Note-on and note-off times in ms after the start, to play the chosen hands and measures at bpm.
 * A note ends 15 ms early, so that the same key sounds again when it repeats.
 */
export function listenEvents(song, { hands = "RL", from = 0, to = song.measures.length - 1, bpm = song.tempo_bpm } = {}) {
  const beatMs = 60000 / bpm;
  const start = song.measures[from].t;
  const events = [];
  for (const note of song.notes) {
    if (!hands.includes(note.hand) || note.m < from || note.m > to) continue;
    const on = (note.t - start) * beatMs;
    const off = Math.max(on + 40, (note.t + note.dur - start) * beatMs - 15);
    events.push({ at: on, on: true, midi: note.midi }, { at: off, on: false, midi: note.midi });
  }
  return events.sort((a, b) => a.at - b.at || Number(a.on) - Number(b.on));   // a note-off first at the same time
}
