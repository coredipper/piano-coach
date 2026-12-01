// Piano coach web app: shared parts and mode switching.
import { Midi } from "./midi.js";
import { Keyboard } from "./keyboard.js";
import { renderStaff } from "./staff.js";
import * as explore from "./modes/explore.js";
import * as notesDrill from "./modes/notes-drill.js";
import * as songs from "./modes/songs.js";
import { getLanguage, onLanguageChange, setLanguage, t, translatePage } from "./i18n.js";

const MODES = { explore, notes: notesDrill, songs };

const midi = new Midi("Digital Keyboard");
const keyboard = new Keyboard(document.getElementById("keyboard"));
const staff = document.getElementById("staff");
const page = document.querySelector(".page");
const panel = document.getElementById("panel");
const device = document.getElementById("device");

async function getJson(url) {
  const response = await fetch(url);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error ?? t("error.server", { status: response.status }));
  return body;
}

const api = {
  async save(take) {
    const response = await fetch("/api/session", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(take),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error ?? t("error.server", { status: response.status }));
    return body;
  },
  async recent(mode, label, limit = 10) {
    const query = new URLSearchParams({ mode, limit: String(limit) });
    if (label) query.set("label", label);
    const response = await fetch(`/api/sessions?${query}`);
    return response.ok ? (await response.json()).takes : [];
  },
  async songs() {
    return (await getJson("/api/songs")).songs;
  },
  song(id) {
    return getJson(`/api/songs/${encodeURIComponent(id)}`);
  },
  async score(id) {
    const response = await fetch(`/api/songs/${encodeURIComponent(id)}/score`);
    if (!response.ok) throw new Error(t("error.noScore", { status: response.status }));
    return response.text();
  },
  /** Send a MusicXML or MIDI file; the server checks it and saves it as a song. */
  async importSong(file) {
    const response = await fetch("/api/songs", {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream", "X-Filename": encodeURIComponent(file.name) },
      body: file,
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.error ?? t("error.server", { status: response.status }));
    return body;
  },
};

/** Local time with its offset, e.g. 2026-11-27T20:30:51+01:00. */
function localIso(date = new Date()) {
  const pad = (n) => String(Math.trunc(Math.abs(n))).padStart(2, "0");
  const offset = -date.getTimezoneOffset();
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
    + `T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
    + `${offset >= 0 ? "+" : "-"}${pad(offset / 60)}:${pad(offset % 60)}`;
}

let midiStatus = { state: "starting" };
function showStatus() {
  device.textContent = t(`status.${midiStatus.state}`, { name: midiStatus.name });
  device.dataset.state = midiStatus.state;
}
midi.addEventListener("status", ({ detail }) => {
  midiStatus = detail;
  showStatus();
});
midi.addEventListener("note", ({ detail }) => {
  if (detail.type === "on") keyboard.press(detail.note);
  else keyboard.release(detail.note);
});
window.addEventListener("blur", () => midi.releaseAll());   // no stuck keys after you switch windows

let current = null;
let currentName = null;
function switchTo(name) {
  current?.stop();
  currentName = name;
  for (const button of document.querySelectorAll("[data-mode]")) {
    button.setAttribute("aria-pressed", String(button.dataset.mode === name));
  }
  keyboard.clearMarks();
  renderStaff(staff, []);
  panel.replaceChildren();
  document.body.dataset.mode = name;
  if (!location.hash.startsWith(`#${name}`)) history.replaceState(null, "", `#${name}`);
  current = MODES[name];
  current.start({ midi, keyboard, staff, page, panel, api, localIso });
  try { localStorage.setItem("piano-coach.mode", name); } catch { /* storage is optional */ }
}

for (const button of document.querySelectorAll("[data-mode]")) {
  button.addEventListener("click", () => switchTo(button.dataset.mode));
}

// Language: the header text changes at once; the open mode starts again in the new language, as after a
// mode change (an open song opens again from the address; a running round or Listen stops).
const languageButtons = document.querySelectorAll("[data-lang]");
function showLanguage() {
  translatePage();
  for (const button of languageButtons) button.setAttribute("aria-pressed", String(button.dataset.lang === getLanguage()));
  showStatus();
}
for (const button of languageButtons) button.addEventListener("click", () => setLanguage(button.dataset.lang));
onLanguageChange(() => {
  showLanguage();
  if (currentName) switchTo(currentName);
});
showLanguage();

// The address can name the mode, e.g. #songs or #songs/ode-to-joy-easy; else the last mode used.
let firstMode = location.hash.slice(1).split("/")[0];
if (!(firstMode in MODES)) {
  try { firstMode = localStorage.getItem("piano-coach.mode") ?? "explore"; } catch { firstMode = "explore"; }
}
switchTo(firstMode in MODES ? firstMode : "explore");
midi.connect();
