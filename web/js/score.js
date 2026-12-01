// Sheet music with OpenSheetMusicDisplay (OSMD 2.3.1, BSD license, in web/vendor/), loaded on first use.
// OSMD draws the score. This file moves OSMD's cursor to a time in a measure and colors noteheads.
// It is the only file that uses the OSMD API.

const OSMD_URL = "vendor/opensheetmusicdisplay.min.js";
let library = null;

function loadOsmd() {
  library ??= new Promise((resolve, reject) => {
    if (window.opensheetmusicdisplay) return resolve(window.opensheetmusicdisplay);
    const script = document.createElement("script");
    script.src = OSMD_URL;
    script.onload = () => resolve(window.opensheetmusicdisplay);
    script.onerror = () => {
      library = null;
      reject(new Error("the sheet music library did not load"));
    };
    document.head.append(script);
  });
  return library;
}

export class Score {
  constructor(container) {
    this.container = container;
    this.osmd = null;
    this.painted = [];   // [path, its fill before], to undo the colors
  }

  /** Draw a MusicXML text into the container. */
  async show(xml) {
    const lib = await loadOsmd();
    this.osmd = new lib.OpenSheetMusicDisplay(this.container, {
      backend: "svg",
      autoResize: true,
      autoBeam: true,                 // the sheet music made from MIDI files has no beams
      drawTitle: false,               // the panel shows title and composer; the page keeps its height for music
      drawComposer: false,
      drawPartNames: false,
      drawMeasureNumbersOnlyAtSystemStart: true,   // else they stand among the finger numbers
      drawingParameters: "compact",
      followCursor: false,            // goTo() scrolls, inside the page only
      cursorsOptions: [{ type: 0, color: "#3E6EC0", alpha: 0.28, follow: false }],
    });
    await this.osmd.load(xml);
    this.osmd.render();
    this.osmd.cursor.show();
  }

  /**
   * Put the cursor on measure index m, `off` beats after the start of the measure.
   * OSMD's cursor follows repeat signs, so search for the place instead of counting steps.
   * Returns false when the score has no notes at that place.
   */
  goTo(m, off) {
    const cursor = this.osmd?.cursor;
    if (!cursor) return false;
    const here = () => {
      const it = cursor.Iterator;
      return it.CurrentMeasureIndex === m && Math.abs(it.CurrentRelativeInMeasureTimestamp.RealValue * 4 - off) < 0.01;
    };
    const seek = () => {
      for (let n = 0; n < 100000 && !cursor.Iterator.EndReached; n++) {
        if (here()) return true;
        cursor.Iterator.moveToNext();
      }
      return false;
    };
    let found = seek();
    if (!found) {
      cursor.reset();
      found = seek();
    }
    if (!found) cursor.reset();
    cursor.update();                  // draw the cursor once, at the place found
    cursor.cursorElement?.scrollIntoView({ block: "nearest", inline: "nearest" });
    return found;
  }

  /** Color the notes under the cursor on these staves. Tied notes that only continue are left alone. */
  paint(staves, color) {
    const cursor = this.osmd?.cursor;
    if (!cursor) return;
    for (const gNote of cursor.GNotesUnderCursor()) {
      const note = gNote.sourceNote;
      if (!note || note.isRest() || !staves.has(note.ParentStaff?.idInMusicSheet)) continue;
      if (note.NoteTie && note.NoteTie.StartNote !== note) continue;
      const group = gNote.getSVGGElement?.();
      for (const path of group?.querySelectorAll("path") ?? []) {
        this.painted.push([path, path.style.fill]);
        path.style.fill = color;
      }
    }
  }

  clearPaint() {
    for (const [path, fill] of this.painted.reverse()) path.style.fill = fill;
    this.painted = [];
  }

  dispose() {
    this.clearPaint();
    this.osmd?.dispose();
    this.osmd = null;
    this.container.replaceChildren();
  }
}
