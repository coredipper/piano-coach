// Explore: play any key and see its name and its place on the grand staff.
import { renderStaff } from "../staff.js";
import { describeNote, intervalName, midiToName, spellForStaff } from "../notes.js";
import { el } from "../dom.js";
import { t } from "../i18n.js";

let controller = null;

export function start({ midi, staff, panel }) {
  controller = new AbortController();
  const held = new Set();
  const name = el("p", "big-name", t("explore.prompt"));
  const detail = el("p", "detail", t("explore.help"));
  panel.append(name, detail);

  midi.addEventListener("note", ({ detail: event }) => {
    if (event.type === "on") held.add(event.note);
    else held.delete(event.note);
    const keys = [...held].sort((a, b) => a - b);
    if (keys.length === 0) return;               // keep the last notes in view after you let go
    renderStaff(staff, keys.map((key) => ({ ...spellForStaff(key), tone: "ink" })));
    name.textContent = keys.map((key) => midiToName(key)).join(" ");
    name.classList.toggle("many", keys.length > 2);
    if (keys.length === 1) detail.textContent = describeNote(keys[0]);
    else if (keys.length === 2) detail.textContent = t("explore.interval", { name: intervalName(keys[0], keys[1]) });
    else detail.textContent = t("explore.chord", { count: keys.length });
  }, { signal: controller.signal });
}

export function stop() {
  controller?.abort();
  controller = null;
}
