// Note reading: a note appears on the grand staff; play that key. Level names: notes.level.* in i18n.js.
import { NOTE_X, renderStaff } from "../staff.js";
import { midiToName, noteToMidi } from "../notes.js";
import { el } from "../dom.js";
import { formatPercent, formatSeconds, t } from "../i18n.js";

export const LEVELS = {
  L1: { treble: ["C4", "D4", "E4", "F4", "G4"], bass: ["C3", "D3", "E3", "F3", "G3"] },
  L2: {
    treble: ["E4", "F4", "G4", "A4", "B4", "C5", "D5", "E5", "F5"],
    bass: ["G2", "A2", "B2", "C3", "D3", "E3", "F3", "G3", "A3"],
  },
  L3: {
    treble: ["A3", "B3", "C4", "D4", "G5", "A5", "B5", "C6"],
    bass: ["C2", "D2", "E2", "F2", "B3", "C4", "D4", "E4"],
  },
  L4: {
    treble: ["F#4", "Bb4", "C#5", "Eb5", "G#4", "Ab4"],
    bass: ["F#3", "Bb2", "C#3", "Eb3", "G#2", "Ab2"],
  },
};
const CARDS_PER_TAKE = 20;
const PAUSE_AFTER_RIGHT_MS = 500;
const PAUSE_AFTER_WRONG_MS = 1800;
const LEVEL_KEY = "piano-coach.level";

/** Every card of a level: [{ id: "treble:E4", name: "E4", clef: "treble", midi: 64 }, ...] */
export function poolFor(level) {
  const { treble, bass } = LEVELS[level];
  return [
    ...treble.map((name) => ({ name, clef: "treble" })),
    ...bass.map((name) => ({ name, clef: "bass" })),
  ].map((item) => ({ ...item, id: `${item.clef}:${item.name}`, midi: noteToMidi(item.name) }));
}

/** What the drill knows about each card, from the last takes of this level and this take. */
export function buildStats(pool, pastCards, currentCards) {
  const all = [...pastCards, ...currentCards];
  const stats = new Map();
  for (const item of pool) {
    const mine = [];
    all.forEach((card, index) => { if (`${card.clef}:${card.target}` === item.id) mine.push({ ...card, index }); });
    const rightTimes = mine.filter((card) => card.correct && card.ms != null).map((card) => card.ms);
    stats.set(item.id, {
      seen: mine.length,
      wrong: mine.filter((card) => !card.correct).length,
      avgMs: rightTimes.length ? rightTimes.reduce((a, b) => a + b, 0) / rightTimes.length : null,
      cardsAgo: mine.length ? all.length - mine[mine.length - 1].index : null,
    });
  }
  return stats;
}

/** Pick one item at random; a bigger weight gives a bigger chance. All weights 0 = equal chance. */
export function weightedChoice(items, weights) {
  const total = weights.reduce((sum, w) => sum + Math.max(0, w), 0);
  if (!(total > 0)) return items[Math.floor(Math.random() * items.length)];
  let r = Math.random() * total;
  for (let i = 0; i < items.length; i++) {
    r -= Math.max(0, weights[i]);
    if (r < 0) return items[i];
  }
  return items[items.length - 1];
}

/**
 * Choose the next card. YOUR PART (learning mode): write the body, 5-10 lines.
 *
 * pool:  [{ id: "treble:E4", name: "E4", clef: "treble", midi: 64 }, ...]
 *        The card that was just shown is already removed, so a note never comes twice in a row.
 * stats: Map id -> { seen, wrong, avgMs, cardsAgo }
 *        seen      cards with this note (last 10 takes of this level + this take)
 *        wrong     wrong answers among them
 *        avgMs     mean time of the right answers, or null
 *        cardsAgo  cards since this note was shown, or null when it was never shown
 * Return one item of pool. weightedChoice(pool, weights) does the random part.
 *
 * Trade-offs: a big weight for mistakes repeats one note again and again; a small one gives weak
 * notes no extra practice. A slow right answer also means "not automatic yet". A note that you
 * have never seen should come soon.
 */
export function pickNextNote(pool, stats) {
  // TODO(you): give each note a weight from its stats. Until then, every note has the same chance.
  return weightedChoice(pool, pool.map(() => 1));
}

let controller = null;
let timer = null;

