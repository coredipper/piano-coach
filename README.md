# piano-coach

Practice tools for a beginner pianist with a USB MIDI keyboard: a local Chrome app with real sheet music,
a recorder for takes, and an analyzer that checks notes and timing. Made for a Yamaha PSR-E353 on macOS.

![The Songs view: a minuet on the grand staff, with hand, measure and tempo controls above it and the keyboard below](docs/screenshot.png)

- **Explore**: play a key and see its name, its place on the grand staff, and the interval between two keys.
- **Note reading**: a note appears on the staff; play it. Four levels, 20 notes per round.
- **Songs**: import MusicXML, MIDI or PDF sheet music. Practice waits at each note until you play it.
  Listen plays the music on your keyboard. Colors on the score show what was right the first time.
- **Recorder and analyzer** (`tools/rec`, `tools/analyze.py`): record a take and get notes, timing, touch and
  legato back. Made for lessons with an AI coach (Claude Code) in the terminal.
- The app speaks English, Dutch and Romanian.

Everything runs on your computer. The server listens on 127.0.0.1 only, and the app loads nothing from the internet.

| Part | What it does | Status |
|---|---|---|
| `tools/rec` | records what you play into `sessions/` | ready |
| `tools/analyze.py` | checks notes, timing, touch and legato | ready |
| Chrome app (`server.py`, `web/`) | Explore, Note reading, Songs | ready |
| `tools/songs.py` | imports MusicXML, MIDI and PDF (Audiveris) songs; prints them (LilyPond) | ready |
| `tools/arrange.py` | turns a short text arrangement into a song | ready |
| Chrome app: technique and chords | metronome drills, chord drills | later |

## Requirements

- Python 3.11 or newer, standard library only.
- Google Chrome, or another browser with Web MIDI.
- A USB MIDI keyboard. The app takes the device named "Digital Keyboard" (Yamaha), else the first MIDI input.
  Listen needs the keyboard's MIDI output (same name as its input). Tested only with a Yamaha PSR-E353.
- macOS with the Xcode command line tools, for the recorder (`tools/rec.swift`, CoreMIDI) and the PDF page
  tool (`tools/pdfpage.swift`). The app and the Python tools also run on other systems.
