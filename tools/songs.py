#!/usr/bin/env python3
"""Import songs for practice: MusicXML (.mxl, .musicxml, .xml), MIDI (.mid) and PDF sheet music.

Examples:
  python3 tools/songs.py import ~/Downloads/Ode_to_Joy.mxl
  python3 tools/songs.py import song.mid --split C4    MIDI without hand tracks: right hand from C4 up
  python3 tools/songs.py import book.pdf --pages 28 --title "Twinkle Twinkle" --tempo 76
  python3 tools/songs.py list
  python3 tools/songs.py show ode-to-joy

A PDF is only a picture of the notes. Audiveris (free optical music recognition, installed
separately) reads the pages of one song and makes MusicXML; then the normal import runs.
Check the result against the printed page: OMR can misread notes.

Each song is saved as two files in songs/:
  <id>.json      the notes that the app checks: times in quarter-note beats, hand, finger
  <id>.musicxml  the sheet music that the app shows. For a MIDI file it is made here,
                 with the rhythm rounded to 16th notes.
Middle C is C4 (MIDI 60). Standard library only. server.py imports this file.
"""
from __future__ import annotations

import argparse
import bisect
import copy
import io
import json
import os
import re
import shutil
import statistics
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

from analyze import midi_to_name, note_to_midi

ROOT = Path(__file__).resolve().parent.parent
SONGS_DIR = ROOT / "songs"
MAX_FILE_BYTES = 10 * 1024 * 1024      # largest file the app accepts
MAX_XML_BYTES = 40 * 1024 * 1024       # largest MusicXML inside an .mxl file
MAX_MIDI_EVENTS = 500_000
MAX_MEASURES = 5000
GRID = Fraction(1, 4)                  # MIDI times are rounded to 16th notes (1 = one quarter note)
DEFAULT_TEMPO = 100
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
AUDIVERIS = "/Applications/Audiveris.app/Contents/MacOS/Audiveris"   # PIANO_COACH_AUDIVERIS overrides it
OMR_TIMEOUT_S = 600
PAGES_RE = re.compile(r"^\d{1,4}(-\d{1,4})?( \d{1,4}(-\d{1,4})?)*$")   # "28", "28-29", "5 7-8"

_NATURAL = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_LETTERS = "CDEFGAB"


class SongError(ValueError):
    """The file cannot become a song. The message says why and what to do."""


@dataclass
class SongNote:
    t: Fraction            # start, in quarter-note beats from the start of the song
    dur: Fraction
    midi: int
    hand: str              # "R" or "L"
    staff: int = 0         # staff in the sheet music, counted from the top (0 = first staff)
    finger: int | None = None

    @property
    def end(self) -> Fraction:
        return self.t + self.dur


@dataclass
class Measure:
    label: str             # the measure number printed in the score ("0" for a pickup)
    t: Fraction
    length: Fraction
    time: str              # time signature, e.g. "3/4"


@dataclass
class Song:
    title: str
    composer: str
    kind: str              # "musicxml" or "midi"
    measures: list[Measure]
    notes: list[SongNote]
    tempo: int = DEFAULT_TEMPO
    key_fifths: int = 0
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- any file

def import_bytes(data: bytes, filename: str, split: int = 60) -> tuple[Song, str | None]:
    """Read a song file. Returns the song and its MusicXML text (None: make it from the song)."""
    if not data:
        raise SongError("The file is empty.")
    if len(data) > MAX_FILE_BYTES:
        raise SongError(f"The file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB.")
    title = _title_from(filename)
    if data[:4] == b"MThd":
        return parse_midi(data, title, split), None
    if data[:5] == b"%PDF-":
        raise SongError("This is a PDF: a picture of the notes. Import it in the terminal, with the pages "
                        "of one song: python3 tools/songs.py import FILE.pdf --pages 28 (or ask Claude).")
    if data[:4] == b"PK\x03\x04":
        data = _read_mxl(data)
    text = _xml_text(data)
    if not text.lstrip().startswith("<"):
        raise SongError("This file type is not supported. Use MusicXML (.mxl, .musicxml) or MIDI (.mid).")
    return parse_musicxml(text, title), text


def _title_from(filename: str) -> str:
    stem = Path(filename or "song").stem
    return re.sub(r"[_\s]+", " ", stem).strip(" -") or "Song"


def _read_mxl(data: bytes) -> bytes:
    """The MusicXML file inside an .mxl (zip) file, with limits against zip bombs."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise SongError("This file is a damaged zip file.") from None
    with archive:
        names = archive.namelist()
        if len(names) > 500:
            raise SongError("This .mxl file holds too many files.")
        if any(name.lower().endswith(".mscx") for name in names):
            raise SongError("This is a MuseScore file (.mscz). On musescore.com select Download > MusicXML, "
                            "or in MuseScore Studio select File > Export > MusicXML.")
        target = None
        if "META-INF/container.xml" in names:
            match = re.search(rb'full-path="([^"]+)"', _read_member(archive, "META-INF/container.xml", 1 << 20))
            target = match.group(1).decode("utf-8", "replace") if match else None
        if target not in names:
            target = next((n for n in names if not n.startswith("META-INF/")
                           and n.lower().endswith((".xml", ".musicxml"))), None)
        if target is None:
            raise SongError("No MusicXML file was found inside this .mxl file.")
        return _read_member(archive, target, MAX_XML_BYTES)


def _read_member(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    try:
        with archive.open(name) as member:
            data = member.read(limit + 1)
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError):
        raise SongError("This .mxl file cannot be unpacked.") from None
    if len(data) > limit:
        raise SongError("The MusicXML inside this .mxl file is too large.")
    return data


def _xml_text(data: bytes) -> str:
    """XML bytes as text, in the encoding that the file names. The declaration then says UTF-8."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        codec = "utf-16"
    else:
        match = re.search(rb'encoding=["\']([A-Za-z0-9._-]+)["\']', data[:200])
        codec = match.group(1).decode() if match else "utf-8"
        codec = "utf-8-sig" if codec.lower() in ("utf-8", "utf8") else codec
    try:
        text = data.decode(codec)
    except (LookupError, UnicodeDecodeError):
        raise SongError("The text of this file cannot be read (unknown encoding).") from None
    text = text.lstrip("﻿")
    return re.sub(r'(<\?xml[^>]*?encoding=)["\'][^"\']*["\']', r'\1"UTF-8"', text, count=1)


# ---------------------------------------------------------------- MusicXML

@dataclass
class _Raw:
    mi: int                # measure index
    off: Fraction          # start inside the measure
    dur: Fraction
    midi: int
    hand: str
    staff: int
    tie_start: bool
    tie_stop: bool
    finger: int | None