export function start({ midi, keyboard, staff, panel, api, localIso }) {
  controller = new AbortController();
  let state = "idle";                  // idle | waiting | feedback | saving
  let level = readLevel();
  let pool = [];
  let pastCards = [];
  let cards = [];
  let events = [];
  let card = null;
  let shownAt = 0;
  let takeStart = 0;
  let startedAt = "";

  const prompt = el("p", "big-name", t("mode.notes"));
  const detail = el("p", "detail", t("notes.help", { count: CARDS_PER_TAKE }));
  const select = el("select");
  for (const key of Object.keys(LEVELS)) {
    const option = el("option", undefined, t("notes.levelOption", { n: key.slice(1), title: t(`notes.level.${key}`) }));
    option.value = key;
    select.append(option);
  }
  select.value = level;
  const levelLabel = el("label", "level", t("notes.levelLabel"));
  levelLabel.append(select);
  const startButton = el("button", "action", t("notes.start", { count: CARDS_PER_TAKE }));
  startButton.type = "button";
  const controls = el("div", "controls");
  controls.append(levelLabel, startButton);
  const result = el("div", "result");
  panel.append(prompt, detail, controls, result);

  startButton.addEventListener("click", begin, { signal: controller.signal });

  async function begin() {
    level = select.value;
    saveLevel(level);
    startButton.disabled = select.disabled = true;
    result.replaceChildren();
    pool = poolFor(level);
    pastCards = await loadPastCards(api, level);
    cards = [];
    events = [];
    takeStart = performance.now();
    startedAt = localIso();
    showNext(null);
  }

  function showNext(previousId) {
    keyboard.clearMarks();
    if (cards.length >= CARDS_PER_TAKE) return finish();
    const choices = pool.filter((item) => item.id !== previousId);
    card = pickNextNote(choices, buildStats(pool, pastCards, cards));
    renderStaff(staff, [{ name: card.name, clef: card.clef, tone: "ink" }]);
    prompt.textContent = t("notes.playThis");
    detail.classList.remove("wrong");
    detail.textContent = t("notes.progress", { i: cards.length + 1, n: CARDS_PER_TAKE });
    shownAt = performance.now();
    state = "waiting";
  }

  function answer(event) {
    const correct = event.note === card.midi;
    const played = midiToName(event.note);
    cards.push({ target: card.name, clef: card.clef, played, correct, ms: Math.round(event.t - shownAt) });
    state = "feedback";
    if (correct) {
      renderStaff(staff, [{ name: card.name, clef: card.clef, tone: "right" }]);
      keyboard.mark(event.note, "right");
      prompt.textContent = t("notes.right", { name: card.name });
    } else {
      renderStaff(staff, [
        { name: card.name, clef: card.clef, tone: "ink", label: card.name },
        { name: played, clef: card.clef, tone: "wrong", x: NOTE_X + 70, label: played },
      ]);
      keyboard.mark(event.note, "wrong");
      keyboard.mark(card.midi, "hint");
      prompt.textContent = t("notes.thisIs", { name: card.name });
      detail.classList.add("wrong");
      detail.textContent = t("notes.wrong", { played, name: card.name });
    }
    const shownId = card.id;
    timer = setTimeout(() => showNext(shownId), correct ? PAUSE_AFTER_RIGHT_MS : PAUSE_AFTER_WRONG_MS);
  }

  async function finish() {
    state = "saving";
    renderStaff(staff, []);
    prompt.textContent = t("notes.done");
    detail.textContent = t("notes.saving");
    const take = { version: 1, mode: "notes", label: level, started_at: startedAt, events, results: { cards } };
    let summary;
    try {
      summary = await api.save(take);
      detail.textContent = t("notes.saved");
    } catch (error) {
      detail.textContent = t("notes.notSaved", { error: error.message });
    }
    showResult(result, summary?.cards ? summary : localSummary(cards));
    startButton.textContent = t("notes.again");
    startButton.disabled = select.disabled = false;
    state = "idle";
  }

  midi.addEventListener("note", ({ detail: event }) => {
    if (state !== "waiting" && state !== "feedback") return;
    const at = Math.round((event.t - takeStart) * 10) / 10;   // not "t": that is the text function
    events.push(event.type === "on"
      ? { t: at, type: "on", note: event.note, vel: event.vel, ch: event.ch }
      : { t: at, type: "off", note: event.note, ch: event.ch });
    if (event.type === "on" && state === "waiting") answer(event);
  }, { signal: controller.signal });
}

export function stop() {
  controller?.abort();
  controller = null;
  clearTimeout(timer);
}

async function loadPastCards(api, level) {
  try {
    const takes = await api.recent("notes", level, 10);      // newest first
    return takes.reverse().flatMap((take) => take.results?.cards ?? []);
  } catch {
    return [];
  }
}

function localSummary(cards) {
  const right = cards.filter((card) => card.correct);
  const times = right.map((card) => card.ms).sort((a, b) => a - b);
  const misses = new Map();
  for (const card of cards) if (!card.correct) misses.set(card.target, (misses.get(card.target) ?? 0) + 1);
  return {
    cards: cards.length,
    right: right.length,
    accuracy: cards.length ? right.length / cards.length : 0,
    median_ms: times.length ? times[Math.floor(times.length / 2)] : null,
    weakest: [...misses.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([target]) => target),
  };
}

function showResult(container, summary) {
  container.replaceChildren(
    el("p", undefined, t("notes.score", { right: summary.right, cards: summary.cards, percent: formatPercent(summary.accuracy) })),
  );
  if (summary.median_ms) {
    container.append(el("p", undefined, t("notes.time", { seconds: formatSeconds(summary.median_ms) })));
  }
  if (summary.weakest?.length) {
    container.append(el("p", undefined, t("notes.weakest", { notes: summary.weakest.join(", ") })));
  }
}

function readLevel() {
  try {
    const saved = localStorage.getItem(LEVEL_KEY);
    return saved in LEVELS ? saved : "L1";
  } catch {
    return "L1";
  }
}

function saveLevel(level) {
  try { localStorage.setItem(LEVEL_KEY, level); } catch { /* storage is optional */ }
}