- Optional: [Audiveris](https://github.com/Audiveris/audiveris) to read PDF sheet music,
  [LilyPond](https://lilypond.org) to print songs.

## Quick start

Get the code (git clone, or a ZIP from GitHub), then in its folder:

```sh
python3 tools/songs.py import tests/fixtures/ode-to-joy.musicxml               # an example song
for f in arrangements/*.txt; do python3 tools/arrange.py "$f" --import; done   # 7 easy winter songs
python3 server.py                                                               # keep it running; Ctrl-C stops it
```

Open <http://127.0.0.1:8765> in Chrome. When Chrome asks to use MIDI devices, select Allow.

## Note names

Middle C is **C4** (MIDI note 60). Yamaha manuals call middle C "C3". All tools here use C4, in every language.
Fingers: 1 = thumb, 2 = index, 3 = middle, 4 = ring, 5 = little finger.

## Keyboard settings for clean takes

- Touch response ON, so the take shows how hard you press.
- Dual, Split and auto-accompaniment (Style) OFF while you record.

## Record and analyze

```sh
swiftc -O -swift-version 5 tools/rec.swift -o tools/rec   # build once (macOS)
tools/rec --label c-five-finger-rh      # "Tink" = play now, "Glass" = saved
python3 tools/analyze.py last           # the label picks the pattern to check
python3 tools/analyze.py last --expect "C4 D4 E4 F4 G4"
python3 tools/analyze.py --patterns     # exercise names
python3 tools/analyze.py --progress     # results over time
```

`rec` stops 4 s after your last key (`--silence`), or 120 s after the first note (`--seconds`).
Ctrl-C stops early and keeps the take. Another keyboard: `tools/rec --source "part of its name"`.

## Chrome app

- Explore: play any key. You see its name, its place on the grand staff, and the interval between two keys.
- Note reading: 20 notes per round, 4 levels. Each round is saved in `sessions/`, so `analyze.py --progress` shows it.
- Songs: import a song, read its sheet music, practice it, listen to it (next section).
- Language: EN, NL or RO at the top right. The app keeps your choice; the first time, it uses the browser
  language. Song titles, the notes under a song, and some error details from the server stay in English.
  The texts are in `web/js/i18n.js`.

The server accepts takes and songs only from this page (Host and Origin checks).

## Songs

Import a song in the Chrome app (Songs > Import a song, or drop the file on the window), or in the terminal:

```sh
python3 tools/songs.py import Song.mxl                 # MusicXML: the best result
python3 tools/songs.py import song.mid --split C4      # MIDI; --split: lowest right-hand note, if the file does not say
python3 tools/songs.py list
```

- MusicXML (.mxl, .musicxml): on musescore.com select Download, then MusicXML. A free account can download
  public-domain and "Original" scores.
- MuseScore files (.mscz): export them first (MuseScore Studio: File > Export > MusicXML).
- MIDI (.mid): the notes are exact, but the app guesses the hands and rounds the rhythm to 16th notes,
  so the sheet music can look rough. When there is a choice, take MusicXML.
  For MIDI made by a program (not played live), the import also:
  - leaves out grace notes (small ornament notes), as the MusicXML import does;
  - gives a held note a second voice, so the sheet music shows its full length;
  - puts each staff in the clef with fewer ledger lines, and changes the clef where a hand changes register.
- Free classical pieces: the Mutopia Project (<https://www.mutopiaproject.org>) has MIDI files made by
  LilyPond, so the rhythm is exact. On a piece's page, download the `.mid` file (not the `-mids.zip`), then:

  ```sh
  python3 tools/songs.py import anna-magdalena-04.mid --title "Minuet in G major (BWV Anh. 114)" \
      --composer "Christian Petzold (formerly attributed to Bach)"
  ```

  These files have no finger numbers and no repeat signs: where the printed edition has repeat signs, play
  that part two times. When a file has no tempo, LilyPond writes 60: give `--tempo`.
  Pieces that work well, easiest first (the two Schumann files have no tempo; 96 is a good start):

  | Song | Mutopia piece | License |
  |---|---|---|
  | Humming Song (Schumann, op. 68 no. 3) | [651](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=651) | CC BY-SA 3.0 |
  | Minuet in G major (Petzold, BWV Anh. 114) | [75](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=75) | public domain |
  | Melody (Schumann, op. 68 no. 1) | [647](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=647) | CC BY-SA 2.5 |
  | Minuet in G minor (Petzold, BWV Anh. 115) | [76](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=76) | public domain |
  | La Candeur (Burgmüller, op. 100 no. 1) | [202](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=202) | public domain |
  | Arabesque (Burgmüller, op. 100 no. 2) | [203](https://www.mutopiaproject.org/cgibin/piece-info.cgi?id=203) | public domain |

  CC BY-SA: if you share these songs or their prints, name the Mutopia piece and its license.
- PDF: a PDF is only a picture of the notes. Audiveris (free optical music recognition; on macOS, allow it
  once in System Settings > Privacy & Security) reads the pages of one song, in the terminal:

  ```sh
  python3 tools/songs.py import SongBook.pdf --pages 28 --title "Twinkle Twinkle Little Star" --tempo 76
  ```

  `--pages` is required: PDF page numbers (in Yamaha Song Books, the printed numbers). When a page holds
  two songs, keep one with `--measures 1-17` (counted from 1 in the recognized music). Audiveris does not
  read text here, so give `--title` and `--tempo`; text labels and fingering are left out. OMR can misread
  notes: compare the song with the printed page before you practice it. A sharp picture of a page helps:

  ```sh
  swiftc -O tools/pdfpage.swift -o tools/pdfpage        # build once (macOS)
  tools/pdfpage SongBook.pdf 171 400 /tmp/p171.png
  ```

  A difficult page often reads better from a 400-dpi picture: `Audiveris -batch -export -output DIR p171.png`.
- Yamaha PSR-E353: its built-in songs do not come out over USB (Owner's Manual p. 42: song transmit is for
  User Songs). Their scores are in Yamaha's free Song Book PDF: import them as above, for your own practice.
- Own easy arrangements of public-domain songs: `arrangements/*.txt` (melody in the right hand, a simple
  left hand, finger numbers). The format is explained at the top of `tools/arrange.py`. To change one,
  edit the text file, delete the song's two files in `songs/`, and import it again:

  ```sh
  python3 tools/arrange.py arrangements/jingle-bells.txt --import
  ```

  The tests check that every measure of every arrangement has the right length.
- Print: an A4 PDF of a song, engraved by LilyPond, goes to `prints/`:

  ```sh
  python3 tools/songs.py print jingle-bells       # or: print --all
  ```
- Repeat signs: Practice and Listen play each measure once, in printed order.

In the app:
- Practice: the app waits at each note or chord until you play it. Choose the hand and the measures.
  Show keys marks the keys; Repeat starts again at the end. Each run is saved in `sessions/` (mode `songs`).
- Listen: the keyboard plays the chosen hands and measures at 50, 75 or 100% of the song's tempo.
- Colors on the score: orange = play now, green = right the first time, red = a wrong key came first.

## Lessons with Claude Code

The recorder and the analyzer are made for lessons in the terminal with an AI coach such as Claude Code.
Ask for a lesson: Claude gives one exercise and starts `tools/rec`. Play after the "Tink". Claude runs the
analyzer and gives you 2-3 corrections and the next step. A take of a song is checked against its score
(hand R or L, measures as printed):

```sh
tools/rec --label song-ode
python3 tools/analyze.py last --expect song:ode-to-joy-easy:R:1-8
```

## A daily routine (about 25-30 min)

1. 10-15 min: a lesson in a ready-made piano course app.
2. 5 min: note reading (Chrome app).
3. 5 min: five-finger pattern or scale (Chrome app).
4. 2-5 min: one recorded take for feedback.

Every week: `python3 tools/analyze.py --progress`. Set new levels and tempos.

## Your data stays on your computer

`sessions/` (your takes), `songs/` (your song library) and `prints/` are not in git (`.gitignore`).
Songs that you import from a book you own are for your own practice: do not publish them.

## Open exercises

Two functions are left as exercises. Each has a simple placeholder that works:
- `pickNextNote` in `web/js/modes/notes-drill.js`: which note comes next in Note reading.
  Weak, slow and long-unseen notes could come more often.
- `isStepComplete` in `web/js/song-steps.js`: when a note or chord of a song counts as played.

## Take format (`sessions/*.json`)

```json
{"version": 1, "source": "rec", "mode": "rec", "label": "c-five-finger-rh",
 "started_at": "2026-11-27T19:30:12+01:00", "device": "Digital Keyboard",
 "events": [{"t": 0, "type": "on", "note": 60, "vel": 72, "ch": 1},
            {"t": 410, "type": "off", "note": 60, "ch": 1},
            {"t": 900, "type": "cc", "cc": 64, "value": 127, "ch": 1}]}
```

- `t`: ms from the start of the take (for `rec`: whole ms from the first note).
- Optional: `expected` (pattern name, `song:<id>...`, or list of note names), `bpm` and `beat0`
  (ms of the first beat, for takes with a click), `results` (drill cards; for songs: `steps`, each
  `{m, notes, wrong, ms}`, plus `hands`, `from`, `to`).

Songs (`songs/<id>.json`): `measures` `[{n, t, len, time}]` and `notes` `[{t, dur, midi, hand, m, staff, finger?}]`,
times in quarter-note beats; `songs/<id>.musicxml` is the sheet music.

## Tests

```sh
python3 -m unittest discover -s tests -v       # GitHub Actions runs these on every push
```

Browser checks: start `server.py`, import the example song (Quick start), then open these pages.
The tab title shows PASS or FAIL.
- `/test.html`: logic tests (note names, staff places, steps, translations, MIDI ports).
- `/songs-check.html`: the Songs mode with a fake keyboard (needs `ode-to-joy-easy`; saves nothing).
- `/lang-check.html`: clicks EN, NL and RO in the app (needs `ode-to-joy-easy`); then puts back your language.
- `/song-preview.html?song=<id>`: the cursor must find every note of a song; shows the colors.
- `/staff-preview.html`: the Explore staff, to check by eye.

## License

MIT, see `LICENSE`. This covers the code and the arrangements in `arrangements/`; the melodies are public domain.

The sheet music is drawn by OpenSheetMusicDisplay 2.3.1 (BSD-3-Clause), vendored in `web/vendor/` from the
npm package with its checksum checked. `web/vendor/THIRD-PARTY.md` lists it and the libraries in its build.