def parse_musicxml(text: str, fallback_title: str = "Song") -> Song:
    if "<!ENTITY" in text:
        raise SongError("This MusicXML file declares XML entities, which the app does not read. Export it again.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as err:
        raise SongError(f"This file is not valid MusicXML ({err}).") from None
    for element in root.iter():
        if isinstance(element.tag, str) and "}" in element.tag:
            element.tag = element.tag.split("}", 1)[1]
    if root.tag == "score-timewise":
        raise SongError("This MusicXML file is 'timewise'. Open it in MuseScore Studio and export it again.")
    if root.tag != "score-partwise":
        raise SongError("This XML file is not MusicXML sheet music.")

    warnings: list[str] = []
    title = _clean(root.findtext("work/work-title")) or _clean(root.findtext("movement-title")) or fallback_title
    composer = next((_clean(c.text) for c in root.findall("identification/creator")
                     if c.get("type") == "composer" and _clean(c.text)), "")
    names = {part.get("id"): _clean(part.findtext("part-name")) for part in root.findall("part-list/score-part")}
    parts = root.findall("part")
    if not parts:
        raise SongError("This MusicXML file has no music in it.")
    infos, base = [], 0
    for part in parts:
        staves = max((n for s in part.iter("staves") if (n := _int_or_none(s.text)) is not None), default=1)
        clef = next((_clean(c.findtext("sign")).upper() for c in part.iter("clef")), "G")
        infos.append({"name": names.get(part.get("id")) or "", "staves": staves, "base": base, "clef": clef})
        base += staves
    hands = _choose_hands(infos, warnings)

    raws: list[_Raw] = []
    metas = []
    for index, part in enumerate(parts):
        part_raws, part_metas = _read_part(part, index, infos[index]["base"], hands)
        raws += part_raws
        metas.append(part_metas)
    main = min(part for part, _ in hands)            # the checked part gives labels and time signatures
    measures = _measures([metas[main]] + [m for i, m in enumerate(metas) if i != main])
    notes = _merge_ties(raws, [m.t for m in measures])
    if not notes:
        raise SongError("No piano notes were found in this file.")
    if (root.find(".//barline/repeat") is not None or root.find(".//barline/ending") is not None
            or any(s.get(k) for s in root.iter("sound") for k in ("dacapo", "dalsegno", "tocoda", "fine"))):
        warnings.append("This song has repeat signs. Practice and Listen play each measure once, in printed order.")
    key = 0
    for fifths in root.iter("fifths"):
        value = _int_or_none(fifths.text)
        if value is not None and -7 <= value <= 7:
            key = value
            break
    return Song(title, composer, "musicxml", measures, notes, _tempo(root), key, warnings)


_ATTRIBUTE_ORDER = ["divisions", "key", "time", "staves", "part-symbol", "instruments", "clef", "staff-details",
                    "transpose", "directive", "measure-style"]


def _parse_for_edit(text: str) -> ET.Element:
    if "<!ENTITY" in text:
        raise SongError("This MusicXML file declares XML entities, which the app does not read. Export it again.")
    try:
        root = ET.fromstring(text)
    except ET.ParseError as err:
        raise SongError(f"This file is not valid MusicXML ({err}).") from None
    for element in root.iter():
        if isinstance(element.tag, str) and "}" in element.tag:
            element.tag = element.tag.split("}", 1)[1]
    return root


def _serialize(root: ET.Element) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode")


def drop_text_directions(text: str) -> str:
    """Remove directions that are only text. Without OCR, Audiveris misreads printed labels
    (a Song Book's "S01" becomes "501"), and numbers above notes look like finger numbers.
    Dynamics, hairpins, tempo marks and <sound> stay."""
    root = _parse_for_edit(text)
    for measure in root.iter("measure"):
        for direction in measure.findall("direction"):
            kinds = {child.tag for kind in direction.findall("direction-type") for child in kind}
            if kinds and kinds <= {"words"} and direction.find("sound") is None:
                measure.remove(direction)
    return _serialize(root)


def drop_source_paths(text: str) -> str:
    """Remove the path of the scanned file that Audiveris writes into the MusicXML: it names the user's folders."""
    root = _parse_for_edit(text)
    for identification in root.findall("identification"):
        for source in identification.findall("source"):
            identification.remove(source)
        for miscellaneous in identification.findall("miscellaneous"):
            for field in miscellaneous.findall("miscellaneous-field"):
                if field.get("name") == "source-file":
                    miscellaneous.remove(field)
            if not len(miscellaneous):
                identification.remove(miscellaneous)
    return _serialize(root)


def trim_measures(text: str, first: int, last: int) -> str:
    """Keep measures first..last (1-based, in file order) of every part, e.g. one song of a page with two.

    The first kept measure gets the attributes (divisions, key, time, clefs) that were in effect there.
    """
    root = _parse_for_edit(text)
    for part in root.iter("part"):
        measures = part.findall("measure")
        if not 1 <= first <= last <= len(measures):
            raise SongError(f"Measures {first}-{last} do not exist: this music has {len(measures)} measures.")
        in_effect: dict[tuple[str, str | None], ET.Element] = {}
        for measure in measures[:first - 1]:
            for attributes in measure.findall("attributes"):
                for child in attributes:
                    in_effect[(child.tag, child.get("number"))] = child
        for measure in measures[:first - 1] + measures[last:]:
            part.remove(measure)
        kept = measures[first - 1]
        attributes = kept.find("attributes")
        if attributes is None:
            attributes = ET.Element("attributes")
            kept.insert(0, attributes)
        present = {(child.tag, child.get("number")) for child in attributes}
        children = list(attributes) + [copy.deepcopy(e) for key, e in in_effect.items() if key not in present]
        rank = {tag: i for i, tag in enumerate(_ATTRIBUTE_ORDER)}
        for child in list(attributes):
            attributes.remove(child)
        for child in sorted(children, key=lambda c: rank.get(c.tag, len(rank))):   # MusicXML wants this order
            attributes.append(child)
    return _serialize(root)


def _choose_hands(infos: list[dict], warnings: list[str]) -> dict[tuple[int, int], str]:
    """(part index, staff number) -> "R" or "L"."""
    piano = [i for i, info in enumerate(infos) if info["staves"] >= 2]
    if piano:
        named = [i for i in piano if re.search(r"piano|keyboard|klavier|pno", infos[i]["name"], re.I)]
        chosen = (named or piano)[0]
        others = [info["name"] or f"part {i + 1}" for i, info in enumerate(infos) if i != chosen]
        if others:
            warnings.append(f"Only the piano part is checked. Not checked: {', '.join(others)}.")
        return {(chosen, s): ("R" if s == 1 else "L") for s in range(1, infos[chosen]["staves"] + 1)}
    if len(infos) == 1:
        hand = "L" if infos[0]["clef"] == "F" else "R"
        warnings.append(f"This song has one staff, so all notes are for the {'left' if hand == 'L' else 'right'} hand.")
        return {(0, 1): hand}
    first, second = (infos[i]["name"] or f"part {i + 1}" for i in (0, 1))
    warnings.append(f'Hands guessed: "{first}" is the right hand, "{second}" is the left hand.'
                    + (" Other parts are not checked." if len(infos) > 2 else ""))
    return {(0, 1): "R", (1, 1): "L"}


def _read_part(part, index: int, base: int, hands: dict) -> tuple[list[_Raw], list[tuple]]:
    """Notes of one part (times inside their measures), and per measure: (label, filled length, time, nominal length)."""
    divisions, time = Fraction(1), (4, 4)
    raws: list[_Raw] = []
    metas = []
    for mi, measure in enumerate(part.findall("measure")):
        if mi >= MAX_MEASURES:
            raise SongError("This song is too long.")
        pos = last = filled = Fraction(0)
        for element in measure:
            tag = element.tag
            if tag == "attributes":
                if element.findtext("divisions"):
                    divisions = _fraction(element.findtext("divisions"), positive=True)
                beats, beat_type = element.findtext("time/beats"), _int_or_none(element.findtext("time/beat-type"))
                if beats and beat_type is not None and beat_type > 0:
                    total = sum(int(b) for b in re.findall(r"\d+", beats))
                    if total > 0:
                        time = (total, beat_type)
            elif tag in ("backup", "forward"):
                step = _fraction(element.findtext("duration"), positive=False) / divisions
                pos = max(Fraction(0), pos - step) if tag == "backup" else pos + step
                filled = max(filled, pos)
            elif tag == "note":
                if element.find("grace") is not None or element.find("cue") is not None:
                    continue
                dur = _fraction(element.findtext("duration"), positive=False) / divisions
                if element.find("chord") is not None:
                    onset = last
                else:
                    onset = last = pos
                    pos += dur
                    filled = max(filled, pos)
                staff = _int(element.findtext("staff"), 1)
                hand = hands.get((index, staff))
                pitch = element.find("pitch")
                if pitch is None or element.find("rest") is not None or hand is None or dur <= 0:
                    continue
                midi = _pitch_midi(pitch)
                if midi is None:
                    continue
                ties = ({t.get("type") for t in element.findall("tie")}
                        | {t.get("type") for t in element.findall("notations/tied")})
                raws.append(_Raw(mi, onset, dur, midi, hand, base + staff - 1,
                                 "start" in ties, "stop" in ties, _finger(element)))
        label = _clean(measure.get("number")) or str(mi + 1)
        metas.append((label, filled, f"{time[0]}/{time[1]}", Fraction(4 * time[0], time[1])))
    return raws, metas


def _measures(metas: list[list[tuple]]) -> list[Measure]:
    """One list of measures for all parts. A measure is as long as its fullest part (a pickup is shorter)."""
    count = max(len(m) for m in metas)
    measures, t = [], Fraction(0)
    for mi in range(count):
        rows = [m[mi] for m in metas if mi < len(m)]
        filled = max(row[1] for row in rows)
        label, _, time, nominal = rows[0]
        length = filled if filled > 0 else nominal
        measures.append(Measure(label, t, length, time))
        t += length
    return measures


def _merge_ties(raws: list[_Raw], starts: list[Fraction]) -> list[SongNote]:
    """Tied notes become one long note: the key is played once and held."""
    notes: list[SongNote] = []
    open_ties: dict[tuple[int, int], SongNote] = {}
    for raw in sorted(raws, key=lambda r: (starts[r.mi] + r.off, r.midi)):
        t = starts[raw.mi] + raw.off
        key = (raw.staff, raw.midi)
        held = open_ties.get(key)
        if raw.tie_stop and held is not None and abs(held.end - t) <= Fraction(1, 64):
            held.dur = t + raw.dur - held.t
            if not raw.tie_start:
                del open_ties[key]
            continue
        note = SongNote(t, raw.dur, raw.midi, raw.hand, raw.staff, raw.finger)
        notes.append(note)
        if raw.tie_start:
            open_ties[key] = note
        else:
            open_ties.pop(key, None)
    return notes


def _tempo(root) -> int:
    """Quarter notes per minute from the first tempo mark, else DEFAULT_TEMPO."""
    for sound in root.iter("sound"):
        try:
            value = float(sound.get("tempo") or "")
        except ValueError:
            continue
        if 10 <= value <= 400:
            return round(value)
    units = {"whole": 4, "half": 2, "quarter": 1, "eighth": 0.5, "16th": 0.25}
    for metronome in root.iter("metronome"):
        try:
            per_minute = float(metronome.findtext("per-minute") or "")
        except ValueError:
            continue
        factor = units.get(_clean(metronome.findtext("beat-unit")), 1)
        factor *= 1.5 if metronome.find("beat-unit-dot") is not None else 1
        if 10 <= per_minute * factor <= 400:
            return round(per_minute * factor)
    return DEFAULT_TEMPO


def _pitch_midi(pitch) -> int | None:
    step = _clean(pitch.findtext("step")).upper()
    try:
        alter = round(float(pitch.findtext("alter") or 0))
        octave = int(pitch.findtext("octave") or "")
    except ValueError:
        return None
    if step not in _NATURAL:
        return None
    midi = (octave + 1) * 12 + _NATURAL[step] + alter
    return midi if 0 <= midi <= 127 else None


def _finger(note) -> int | None:
    for fingering in note.iterfind("notations/technical/fingering"):
        match = re.search(r"[1-5]", fingering.text or "")
        if match:
            return int(match.group())
    return None


def _fraction(text: str | None, positive: bool) -> Fraction:
    try:
        value = Fraction((text or "0").strip())
    except (ValueError, ZeroDivisionError):
        raise SongError(f"This MusicXML file has a bad number: {text!r}.") from None
    if value < 0 or (positive and value == 0):
        raise SongError(f"This MusicXML file has a bad number: {text!r}.")
    return value


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def _int_or_none(text: str | None) -> int | None:
    text = (text or "").strip()
    return int(text) if re.fullmatch(r"-?\d+", text) else None


def _int(text: str | None, default: int) -> int:
    value = _int_or_none(text)
    return default if value is None else value


# ---------------------------------------------------------------- MIDI

def parse_midi(data: bytes, title: str = "Song", split: int = 60) -> Song:
    """Standard MIDI file (format 0 or 1) -> song. Times are rounded to GRID; drums are left out."""
    header, pos = _chunk(data, 0)
    if header is None or header[0] != b"MThd" or len(header[1]) < 6:
        raise SongError("This is not a MIDI file.")
    _, _, division = struct.unpack(">HHH", header[1][:6])
    if division & 0x8000 or division == 0:
        raise SongError("This MIDI file counts time in video frames, not beats. Export it again from a music app.")
    tracks, budget = [], [MAX_MIDI_EVENTS]
    while len(tracks) < 256:
        chunk, pos = _chunk(data, pos)
        if chunk is None:
            break
        if chunk[0] == b"MTrk":
            tracks.append(_read_track(chunk[1], budget))
    if not tracks:
        raise SongError("This MIDI file has no tracks.")

    warnings: list[str] = []
    sources: dict[tuple[int, int], list[tuple[int, int, int]]] = {}
    programs: dict[tuple[int, int], int] = {}
    for ti, track in enumerate(tracks):
        for ch, program in track["programs"].items():
            programs[(ti, ch)] = program
        for on, off, ch, midi in track["notes"]:
            if ch != 9:                                       # channel 10 is drums
                sources.setdefault((ti, ch), []).append((on, off, midi))
    if not sources:
        raise SongError("This MIDI file has no notes (drums are left out).")
    pianos = [s for s in sources if programs.get(s, 0) <= 7]  # General MIDI programs 1-8 are pianos
    if pianos and len(pianos) < len(sources):
        warnings.append(f"Only the piano tracks are used; {len(sources) - len(pianos)} other instrument tracks are left out.")
        sources = {s: sources[s] for s in pianos}
    elif not pianos:
        warnings.append("This MIDI file has no piano track, so all instruments are used. "
                        "A piano arrangement gives better sheet music.")
    hand_of = _midi_hands(sources, [t["name"] for t in tracks], split, warnings)

    beats = {source: [(Fraction(on, division), Fraction(max(on, off), division), midi) for on, off, midi in items]
             for source, items in sources.items()}
    starts = [start for items in beats.values() for start, _, _ in items]
    exact = 2 * sum(1 for start in starts if start == _snap(start)) >= len(starts)   # made by a program, not played
    found = {source: _grace_notes(items) if exact else (set(), {}) for source, items in beats.items()}
    if sum(len(graces) for graces, _ in found.values()) == len(starts):     # all notes: the rule does not fit
        found = {source: (set(), {}) for source in beats}
    onsets, notes, left_out = [], [], 0
    for source, items in beats.items():
        graces, late_to_beat = found[source]
        left_out += len(graces)
        for start, end, midi in items:
            if (start, end, midi) in graces:
                continue
            start = late_to_beat.get(start, start)
            onsets.append(start)
            t = _snap(start)
            dur = max(_snap(end) - t, GRID)
            hand = hand_of(source, midi)
            notes.append(SongNote(t, dur, midi, hand, 0 if hand == "R" else 1))
    notes = _tidy(notes)
    _rhythm_warnings(onsets, warnings)
    if left_out:
        plural = "s" if left_out > 1 else ""
        warnings.append(f"The song leaves out {left_out} grace note{plural} "
                        f"(small ornament note{plural} before the main note).")
    sigs = sorted(sig for track in tracks for sig in track["sigs"])
    measures = _midi_measures(sigs, division, max(n.end for n in notes))
    tempos = sorted(tempo for track in tracks for tempo in track["tempos"])
    bpm = round(60_000_000 / tempos[0][1]) if tempos and tempos[0][1] > 0 else 120   # 120: the MIDI default
    # The key at the first note. No key event there means C major (LilyPond writes none for it); no key
    # events at all mean the file does not say, so guess. The sheet music has one key for the whole song.
    keys = sorted(key for track in tracks for key in track["keys"] if -7 <= key[1] <= 7)
    first_on = min(item[0] for items in sources.values() for item in items)
    at_start = [fifths for tick, fifths in keys if tick <= first_on]
    fifths = at_start[-1] if at_start else 0 if keys else _guess_key(notes)
    changes = [tick for tick, other in keys if tick > first_on and other != fifths]
    if changes:
        measure = bisect.bisect_right([m.t for m in measures], Fraction(changes[0], division))
        warnings.append(f"The key changes in measure {measure}. The sheet music keeps the first key "
                        "and shows the other notes with accidentals.")
    return Song(title, "", "midi", measures, notes, max(20, min(300, bpm)), fifths, warnings)


def _chunk(data: bytes, pos: int):
    if pos + 8 > len(data):
        return None, pos
    length = int.from_bytes(data[pos + 4:pos + 8], "big")
    return (data[pos:pos + 4], data[pos + 8:pos + 8 + length]), pos + 8 + length


def _vlq(buf: bytes, i: int) -> tuple[int, int]:
    """MIDI variable-length number: 7 bits per byte, at most 4 bytes."""
    value = 0
    for _ in range(4):
        if i >= len(buf):
            raise SongError("This MIDI file is cut off.")
        byte = buf[i]
        i += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, i
    raise SongError("This MIDI file is damaged (bad number).")


def _read_track(buf: bytes, budget: list[int]) -> dict:
    """Notes (on tick, off tick, channel, key), programs, tempos, time and key signatures of one track."""
    track: dict = {"name": "", "notes": [], "programs": {}, "tempos": [], "sigs": [], "keys": []}
    sounding: dict[tuple[int, int], list[int]] = {}
    i = tick = status = 0
    while i < len(buf):
        delta, i = _vlq(buf, i)
        tick += delta
        if i >= len(buf):
            break
        byte = buf[i]
        if byte == 0xFF:                                      # meta event
            if i + 1 >= len(buf):
                break
            kind = buf[i + 1]
            length, j = _vlq(buf, i + 2)
            body, i, status = buf[j:j + length], j + length, 0
            if kind == 0x2F:
                break
            if kind == 0x51 and length == 3:
                track["tempos"].append((tick, int.from_bytes(body, "big")))
            elif kind == 0x58 and length >= 2:
                track["sigs"].append((tick, body[0], body[1]))
            elif kind == 0x59 and length >= 1:
                track["keys"].append((tick, int.from_bytes(body[:1], "big", signed=True)))
            elif kind == 0x03 and not track["name"]:
                track["name"] = body.decode("latin-1").strip()
            continue
        if byte in (0xF0, 0xF7):                              # system exclusive
            length, j = _vlq(buf, i + 1)
            i, status = j + length, 0
            continue
        if byte & 0x80:
            status = byte
            i += 1
        elif not status:
            raise SongError("This MIDI file is damaged (data without a status byte).")
        kind, ch = status & 0xF0, status & 0x0F
        if kind == 0xF0:
            raise SongError("This MIDI file is damaged (unexpected system message).")
        size = 1 if kind in (0xC0, 0xD0) else 2
        message = buf[i:i + size]
        i += size
        if len(message) < size:
            break
        budget[0] -= 1
        if budget[0] < 0:
            raise SongError("This MIDI file has too many events.")
        if kind == 0x90 and message[1] > 0:
            sounding.setdefault((ch, message[0]), []).append(tick)
        elif kind in (0x80, 0x90):
            starts = sounding.get((ch, message[0]))
            if starts:
                track["notes"].append((starts.pop(0), tick, ch, message[0]))
        elif kind == 0xC0:
            track["programs"].setdefault(ch, message[0])
    for (ch, key), starts in sounding.items():                # notes without a note-off end with the track
        track["notes"].extend((start, tick, ch, key) for start in starts)
    return track


def _midi_hands(sources: dict, track_names: list[str], split: int, warnings: list[str]):
    """Which hand plays a note: from track names, else from two tracks (higher = right), else split by pitch."""
    by_name = {}
    for source in sources:
        name = track_names[source[0]].lower()
        if re.search(r"\b(right|rh|treble)\b", name):
            by_name[source] = "R"
        elif re.search(r"\b(left|lh|bass)\b", name):
            by_name[source] = "L"
    if {"R", "L"} <= set(by_name.values()):
        return lambda source, midi: by_name.get(source) or ("R" if midi >= split else "L")
    if len(sources) == 2:
        (first, a), (second, b) = sources.items()
        mean = lambda notes: sum(n[2] for n in notes) / len(notes)  # noqa: E731
        right = first if mean(a) >= mean(b) else second
        return lambda source, _midi: "R" if source == right else "L"
    warnings.append(f"This MIDI file does not say which hand plays which notes. "
                    f"Notes from {midi_to_name(split)} up are for the right hand.")
    return lambda _source, midi: "R" if midi >= split else "L"


def _grace_notes(items: list[tuple[Fraction, Fraction, int]]) -> tuple[set, dict[Fraction, Fraction]]:
    """Grace notes in the notes of one track of a file made by a program (LilyPond): shorter than a 16th, and
    starting off the 1/24-beat grid (played before the beat), or followed by a main note that starts off that
    grid (grace played on the beat, main note late). Returns them, and late start -> beat for those main notes."""
    late = {start for start, _, _ in items if (start * 24).denominator != 1}
    graces = {item for item in items if item[1] - item[0] < GRID and (item[0] in late or item[1] in late)}
    return graces, {end: start for start, end, _ in graces if end in late}


def _snap(t: Fraction) -> Fraction:
    return round(t / GRID) * GRID


def _tidy(notes: list[SongNote]) -> list[SongNote]:
    """Drop doubled notes, and end a note where the same key of the same hand starts again."""
    unique: dict[tuple, SongNote] = {}
    for note in notes:
        key = (note.hand, note.midi, note.t)
        if key not in unique or note.dur > unique[key].dur:
            unique[key] = note
    ordered = sorted(unique.values(), key=lambda n: (n.t, n.midi))
    last: dict[tuple[str, int], SongNote] = {}
    for note in ordered:
        before = last.get((note.hand, note.midi))
        if before and before.end > note.t:
            before.dur = note.t - before.t
        last[(note.hand, note.midi)] = note
    return ordered


def _rhythm_warnings(onsets: list[Fraction], warnings: list[str]) -> None:
    off_grid = statistics.fmean(abs(t - _snap(t)) for t in onsets)           # beats; 0 for exported files
    off_triplets = statistics.fmean(abs(t - Fraction(round(t * 3), 3)) for t in onsets)
    if off_grid > 0.03 and off_triplets < off_grid / 2:
        warnings.append("This song seems to use triplets. The sheet music shows them rounded to 16th notes.")
    elif off_grid > 0.03:
        warnings.append("The notes are not on an exact beat grid (maybe a live recording). "
                        "The sheet music is rounded to 16th notes, so it can look odd.")


def _midi_measures(sigs: list[tuple[int, int, int]], division: int, end: Fraction) -> list[Measure]:
    changes = [(Fraction(tick, division), nn, 2 ** dd) for tick, nn, dd in sigs if nn > 0 and dd <= 6]
    measures, t, beats, beat_type = [], Fraction(0), 4, 4
    while t < end or not measures:
        for at, nn, dd in changes:
            if at <= t:
                beats, beat_type = nn, dd
        length = Fraction(4 * beats, beat_type)
        measures.append(Measure(str(len(measures) + 1), t, length, f"{beats}/{beat_type}"))
        t += length
        if len(measures) > MAX_MEASURES:
            raise SongError("This MIDI file is too long.")
    return measures


def _key_alters(fifths: int) -> dict[str, int]:
    alters = dict.fromkeys(_LETTERS, 0)
    for letter in ("FCGDAEB"[:fifths] if fifths > 0 else ""):
        alters[letter] = 1
    for letter in ("BEADGCF"[:-fifths] if fifths < 0 else ""):
        alters[letter] = -1
    return alters


def _guess_key(notes: list[SongNote]) -> int:
    """Key signature with the fewest notes outside its scale (weighted by length).

    Each sharp or flat costs a little, so one passing B-flat does not turn C major into F major.
    """
    weight = [0.0] * 12
    for note in notes:
        weight[note.midi % 12] += float(note.dur)
    per_accidental = 0.02 * sum(weight)

    def cost(fifths: int) -> float:
        alters = _key_alters(fifths)
        scale = {(_NATURAL[letter] + alters[letter]) % 12 for letter in _LETTERS}
        return sum(w for pc, w in enumerate(weight) if pc not in scale) + per_accidental * abs(fifths)
    return min(range(-6, 7), key=lambda f: (round(cost(f), 6), abs(f)))


_USUAL_IN_C = {1: "sharp", 3: "flat", 6: "sharp", 8: "sharp", 10: "flat"}   # C#, Eb, F#, G#, Bb


def spell(midi: int, fifths: int, prefer: str | None = None) -> tuple[str, int, int]:
    """(step, alter, octave) in a key, e.g. 70 in F major -> ("B", -1, 4).

    Notes of the key keep its spelling; other white keys are naturals. Another black key is a sharp
    or a flat as `prefer` says (from the melody), else as the key says: sharps in sharp keys,
    flats in flat keys, and in C major the usual C#, Eb, F#, G#, Bb.
    """
    alters, pc = _key_alters(fifths), midi % 12
    for letter in _LETTERS:
        if (_NATURAL[letter] + alters[letter]) % 12 == pc:
            return _with_octave(midi, letter, alters[letter])
    for letter in _LETTERS:
        if _NATURAL[letter] == pc:
            return _with_octave(midi, letter, 0)
    if prefer not in ("sharp", "flat"):
        prefer = "sharp" if fifths > 0 else "flat" if fifths < 0 else _USUAL_IN_C[pc]
    below = next(letter for letter in _LETTERS if _NATURAL[letter] == (pc - 1) % 12)
    above = next(letter for letter in _LETTERS if _NATURAL[letter] == (pc + 1) % 12)
    return _with_octave(midi, below, 1) if prefer == "sharp" else _with_octave(midi, above, -1)


def _spelling_hints(chords) -> dict[tuple[Fraction, int], str]:
    """A note followed by the key a half step up is written as a sharp (F#-G); a half step down, a flat (Bb-A)."""
    hints = {}
    for (start, _, keys), (_, _, following) in zip(chords, chords[1:]):
        for midi in keys:
            if midi + 1 in following:
                hints[(start, midi)] = "sharp"
            elif midi - 1 in following:
                hints[(start, midi)] = "flat"
    return hints


def _with_octave(midi: int, letter: str, alter: int) -> tuple[str, int, int]:
    return letter, alter, (midi - _NATURAL[letter] - alter) // 12 - 1


# ---------------------------------------------------------------- sheet music for MIDI songs

_DIVISIONS = 8   # per quarter note, so a 32nd note is 1
# (length in quarters, type, dots, the grid a note of this length must start on)
_VALUES = [(Fraction(4), "whole", 0, Fraction(4)), (Fraction(3), "half", 1, Fraction(1)),
           (Fraction(2), "half", 0, Fraction(1)), (Fraction(3, 2), "quarter", 1, Fraction(1, 2)),
           (Fraction(1), "quarter", 0, Fraction(1, 2)), (Fraction(3, 4), "eighth", 1, Fraction(1, 4)),
           (Fraction(1, 2), "eighth", 0, Fraction(1, 4)), (Fraction(3, 8), "16th", 1, Fraction(1, 8)),
           (Fraction(1, 4), "16th", 0, Fraction(1, 8)), (Fraction(1, 8), "32nd", 0, Fraction(1, 8))]


def to_musicxml(song: Song) -> str:
    """Grand-staff MusicXML for a song: one voice per hand, ties over bar lines."""
    voices = {hand: _display_voices([n for n in song.notes if n.hand == hand]) for hand in "RL"}
    hints = {hand: _spelling_hints([(start, None, sorted({n.midi for n in group}))
                                    for start, group in _onset_groups([n for n in song.notes if n.hand == hand])])
             for hand in "RL"}
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<score-partwise version="4.0">',
           f"<work><work-title>{escape(song.title)}</work-title></work>",
           "<identification>" + (f'<creator type="composer">{escape(song.composer)}</creator>' if song.composer else "")
           + "<encoding><software>piano-coach</software></encoding></identification>",
           '<part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list>', '<part id="P1">']
    clefs = {staff: _clefs([n for n in song.notes if n.hand == hand], song.measures, song.key_fifths, default)
             for staff, hand, default in ((1, "R", "G"), (2, "L", "F"))}
    time = None
    for mi, measure in enumerate(song.measures):
        out.append(f"<measure number={quoteattr(measure.label)}>")
        attributes = []
        if mi == 0:
            attributes.append(f"<divisions>{_DIVISIONS}</divisions><key><fifths>{song.key_fifths}</fifths></key>")
        if measure.time != time:
            beats, beat_type = measure.time.split("/")
            attributes.append(f"<time><beats>{beats}</beats><beat-type>{beat_type}</beat-type></time>")
        if mi == 0:
            attributes.append("<staves>2</staves>")
        attributes += [f'<clef number="{staff}">{_CLEFS[signs[mi]][0]}</clef>' for staff, signs in clefs.items()
                       if mi == 0 or signs[mi] != signs[mi - 1]]
        if attributes:
            out.append("<attributes>" + "".join(attributes) + "</attributes>")
        if mi == 0:
            out.append('<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit>'
                       f"<per-minute>{song.tempo}</per-minute></metronome></direction-type>"
                       f'<sound tempo="{song.tempo}"/></direction>')
        time = measure.time
        start, end = measure.t, measure.t + measure.length
        for k, (staff, hand, index, number) in enumerate(((1, "R", 0, 1), (1, "R", 1, 2), (2, "L", 0, 5), (2, "L", 1, 6))):
            chords = voices[hand][index]
            if index and not any(a < end and b > start for a, b, _ in chords):
                continue                                   # a second voice only where it has notes
            if k:
                out.append(f"<backup><duration>{_units(measure.length)}</duration></backup>")
            out += _voice_xml(chords, hints[hand], measure, staff=staff, voice=number, fifths=song.key_fifths)
        out.append("</measure>")
    out += ["</part>", "</score-partwise>", ""]
    return "\n".join(out)


