// Songs: import sheet music (MusicXML) or MIDI files, read the music, and practice it on the keyboard.
// Practice waits at each step until you play its notes (no tempo). Listen plays the song on the keyboard.
import { el } from "../dom.js";
import { formatPercent, formatSeconds, t } from "../i18n.js";
import { midiToName } from "../notes.js";
import { Player } from "../player.js";
import { Score } from "../score.js";
import { buildSteps, isStepComplete, listenEvents } from "../song-steps.js";

const HANDS = ["R", "L", "RL"];             // button text: songs.hands.* in i18n.js
const TEMPOS = [50, 75, 100];
const ACCEPT = ".mxl,.musicxml,.xml,.mid,.midi";
const MIN_STEPS_TO_SAVE = 4;
const PAUSE_BEFORE_REPEAT_MS = 1500;

let mode = null;

export function start(ctx) {
  mode = new SongsMode(ctx);
  const id = location.hash.match(/^#songs\/([a-z0-9-]+)$/)?.[1];
  if (id) mode.openSong(id);
  else mode.showLibrary();
}

export function stop() {
  mode?.close();
  mode = null;
}

function button(className, text, onClick, signal) {
  const node = el("button", className, text);
  node.type = "button";
  node.addEventListener("click", onClick, { signal });
  return node;
}

function checkbox(text, checked) {
  const label = el("label", "check");
  const input = el("input");
  input.type = "checkbox";
  input.checked = checked;
  label.append(input, text);
  return { label, input };
}

function cssColor(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

function setHash(value) {
  history.replaceState(null, "", `#${value}`);
}

class SongsMode {
  constructor(ctx) {
    this.ctx = ctx;
    this.controller = new AbortController();
    this.signal = this.controller.signal;
    this.player = new Player(ctx.midi);
    this.state = "idle";            // idle | loading | practice | listen | saving
    this.openCount = 0;             // changes when a song is opened or left, so late async work stops
    this.closed = false;
    this.song = null;
    this.score = null;
    this.run = null;
    this.timer = null;
    this.status = null;
    this.result = null;
    ctx.staff.toggleAttribute("hidden", true);   // an <svg> has no .hidden property; the attribute works
    this.sheet = el("div", "sheet");
    ctx.page.append(this.sheet);
    this.fileInput = el("input");
    Object.assign(this.fileInput, { type: "file", accept: ACCEPT, hidden: true });
    document.body.append(this.fileInput);
    this.addListeners();
  }

  /** Event listeners for the whole mode; the AbortController removes them in close(). */
  addListeners() {
    const { signal } = this;
    this.fileInput.addEventListener("change", () => {
      const [file] = this.fileInput.files;
      this.fileInput.value = "";
      this.importFile(file);
    }, { signal });
    document.addEventListener("dragover", (event) => {
      if (!event.dataTransfer?.types.includes("Files")) return;
      event.preventDefault();       // allow the drop here; else Chrome opens the file
      document.body.classList.add("dropping");
    }, { signal });
    document.addEventListener("dragleave", (event) => {
      if (!event.relatedTarget) document.body.classList.remove("dropping");
    }, { signal });
    document.addEventListener("drop", (event) => {
      document.body.classList.remove("dropping");
      if (!event.dataTransfer?.files.length) return;
      event.preventDefault();
      this.importFile(event.dataTransfer.files[0]);
    }, { signal });
    this.ctx.midi.addEventListener("note", ({ detail }) => this.onNote(detail), { signal });
    let resizeTimer = null;
    signal.addEventListener("abort", () => clearTimeout(resizeTimer));
    window.addEventListener("resize", () => {
      clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => this.redraw(), 600);   // after OSMD has drawn the score again
    }, { signal });
  }

  close() {
    this.closed = true;
    this.leaveSong();
    this.controller.abort();
    this.sheet.remove();
    this.fileInput.remove();
    this.ctx.staff.toggleAttribute("hidden", false);
    delete document.body.dataset.view;
    document.body.classList.remove("dropping");
  }

  leaveSong() {
    this.openCount += 1;
    this.player.stop();
    clearTimeout(this.timer);
    this.run = null;
    this.state = "idle";
    this.score?.dispose();
    this.score = null;
    this.song = null;
    this.ctx.keyboard.clearMarks();
  }

  // ------------------------------------------------------------ library

  async showLibrary(message) {
    this.leaveSong();
    const token = this.openCount;
    document.body.dataset.view = "library";
    setHash("songs");
    const controls = el("div", "controls");
    controls.append(button("action", t("songs.import"), () => this.fileInput.click(), this.signal));
    this.status = el("p", "status");
    this.result = el("div", "result");
    this.ctx.panel.replaceChildren(
      el("p", "big-name", t("mode.songs")),
      el("p", "detail", t("songs.importHelp")),
      controls,
      el("p", "hint-text", t("songs.dropHint")),
      this.status,
      this.result,
    );
    if (message) this.say(message, "wrong");
    const contents = el("div", "contents");
    contents.append(el("h2", "contents-title", t("songs.contents")));
    this.sheet.replaceChildren(contents);
    let songs = [];
    try {
      songs = await this.ctx.api.songs();
    } catch (error) {
      this.say(t("songs.listFailed", { error: error.message }), "wrong");
    }
    if (token !== this.openCount || this.closed) return;
    if (!songs.length) {
      contents.append(el("p", "contents-empty", t("songs.empty")));
      return;
    }
    const list = el("ol", "contents-list");
    for (const info of songs) {
      const entry = button("entry", undefined, () => this.openSong(info.id), this.signal);
      entry.append(el("span", "entry-title", info.title));
      if (info.composer) entry.append(el("span", "entry-composer", info.composer));
      entry.append(el("span", "entry-leader"), el("span", "entry-size", t("songs.measures", { count: info.measures })));
      const item = el("li");
      item.append(entry);
      list.append(item);
    }
    contents.append(list);
  }

  async importFile(file) {
    if (!file || this.closed) return;
    if (["practice", "listen", "saving"].includes(this.state)) {
      this.say(t("songs.stopFirst"), "wrong");
      return;
    }
    this.say(t("songs.importing", { file: file.name }));
    try {
      const info = await this.ctx.api.importSong(file);
      if (!this.closed) this.openSong(info.id);
    } catch (error) {
      if (!this.closed) this.showLibrary(t("songs.notImported", { file: file.name, error: error.message }));
    }
  }

  // ------------------------------------------------------------ one song

  async openSong(id) {
    this.leaveSong();
    const token = this.openCount;
    this.state = "loading";
    document.body.dataset.view = "song";
    setHash(`songs/${id}`);
    this.status = this.result = null;
    this.ctx.panel.replaceChildren(el("p", "detail", t("songs.opening")));
    const box = el("div", "score");
    this.sheet.replaceChildren(box);
    let song;
    let xml;
    try {
      [song, xml] = await Promise.all([this.ctx.api.song(id), this.ctx.api.score(id)]);
    } catch (error) {
      if (token === this.openCount && !this.closed) this.showLibrary(t("songs.openFailed", { error: error.message }));
      return;
    }
    if (token !== this.openCount || this.closed) return;
    this.song = song;
    this.hands = song.notes.some((n) => n.hand === "R") ? "R" : "L";   // one hand first, as in lessons
    this.from = 0;
    this.to = song.measures.length - 1;
    this.buildSongPanel();
    this.say(t("songs.drawing"));
    this.score = new Score(box);
    let drawn = true;
    try {
      await this.score.show(xml);
    } catch (error) {
      drawn = false;
      if (token === this.openCount) {
        this.say(t("songs.drawFailed", { error: error.message }), "wrong");
      }
    }
    if (token !== this.openCount || this.closed) return;
    this.state = "idle";
    this.refresh();
    if (drawn) this.showStart();
  }

  buildSongPanel() {
    const { song, signal } = this;
    const head = el("div", "song-head");
    head.append(button("back", t("songs.allSongs"), () => this.showLibrary(), signal), el("h2", "song-title", song.title));
    if (song.composer) head.append(el("span", "song-composer", song.composer));

    const present = new Set(song.notes.map((n) => n.hand));
    const hands = el("div", "segmented");
    hands.setAttribute("role", "group");
    hands.setAttribute("aria-label", t("songs.handsLabel"));
    this.handButtons = [];
    for (const key of HANDS) {
      if (![...key].every((hand) => present.has(hand))) continue;
      const choice = button(undefined, t(`songs.hands.${key}`), () => this.choose({ hands: key }), signal);
      choice.dataset.hands = key;
      this.handButtons.push(choice);
      hands.append(choice);
    }
    this.fromSelect = this.measureSelect(t("songs.firstMeasure"), 0);
    this.toSelect = this.measureSelect(t("songs.lastMeasure"), song.measures.length - 1);
    const range = el("div", "range");
    range.append(el("span", undefined, t("songs.measuresLabel")), this.fromSelect, el("span", undefined, t("songs.to")), this.toSelect);
    this.keys = checkbox(t("songs.showKeys"), true);
    this.repeat = checkbox(t("songs.repeat"), false);
    this.keys.input.addEventListener("change", () => this.showKeys(), { signal });

    this.practiceButton = button("action", t("songs.practice"),
      () => (this.state === "practice" ? this.finishPractice(false) : this.practice()), signal);
    this.listenButton = button("action quiet", t("songs.listen"),
      () => (this.state === "listen" ? this.stopListen() : this.listen()), signal);
    this.tempoSelect = el("select");
    this.tempoSelect.setAttribute("aria-label", t("songs.tempoLabel"));
    for (const percent of TEMPOS) {
      const option = el("option", undefined, t("songs.tempoOption", {
        percent: formatPercent(percent / 100), bpm: Math.round((song.tempo_bpm * percent) / 100),
      }));
      option.value = String(percent);
      this.tempoSelect.append(option);
    }
    this.tempoSelect.value = "75";

    const choices = el("div", "controls");
    choices.append(hands, range, this.keys.label, this.repeat.label);
    const actions = el("div", "controls");
    actions.append(this.practiceButton, this.listenButton, this.tempoSelect);
    this.status = el("p", "status");
    this.result = el("div", "result");
    this.ctx.panel.replaceChildren(head, choices, actions, this.status, this.result);
    if (song.warnings?.length) {
      const notes = el("ul", "file-notes");
      for (const warning of song.warnings) notes.append(el("li", undefined, warning));
      this.ctx.panel.append(notes);
    }
    this.refresh();
  }

  measureSelect(label, value) {
    const select = el("select");
    select.setAttribute("aria-label", label);
    this.song.measures.forEach((measure, index) => {
      const option = el("option", undefined, String(measure.n));
      option.value = String(index);
      select.append(option);
    });
    select.value = String(value);
    select.addEventListener("change", () => {
      this.choose({ from: Number(this.fromSelect.value), to: Number(this.toSelect.value) });
    }, { signal: this.signal });
    return select;
  }

  choose({ hands = this.hands, from = this.from, to = this.to }) {
    if (this.state !== "idle") return;
    clearTimeout(this.timer);
    this.hands = hands;
    this.from = Math.min(from, to);
    this.to = Math.max(from, to);
    this.fromSelect.value = String(this.from);
    this.toSelect.value = String(this.to);
    this.result.replaceChildren();
    this.refresh();
    this.showStart();
  }

  selection() {
    return { hands: this.hands, from: this.from, to: this.to };
  }

  label(index) {
    return String(this.song?.measures[index]?.n ?? index + 1);
  }

  refresh() {
    if (!this.song || !this.practiceButton) return;
    const busy = this.state !== "idle";
    for (const choice of this.handButtons) {
      choice.setAttribute("aria-pressed", String(choice.dataset.hands === this.hands));
      choice.disabled = busy;
    }
    this.fromSelect.disabled = this.toSelect.disabled = this.tempoSelect.disabled = busy;
    this.practiceButton.textContent = t(this.state === "practice" ? "songs.stop" : "songs.practice");
    this.practiceButton.disabled = busy && this.state !== "practice";
    this.listenButton.textContent = t(this.state === "listen" ? "songs.stop" : "songs.listen");
    this.listenButton.disabled = busy && this.state !== "listen";
  }

  say(text, tone) {
    if (!this.status) return;
    this.status.textContent = text;
    this.status.classList.toggle("wrong", tone === "wrong");
  }

  /** Cursor on the first note of the chosen hands and measures. */
  showStart() {
    if (this.state !== "idle" || !this.song) return;
    const steps = buildSteps(this.song, this.selection());
    this.score?.clearPaint();
    this.ctx.keyboard.clearMarks();
    const range = { from: this.label(this.from), to: this.label(this.to) };
    if (!steps.length) {
      this.say(t(`songs.noNotes.${this.hands}`, range));
      return;
    }
    this.score?.goTo(steps[0].m, steps[0].off);
    this.say(t("songs.ready", {
      ...range, hands: t(`songs.hands.${this.hands}`), steps: t("songs.steps", { count: steps.length }),
    }));
  }

  redraw() {
    if (this.closed || !this.song) return;
    if (this.state === "practice" && this.run) {
      const step = this.run.steps[this.run.i];
      this.score?.clearPaint();
      this.run.placed = this.score?.goTo(step.m, step.off) ?? false;
      if (this.run.placed) this.score.paint(step.staves, cssColor("--hint"));
    } else if (this.state === "idle") {
      const [first] = buildSteps(this.song, this.selection());
      if (first) this.score?.goTo(first.m, first.off);
    }
  }

  // ------------------------------------------------------------ practice: wait for the right keys

  practice() {
    clearTimeout(this.timer);
    const steps = buildSteps(this.song, this.selection());
    if (!steps.length) return this.showStart();
    this.result.replaceChildren();
    this.score?.clearPaint();
    const now = performance.now();
    this.run = {
      steps, i: 0, selection: this.selection(), results: [], events: [], t0: now,
      startedAt: this.ctx.localIso(), struck: new Set(), wrong: [], stepStart: now, placed: false,
    };
    this.state = "practice";
    this.refresh();
    this.showStep();
  }

  showStep() {
    const { run } = this;
    const step = run.steps[run.i];
    run.struck = new Set();
    run.wrong = [];
    run.stepStart = performance.now();
    run.placed = this.score?.goTo(step.m, step.off) ?? false;
    if (run.placed) this.score.paint(step.staves, cssColor("--hint"));
    this.ctx.keyboard.clearMarks();
    if (this.keys.input.checked) for (const note of step.notes) this.ctx.keyboard.mark(note, "hint");
    const key = step.notes.length > 1 ? "songs.playNotes" : "songs.playNote";
    this.say(t(key, { m: this.label(step.m), i: run.i + 1, n: run.steps.length }));
  }

  showKeys() {
    if (this.state !== "practice" || !this.run) return;
    for (const note of this.run.steps[this.run.i].notes) {
      if (this.run.struck.has(note)) continue;
      if (this.keys.input.checked) this.ctx.keyboard.mark(note, "hint");
      else this.ctx.keyboard.unmark(note);
    }
  }

  onNote(event) {
    const { run } = this;
    if (this.state !== "practice" || !run) return;
    const at = Math.round((event.t - run.t0) * 10) / 10;   // not "t": that is the text function
    run.events.push(event.type === "on"
      ? { t: at, type: "on", note: event.note, vel: event.vel, ch: event.ch }
      : { t: at, type: "off", note: event.note, ch: event.ch });
    const { keyboard } = this.ctx;
    if (event.type === "off") {
      if (keyboard.tone(event.note) === "wrong") keyboard.unmark(event.note);
      return;
    }
    const step = run.steps[run.i];
    run.struck.add(event.note);
    if (step.notes.includes(event.note)) {
      keyboard.mark(event.note, "right");
    } else {
      run.wrong.push(event.note);
      keyboard.mark(event.note, "wrong");
      const key = step.notes.length > 1 ? "songs.notNotes" : "songs.notNote";
      this.say(t(key, { name: midiToName(event.note) }), "wrong");
    }
    const held = new Set(this.ctx.midi.down.keys());
    if (isStepComplete(new Set(step.notes), run.struck, held)) this.completeStep(event.t);
  }

  completeStep(at) {
    const { run } = this;
    const step = run.steps[run.i];
    run.results.push({
      m: this.label(step.m), t: step.t, ms: Math.round(at - run.stepStart),
      notes: step.notes.map((n) => midiToName(n)), wrong: run.wrong.map((n) => midiToName(n)),
    });
    if (run.placed) this.score.paint(step.staves, cssColor(run.wrong.length ? "--wrong" : "--right"));
    run.i += 1;
    if (run.i >= run.steps.length) this.finishPractice(true);
    else this.showStep();
  }

  async finishPractice(complete) {
    const { run } = this;
    if (!run) return;
    this.run = null;
    this.ctx.keyboard.clearMarks();
    if (run.results.length < (complete ? 1 : MIN_STEPS_TO_SAVE)) {
      this.state = "idle";
      this.refresh();
      this.say(t("songs.tooFew"));
      return;
    }
    this.state = "saving";
    this.refresh();
    this.say(t(complete ? "songs.doneSaving" : "songs.stoppedSaving"));
    const { hands, from, to } = run.selection;
    const take = {
      version: 1, mode: "songs", label: this.song.id, started_at: run.startedAt, events: run.events,
      results: { hands, from: this.label(from), to: this.label(to), complete, steps: run.results },
    };
    const token = this.openCount;
    let summary = null;
    let problem = null;
    try {
      summary = await this.ctx.api.save(take);
    } catch (error) {
      problem = error.message;
    }
    if (token !== this.openCount || this.closed) return;
    this.state = "idle";
    this.refresh();
    this.showResult(summary?.steps ? summary : localSummary(run.results), run.selection);
    if (problem) this.say(t("songs.notSaved", { error: problem }), "wrong");
    else this.say(t(complete ? "songs.doneSaved" : "songs.stoppedSaved"));
    if (complete && this.repeat.input.checked) this.timer = setTimeout(() => this.practice(), PAUSE_BEFORE_REPEAT_MS);
  }

  showResult(s, selection) {
    const lines = [t("songs.result", { clean: s.clean, count: s.steps, percent: formatPercent(s.accuracy) })];
    if (s.median_ms) lines.push(t("songs.time", { seconds: formatSeconds(s.median_ms) }));
    if (s.hardest_measures?.length) lines.push(t("songs.mostMistakes", { measures: s.hardest_measures.join(", ") }));
    const slow = s.slow_spots?.[0];
    if (slow) {
      lines.push(t("songs.slowest", { measure: slow.measure, notes: slow.notes.join(" "), seconds: formatSeconds(slow.ms) }));
    }
    lines.push(this.nextStep(s, selection));
    this.result.replaceChildren(...lines.map((line) => el("p", undefined, line)));
  }

  nextStep(s, { hands }) {
    const hardest = s.hardest_measures?.[0];
    if (s.accuracy < 0.8 && hardest) {
      return t("songs.next.measure", { m: hardest });
    }
    if (s.accuracy < 0.95) return t("songs.next.again", { percent: formatPercent(0.95) });
    const both = this.handButtons.some((b) => b.dataset.hands === "RL");
    if (hands === "R" && both) return t("songs.next.left");
    if (hands === "L" && both) return t("songs.next.both");
    return t("songs.next.record");
  }

  // ------------------------------------------------------------ listen: the keyboard plays the song

  listen() {
    if (!this.ctx.midi.output) {
      this.say(t("songs.connectFirst"), "wrong");
      return;
    }
    const selection = this.selection();
    const percent = Number(this.tempoSelect.value);
    const bpm = (this.song.tempo_bpm * percent) / 100;
    const beatMs = 60000 / bpm;
    const start = this.song.measures[selection.from].t;
    const events = listenEvents(this.song, { ...selection, bpm });
    if (!events.length) return this.showStart();
    const { keyboard } = this.ctx;
    const cues = [];
    for (const step of buildSteps(this.song, selection)) {
      cues.push({
        at: (step.t - start) * beatMs,
        run: () => {
          this.score?.clearPaint();
          if (this.score?.goTo(step.m, step.off)) this.score.paint(step.staves, cssColor("--pressed"));
          this.say(t("songs.listening", { percent: formatPercent(percent / 100), m: this.label(step.m) }));
        },
      });
    }
    for (const event of events) {
      cues.push({ at: event.at, run: () => (event.on ? keyboard.mark(event.midi, "play") : keyboard.unmark(event.midi)) });
    }
    cues.sort((a, b) => a.at - b.at);
    this.result.replaceChildren();
    keyboard.clearMarks();
    this.state = "listen";
    this.refresh();
    this.player.play(events, cues, () => this.endListen(t("songs.listenDone")));
  }

  stopListen() {
    this.player.stop();
    this.endListen(t("songs.stopped"));
  }

  endListen(message) {
    if (this.state !== "listen") return;
    this.state = "idle";
    this.ctx.keyboard.clearMarks();
    this.score?.clearPaint();
    this.refresh();
    this.say(message);
  }
}

/** The same numbers as analyze.py, for when the server is not reachable. */
function localSummary(steps) {
  const clean = steps.filter((s) => !s.wrong.length).length;
  const times = steps.map((s) => s.ms).sort((a, b) => a - b);
  const wrongByMeasure = new Map();
  for (const s of steps) wrongByMeasure.set(s.m, (wrongByMeasure.get(s.m) ?? 0) + s.wrong.length);
  return {
    steps: steps.length,
    clean,
    accuracy: steps.length ? clean / steps.length : 0,
    median_ms: times.length ? times[Math.floor(times.length / 2)] : null,
    hardest_measures: [...wrongByMeasure].filter(([, n]) => n).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([m]) => m),
    slow_spots: [],
  };
}
