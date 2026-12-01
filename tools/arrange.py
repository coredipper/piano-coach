#!/usr/bin/env python3
"""Turn a simple text arrangement into MusicXML, and optionally import it as a song.

  python3 tools/arrange.py arrangements/jingle-bells.txt              print MusicXML
  python3 tools/arrange.py arrangements/jingle-bells.txt --import     add it to the Songs library

The text format (see arrangements/*.txt):

  title: Jingle Bells
  composer: James Lord Pierpont
  key: C            major key: C G D A E B F# C# F Bb Eb Ab Db Gb
  time: 4/4
  tempo: 100        quarter notes per minute
  pickup: 1         optional: length of a pickup measure, in quarter notes
  R: E4/q^3 E4/q E4/h | E4/q E4/q E4/h |      right hand, measures split by |
  L: C3/h^5 G3/h^1 | C3/w |                   left hand: the same number of measures

A note is PITCH/LENGTH: pitch like C4, F#4, Bb3 (C4 is middle C), or r for a rest; chords join
pitches with + (C3+G3/h). Length: w h q e s, a dot adds half (q. = dotted quarter).
^3 adds a finger number (^5,1 for a chord, low to high); ~ ties the note to the next one.
Every measure must have the full length, except a pickup measure and the last measure.
Standard library only.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from songs import SongError, import_and_save  # pyright: ignore[reportMissingImports]  (tools/ is on the path)

DIVISIONS = 4                                    # per quarter note: a 16th note is 1
LENGTHS = {"w": 16, "h": 8, "q": 4, "e": 2, "s": 1}
TYPES = {"w": "whole", "h": "half", "q": "quarter", "e": "eighth", "s": "16th"}
FIFTHS = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
          "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5, "Gb": -6, "Cb": -7}
TOKEN = re.compile(r"^(r|[A-G][#b]?\d(?:\+[A-G][#b]?\d)*)/([whqes])(\.?)(?:\^(\d(?:,\d)*))?(~?)$")
PITCH = re.compile(r"^([A-G])([#b]?)(\d)$")


@dataclass
class Token:
    pitches: list[str]          # empty for a rest
    kind: str                   # w h q e s
    dotted: bool
    fingers: list[int]
    tie: bool

    @property
    def length(self) -> int:
        base = LENGTHS[self.kind]
        return base + base // 2 if self.dotted else base


@dataclass
class Arrangement:
    title: str = "Song"
    composer: str = ""
    key: str = "C"
    beats: int = 4
    beat_type: int = 4
    tempo: int = 100
    pickup: float = 0
    hands: dict[str, list[list[Token]]] = field(default_factory=lambda: {"R": [], "L": []})


def parse(text: str) -> Arrangement:
    song = Arrangement()
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"(^|\s)#.*$", "", raw).strip()      # a comment starts with " #"; F#4 is a note
        if not line:
            continue
        name, _, value = line.partition(":")
        name, value = name.strip(), value.strip()
        if name in ("R", "L"):
            for measure in value.split("|"):
                if measure.strip():
                    song.hands[name].append([_token(t, number) for t in measure.split()])
        elif name == "title":
            song.title = value
        elif name == "composer":
            song.composer = value
        elif name == "key":
            if value not in FIFTHS:
                raise SongError(f"line {number}: unknown key {value!r}; use one of {', '.join(FIFTHS)}")
            song.key = value
        elif name == "time":
            match = re.fullmatch(r"(\d+)/(\d+)", value)
            if not match:
                raise SongError(f"line {number}: time must look like 3/4")
            song.beats, song.beat_type = int(match.group(1)), int(match.group(2))
        elif name == "tempo":
            song.tempo = int(value)
        elif name == "pickup":
            song.pickup = float(value)
        else:
            raise SongError(f"line {number}: unknown field {name!r}")
    _check(song)
    return song


def _token(text: str, line: int) -> Token:
    match = TOKEN.match(text)
    if not match:
        raise SongError(f"line {line}: cannot read {text!r} (write notes like E4/q, C3+G3/h^5,1 or r/q)")
    pitches = [] if match.group(1) == "r" else match.group(1).split("+")
    fingers = [int(f) for f in match.group(4).split(",")] if match.group(4) else []
    if match.group(3) and match.group(2) == "s":
        raise SongError(f"line {line}: a dotted 16th note is not supported ({text})")
    if len(fingers) > max(1, len(pitches)):
        raise SongError(f"line {line}: more finger numbers than notes in {text!r}")
    return Token(pitches, match.group(2), bool(match.group(3)), fingers, bool(match.group(5)))


def _check(song: Arrangement) -> None:
    full = song.beats * 4 * DIVISIONS // song.beat_type
    right, left = song.hands["R"], song.hands["L"]
    if not right or len(right) != len(left):
        raise SongError(f"the hands need the same number of measures (right {len(right)}, left {len(left)})")
    for hand, measures in song.hands.items():
        for index, measure in enumerate(measures):
            length = sum(t.length for t in measure)
            if index == 0 and song.pickup:
                wanted = round(song.pickup * DIVISIONS)
                ok = length == wanted
            elif index == len(measures) - 1:
                wanted, ok = full, 0 < length <= full
            else:
                wanted, ok = full, length == full
            if not ok:
                label = index if song.pickup else index + 1
                raise SongError(f"{hand} hand, measure {label}: {length / DIVISIONS:g} beats, expected {wanted / DIVISIONS:g}")


def to_musicxml(song: Arrangement) -> str:
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<score-partwise version="4.0">',
           f"<work><work-title>{escape(song.title)}</work-title></work>",
           "<identification>" + (f'<creator type="composer">{escape(song.composer)}</creator>' if song.composer else "")
           + '<creator type="arranger">piano-coach (easy)</creator>'
           + "<encoding><software>piano-coach arrange.py</software></encoding></identification>",
           '<part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list>', '<part id="P1">']
    measures = len(song.hands["R"])
    tied = {"R": set(), "L": set()}          # pitches tied from the previous note of each hand
    for index in range(measures):
        number = index if song.pickup else index + 1
        implicit = ' implicit="yes"' if song.pickup and index == 0 else ""
        out.append(f'<measure number="{number}"{implicit}>')
        if index == 0:
            out.append(f"<attributes><divisions>{DIVISIONS}</divisions><key><fifths>{FIFTHS[song.key]}</fifths></key>"
                       f"<time><beats>{song.beats}</beats><beat-type>{song.beat_type}</beat-type></time><staves>2</staves>"
                       '<clef number="1"><sign>G</sign><line>2</line></clef>'
                       '<clef number="2"><sign>F</sign><line>4</line></clef></attributes>')
            out.append('<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit>'
                       f'<per-minute>{song.tempo}</per-minute></metronome></direction-type><sound tempo="{song.tempo}"/></direction>')
        for hand, staff, voice in (("R", 1, 1), ("L", 2, 5)):
            measure = song.hands[hand][index]
            if hand == "L":
                out.append(f"<backup><duration>{sum(t.length for t in song.hands['R'][index])}</duration></backup>")
            for token in measure:
                out += _notes(token, staff, voice, tied[hand])
                tied[hand] = set(token.pitches) if token.tie else set()
        if index == measures - 1:
            out.append('<barline location="right"><bar-style>light-heavy</bar-style></barline>')
        out.append("</measure>")
    out += ["</part>", "</score-partwise>", ""]
    return "\n".join(out)


def _notes(token: Token, staff: int, voice: int, tied_in: set[str]) -> list[str]:
    common = (f"<duration>{token.length}</duration>", f"<voice>{voice}</voice><type>{TYPES[token.kind]}</type>"
              + ("<dot/>" if token.dotted else "") + f"<staff>{staff}</staff>")
    if not token.pitches:
        return [f"<note><rest/>{common[0]}{common[1]}</note>"]
    notes = []
    for i, name in enumerate(token.pitches):
        match = PITCH.match(name)
        assert match, name                     # TOKEN already accepted the pitch
        step, accidental, octave = match.groups()
        alter = {"#": "<alter>1</alter>", "b": "<alter>-1</alter>"}.get(accidental, "")
        stop, start = name in tied_in, token.tie
        ties = ('<tie type="stop"/>' if stop else "") + ('<tie type="start"/>' if start else "")
        marks = ('<tied type="stop"/>' if stop else "") + ('<tied type="start"/>' if start else "")
        if i < len(token.fingers):
            marks += f"<technical><fingering>{token.fingers[i]}</fingering></technical>"
        notes.append("<note>" + ("<chord/>" if i else "") + f"<pitch><step>{step}</step>{alter}<octave>{octave}</octave></pitch>"
                     + common[0] + ties + common[1] + (f"<notations>{marks}</notations>" if marks else "") + "</note>")
    return notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Text arrangement -> MusicXML (and the Songs library).")
    parser.add_argument("file", type=Path)
    parser.add_argument("--import", dest="add", action="store_true", help="add the song to the Songs library")
    args = parser.parse_args(argv)
    try:
        xml = to_musicxml(parse(args.file.read_text(encoding="utf-8")))
        if args.add:
            info = import_and_save(xml.encode(), args.file.with_suffix(".musicxml").name)
            print(f"Imported: {info['title']} · id {info['id']} · {info['measures']} measures")
        else:
            print(xml)
    except (OSError, ValueError) as err:
        print(f"arrange: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