# Clef -> (MusicXML, lowest and highest staff line in diatonic steps from C0: treble E4-F5, bass G2-A3).
_CLEFS = {"G": ("<sign>G</sign><line>2</line>", 30, 38), "F": ("<sign>F</sign><line>4</line>", 18, 26)}


CLEF_CHANGE = 8   # a clef change is as hard to read as this many ledger lines


def _clefs(notes: list[SongNote], measures: list[Measure], fifths: int, default: str) -> list[str]:
    """A clef for each measure of one staff: the fewest ledger lines, where each clef change counts as
    CLEF_CHANGE ledger lines. The cheapest path is found measure by measure (Viterbi). Ties keep the clef,
    and at the end prefer the default clef."""
    starts = [m.t for m in measures]
    cost = [dict.fromkeys(_CLEFS, 0) for _ in measures]
    for note in notes:
        step, _, octave = spell(note.midi, fifths)
        position = octave * 7 + _LETTERS.index(step)
        row = cost[max(0, bisect.bisect_right(starts, note.t) - 1)]
        for sign, (_, bottom, top) in _CLEFS.items():
            row[sign] += max(0, (position - top) // 2) + max(0, (bottom - position) // 2)
    total, links = dict(cost[0]), []
    for row in cost[1:]:
        came = {sign: min(_CLEFS, key=lambda b, s=sign: (total[b] + CLEF_CHANGE * (b != s), b != s)) for sign in _CLEFS}
        total = {sign: total[came[sign]] + CLEF_CHANGE * (came[sign] != sign) + row[sign] for sign in _CLEFS}
        links.append(came)
    path = [min(_CLEFS, key=lambda s: (total[s], s != default))]
    for came in reversed(links):
        path.append(came[path[-1]])
    return path[::-1]


def _onset_groups(notes: list[SongNote]) -> list[tuple[Fraction, list[SongNote]]]:
    """(start, notes that start there), in time order."""
    by_start: dict[Fraction, list[SongNote]] = {}
    for note in notes:
        by_start.setdefault(note.t, []).append(note)
    return sorted(by_start.items(), key=lambda item: item[0])


def _display_voices(notes: list[SongNote]) -> list[list[tuple[Fraction, Fraction, list[int]]]]:
    """The chords of one hand in two voices. Notes that start together form a chord, shown until the next chord
    starts. Notes held past that start go to the other voice, so the sheet music shows how long they sound."""
    groups = _onset_groups(notes)
    voices: list[list[list]] = [[], []]
    for i, (start, group) in enumerate(groups):
        following = groups[i + 1][0] if i + 1 < len(groups) else None
        held, moving = [], []
        for note in group:
            (held if following is not None and note.end > following else moving).append(note)
        for part in sorted((p for p in (held, moving) if p), key=lambda p: -max(n.midi for n in p)):  # top: voice 1
            open_voices = [v for v in voices if not v or v[-1][0] < start]     # one chord per voice and start
            free = [v for v in open_voices if not v or v[-1][1] <= start]
            voice = free[0] if free else min(open_voices, key=lambda v: v[-1][1])
            if voice and voice[-1][1] > start:
                voice[-1][1] = start                       # no voice is free: the chord before is cut short
            voice.append([start, max(n.end for n in part), sorted({n.midi for n in part})])
    return [[(a, b, keys) for a, b, keys in voice] for voice in voices]


def _voice_xml(chords, hints, measure: Measure, staff: int, voice: int, fifths: int) -> list[str]:
    start, end = measure.t, measure.t + measure.length
    inside = [(first, max(first, start), min(last, end), keys, first < start, last > end)
              for first, last, keys in chords if first < end and last > start]
    if not inside:
        return [f'<note><rest measure="yes"/><duration>{_units(measure.length)}</duration>'
                f"<voice>{voice}</voice><staff>{staff}</staff></note>"]
    xml, pos = [], start
    for first, a, b, keys, tied_in, tied_out in inside:
        if a > pos:
            xml += [_rest(value, kind, dots, voice, staff) for _, value, kind, dots in _pieces(pos - start, a - pos)]
        pieces = _pieces(a - start, b - a)
        for k, (_, value, kind, dots) in enumerate(pieces):
            stop, begin = tied_in or k > 0, tied_out or k < len(pieces) - 1
            for j, midi in enumerate(keys):
                spelling = spell(midi, fifths, hints.get((first, midi)))
                xml.append(_note(spelling, value, kind, dots, voice, staff, j > 0, stop, begin))
        pos = b
    if pos < end:
        xml += [_rest(value, kind, dots, voice, staff) for _, value, kind, dots in _pieces(pos - start, end - pos)]
    return xml


def _pieces(pos: Fraction, length: Fraction) -> list[tuple[Fraction, Fraction, str, int]]:
    """Split a length that starts at pos (inside the measure) into written note values."""
    out = []
    while length > 0:
        value, kind, dots = length, "32nd", 0                # only for lengths off the 32nd grid
        for candidate, candidate_kind, candidate_dots, grid in _VALUES:
            if candidate <= length and pos % grid == 0:
                value, kind, dots = candidate, candidate_kind, candidate_dots
                break
        out.append((pos, value, kind, dots))
        pos += value
        length -= value
    return out


def _units(length: Fraction) -> int:
    return max(1, round(length * _DIVISIONS))


def _note(spelling, value, kind, dots, voice, staff, chord, tie_stop, tie_start) -> str:
    step, alter, octave = spelling
    ties = ('<tie type="stop"/>' if tie_stop else "") + ('<tie type="start"/>' if tie_start else "")
    tied = ('<tied type="stop"/>' if tie_stop else "") + ('<tied type="start"/>' if tie_start else "")
    return ("<note>" + ("<chord/>" if chord else "")
            + f"<pitch><step>{step}</step>" + (f"<alter>{alter}</alter>" if alter else "") + f"<octave>{octave}</octave></pitch>"
            + f"<duration>{_units(value)}</duration>{ties}<voice>{voice}</voice><type>{kind}</type>" + "<dot/>" * dots
            + f"<staff>{staff}</staff>" + (f"<notations>{tied}</notations>" if tied else "") + "</note>")


def _rest(value, kind, dots, voice, staff) -> str:
    return (f"<note><rest/><duration>{_units(value)}</duration><voice>{voice}</voice><type>{kind}</type>"
            + "<dot/>" * dots + f"<staff>{staff}</staff></note>")


# ---------------------------------------------------------------- PDF: optical music recognition

def pdf_to_musicxml(pdf: Path, pages: str) -> list[bytes]:
    """Read sheet music from pages of a PDF with Audiveris. Returns one .mxl file per movement it finds.

    pages: page numbers of the PDF as Audiveris takes them, e.g. "28", "28-29" or "5 7-8".
    """
    if not PAGES_RE.match(pages or ""):
        raise SongError(f'Give the PDF pages of one song, like --pages 28 or --pages 28-29 (not {pages!r}).')
    program = os.environ.get("PIANO_COACH_AUDIVERIS", AUDIVERIS)
    if not Path(program).exists():
        raise SongError("PDF import needs Audiveris (free): https://github.com/Audiveris/audiveris/releases. "
                        "Install it, open it once (macOS asks you to allow it), then try again.")
    with tempfile.TemporaryDirectory(prefix="piano-coach-omr-") as out:
        command = [program, "-batch", "-export", "-output", out, "-sheets", *pages.split(), "--", str(pdf)]
        try:
            done = subprocess.run(command, capture_output=True, text=True, timeout=OMR_TIMEOUT_S, check=False)
        except subprocess.TimeoutExpired:
            raise SongError(f"Audiveris took longer than {OMR_TIMEOUT_S // 60} minutes. Try fewer pages.") from None
        except OSError as err:
            raise SongError(f"Audiveris did not start ({err}). Open it once from Applications, then try again.") from None
        found = sorted(Path(out).rglob("*.mxl"), key=lambda p: (len(p.name), p.name))   # mvt2 before mvt10
        if done.returncode != 0 or not found:
            problems = [line for line in (done.stdout + done.stderr).splitlines() if "ERROR" in line or "WARN" in line]
            detail = f" Audiveris said: {problems[-1].strip()}" if problems else ""
            raise SongError(f"Audiveris found no music on page(s) {pages} (exit code {done.returncode}).{detail}")
        return [path.read_bytes() for path in found]


def import_pdf(pdf: Path, pages: str, title: str | None = None, tempo: int | None = None,
               measures: tuple[int, int] | None = None, composer: str | None = None) -> list[dict]:
    """PDF pages -> one song per movement that Audiveris finds. Returns the saved songs' summaries.

    measures: keep only these measures (1-based) of the recognized music, e.g. when a page holds two songs.
    """
    movements = pdf_to_musicxml(pdf, pages)
    base_title = title or f"{_title_from(pdf.name)} p. {pages}"
    infos = []
    for number, data in enumerate(movements, 1):
        xml_text = drop_source_paths(drop_text_directions(_xml_text(_read_mxl(data))))
        if measures:
            xml_text = trim_measures(xml_text, *measures)
        song = parse_musicxml(xml_text, base_title)
        song.kind = "pdf"
        song.title = base_title if len(movements) == 1 else f"{base_title} ({number})"
        if tempo:
            song.tempo = tempo
        if composer:
            song.composer = composer.strip()
        song.warnings.insert(0, "Read from a PDF by optical music recognition (Audiveris). "
                                "Compare the notes with the printed page before you practice.")
        infos.append(summary(save(song, xml_text, pdf.name)))
    return infos


# ---------------------------------------------------------------- the song library

def song_to_dict(song: Song, filename: str) -> dict:
    starts = [m.t for m in song.measures]
    notes = sorted(song.notes, key=lambda n: (n.t, n.midi))
    return {
        "version": 1,
        "id": "",
        "title": song.title,
        "composer": song.composer,
        "source": {"file": Path(filename or "song").name[:200], "format": song.kind,
                   "imported_at": datetime.now().astimezone().isoformat(timespec="seconds")},
        "tempo_bpm": song.tempo,
        "key_fifths": song.key_fifths,
        "measures": [{"n": m.label, "t": _num(m.t), "len": _num(m.length), "time": m.time} for m in song.measures],
        "notes": [_note_dict(n, max(0, bisect.bisect_right(starts, n.t) - 1)) for n in notes],
        "warnings": song.warnings,
    }


def _note_dict(note: SongNote, measure: int) -> dict:
    out = {"t": _num(note.t), "dur": _num(note.dur), "midi": note.midi, "hand": note.hand,
           "m": measure, "staff": note.staff}
    if note.finger:
        out["finger"] = note.finger
    return out


def _num(value: Fraction) -> int | float:
    number = round(float(value), 6)
    return int(number) if number == int(number) else number


def save(song: Song, xml_text: str | None, filename: str) -> dict:
    """Write songs/<id>.json and songs/<id>.musicxml under a new id made from the title."""
    SONGS_DIR.mkdir(exist_ok=True)
    data = song_to_dict(song, filename)
    xml_text = xml_text if xml_text is not None else to_musicxml(song)
    base = _slug(song.title) or "song"
    for n in range(1, 100):
        song_id = base if n == 1 else f"{base}-{n}"
        data["id"] = song_id
        try:
            with (SONGS_DIR / f"{song_id}.json").open("x", encoding="utf-8") as file:
                json.dump(data, file, ensure_ascii=False, separators=(",", ":"))
        except FileExistsError:
            continue
        (SONGS_DIR / f"{song_id}.musicxml").write_text(xml_text, encoding="utf-8")
        return data
    raise SongError("There are too many songs with this title.")


def import_and_save(data: bytes, filename: str, split: int = 60, title: str | None = None) -> dict:
    song, xml_text = import_bytes(data, filename, split)
    if title:
        song.title = title.strip()
    return summary(save(song, xml_text, filename))


def import_file(path: Path, title: str | None = None, tempo: int | None = None, split: int = 60,
                pages: str | None = None, measures: tuple[int, int] | None = None,
                composer: str | None = None) -> list[dict]:
    """The terminal import: a PDF goes through Audiveris (pages required), other files directly."""
    with path.open("rb") as file:
        is_pdf = file.read(5) == b"%PDF-"
    if is_pdf:
        if not pages:
            raise SongError("For a PDF, give the pages of one song, e.g. --pages 28.")
        return import_pdf(path, pages, title, tempo, measures, composer)
    if path.stat().st_size > MAX_FILE_BYTES:
        raise SongError(f"The file is larger than {MAX_FILE_BYTES // (1024 * 1024)} MB.")
    song, xml_text = import_bytes(path.read_bytes(), path.name, split)
    if measures:
        if xml_text is None:
            raise SongError("--measures works for MusicXML and PDF files, not for MIDI.")
        xml_text = trim_measures(xml_text, *measures)
        song = parse_musicxml(xml_text, song.title)
    if title:
        song.title = title.strip()
    if composer:
        song.composer = composer.strip()
    if tempo:
        song.tempo = tempo
    return [summary(save(song, xml_text, path.name))]


def _measure_range(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d{1,4})(?:-(\d{1,4}))?", text.strip())
    if not match or int(match.group(1)) < 1:
        raise argparse.ArgumentTypeError('use a measure range like "1-17", counted from 1 in the file')
    first = int(match.group(1))
    return first, int(match.group(2) or first)


def _slug(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")[:48].strip("-")


def summary(song: dict) -> dict:
    hands = {"R": 0, "L": 0}
    for note in song.get("notes", []):
        hands[note.get("hand", "R")] = hands.get(note.get("hand", "R"), 0) + 1
    return {"id": song.get("id"), "title": song.get("title"), "composer": song.get("composer", ""),
            "measures": len(song.get("measures", [])), "notes": hands,
            "format": (song.get("source") or {}).get("format"), "tempo_bpm": song.get("tempo_bpm"),
            "warnings": song.get("warnings", [])}


def list_songs() -> list[dict]:
    songs = []
    for path in SONGS_DIR.glob("*.json"):
        try:
            songs.append(summary(json.loads(path.read_text(encoding="utf-8"))))
        except (OSError, ValueError):
            continue
    return sorted(songs, key=lambda s: (str(s["title"]).lower(), str(s["id"])))


def load(song_id: str) -> dict:
    path = _path(song_id, ".json")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SongError(f"There is no song {song_id!r}. List the songs: python3 tools/songs.py list") from None


def score_path(song_id: str) -> Path:
    return _path(song_id, ".musicxml")


def _path(song_id: str, suffix: str) -> Path:
    if not ID_RE.match(song_id or ""):
        raise SongError(f"Not a song id: {song_id!r}.")
    return SONGS_DIR / f"{song_id}{suffix}"


# ---------------------------------------------------------------- printing (LilyPond)

PRINTS_DIR = ROOT / "prints"


def print_pdf(song_id: str, out_dir: Path | None = None) -> Path:
    """Engrave a song's MusicXML as an A4 PDF with LilyPond (musicxml2ly, then lilypond)."""
    out_dir = out_dir or PRINTS_DIR
    converter, engraver = shutil.which("musicxml2ly"), shutil.which("lilypond")
    if not (converter and engraver):
        raise SongError("Printing needs LilyPond (https://lilypond.org; on a Mac: brew install lilypond).")
    source = score_path(song_id)
    if not source.exists():
        raise SongError(f"There is no song {song_id!r}. List the songs: python3 tools/songs.py list")
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="piano-coach-print-") as work:
        printable, ly = Path(work) / f"{song_id}.musicxml", Path(work) / f"{song_id}.ly"
        printable.write_text(printable_xml(load(song_id), source.read_text(encoding="utf-8")), encoding="utf-8")
        _run([converter, "--no-beaming", "-o", str(ly), str(printable)], "musicxml2ly")   # LilyPond beams by itself
        text = ly.read_text(encoding="utf-8").replace("\\header {", "\\header {\n    tagline = ##f", 1)
        text = "\n".join(line for line in text.splitlines()
                         if "instrumentname" not in line.lower())        # no "Piano" labels (also shortInstrumentName)
        ly.write_text(text + "\n", encoding="utf-8")
        _run([engraver, "--loglevel=ERROR", "--pdf", "-o", str(out_dir / song_id), str(ly)], "lilypond")
    pdf = out_dir / f"{song_id}.pdf"
    if not pdf.exists():
        raise SongError(f"LilyPond made no PDF for {song_id}.")
    return pdf


def printable_xml(song: dict, text: str) -> str:
    """MusicXML that musicxml2ly reads well: title and composer from the song, no page texts (<credit>),
    and right bar lines as the last element of their measure (musicxml2ly ends the measure there)."""
    root = _parse_for_edit(text)
    for element in root.findall("credit") + root.findall("movement-title"):
        root.remove(element)
    work = root.find("work")
    if work is None:
        work = ET.Element("work")
        root.insert(0, work)
    for child in list(work):
        work.remove(child)
    ET.SubElement(work, "work-title").text = song.get("title") or "Song"
    identification = root.find("identification")
    if song.get("composer"):
        if identification is None:
            identification = ET.Element("identification")
            root.insert(1, identification)
        for creator in identification.findall("creator"):
            if creator.get("type") == "composer":
                identification.remove(creator)
        composer = ET.Element("creator", type="composer")
        composer.text = song["composer"]
        identification.insert(0, composer)
    for measure in root.iter("measure"):
        for barline in measure.findall("barline"):
            if barline.get("location", "right") == "right":
                measure.remove(barline)
                measure.append(barline)
    return _serialize(root)


def _run(command: list[str], name: str) -> None:
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=300, check=False)
    except subprocess.TimeoutExpired:
        raise SongError(f"{name} took longer than 5 minutes.") from None
    if done.returncode != 0:
        last = (done.stderr or done.stdout).strip().splitlines()[-1:] or ["no message"]
        raise SongError(f"{name} failed: {last[0]}")


# ---------------------------------------------------------------- command line

def describe(info: dict) -> str:
    composer = f" ({info['composer']})" if info.get("composer") else ""
    lines = [f"{info['title']}{composer}",
             f"  id: {info['id']} · {info['measures']} measures · right hand {info['notes']['R']} notes · "
             f"left hand {info['notes']['L']} notes · {info['tempo_bpm']} BPM · from {info['format']}"]
    lines += [f"  Note: {warning}" for warning in info.get("warnings", [])]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import songs for practice (MusicXML or MIDI). Middle C is C4.")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("import", help="import a .mxl, .musicxml, .xml, .mid or .pdf file")
    add.add_argument("file", type=Path)
    add.add_argument("--title", help="song title (default: from the file)")
    add.add_argument("--composer", help="composer (default: from the file)")
    add.add_argument("--tempo", type=int, help="tempo in quarter notes per minute (default: from the file)")
    add.add_argument("--split", default="C4", help="MIDI without hand tracks: lowest right-hand note (default C4)")
    add.add_argument("--pages", help='PDF only, required: the pages of one song, e.g. "28" or "28-29"')
    add.add_argument("--measures", type=_measure_range,
                     help='keep only these measures, counted from 1 in the file, e.g. "1-17" (MusicXML, PDF)')
    commands.add_parser("list", help="list the imported songs")
    show = commands.add_parser("show", help="show one song")
    show.add_argument("id")
    printing = commands.add_parser("print", help="make an A4 PDF of a song in prints/ (needs LilyPond)")
    printing.add_argument("id", nargs="?", help="song id; leave out with --all")
    printing.add_argument("--all", action="store_true", help="print every song")
    args = parser.parse_args(argv)
    try:
        if args.command == "import":
            infos = import_file(args.file, args.title, args.tempo, note_to_midi(args.split), args.pages, args.measures,
                                args.composer)
            for info in infos:
                print("Imported: " + describe(info))
            print("Practice it in the Chrome app: Songs.")
        elif args.command == "list":
            songs = list_songs()
            for info in songs:
                print(f"{info['id']:32} {info['title']} · {info['measures']} measures")
            if not songs:
                print("No songs yet. Import one: python3 tools/songs.py import FILE")
        elif args.command == "print":
            ids = [info["id"] for info in list_songs()] if args.all else [args.id]
            if not all(ids):
                raise SongError("Give a song id, or --all.")
            for song_id in ids:
                print(f"Printed: {print_pdf(song_id)}")
        else:
            print(describe(summary(load(args.id))))
    except (OSError, ValueError) as err:
        print(f"songs: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
