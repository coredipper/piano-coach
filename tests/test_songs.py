"""Tests for tools/songs.py and the song parts of tools/analyze.py. Run: python3 -m unittest discover -s tests"""
import contextlib
import io
import os
import re
import shutil
import struct
import sys
import tempfile
import unittest
import zipfile
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import analyze  # pyright: ignore[reportMissingImports]  # noqa: E402  (path set on the line above)
import songs  # pyright: ignore[reportMissingImports]  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ode-to-joy.musicxml"


# ---------------------------------------------------------------- small MIDI files for the tests

def vlq(n: int) -> bytes:
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def meta(kind: int, payload: bytes) -> bytes:
    return b"\xff" + bytes([kind]) + vlq(len(payload)) + payload


def track(events, name: str | None = None) -> bytes:
    """events: (tick, message bytes); kept in the given order for equal ticks."""
    body, last = b"", 0
    if name is not None:
        body += vlq(0) + meta(0x03, name.encode())
    for tick, message in sorted(events, key=lambda e: e[0]):
        body += vlq(tick - last) + message
        last = tick
    body += vlq(0) + meta(0x2F, b"")
    return b"MTrk" + len(body).to_bytes(4, "big") + body


def notes(channel: int, items) -> list:
    """items: (start tick, end tick, key)."""
    events = []
    for start, end, key in items:
        events += [(start, bytes([0x90 | channel, key, 80])), (end, bytes([0x80 | channel, key, 0]))]
    return events


def midi_file(tracks, division: int = 480, fmt: int = 1) -> bytes:
    return b"MThd" + (6).to_bytes(4, "big") + struct.pack(">HHH", fmt, len(tracks), division) + b"".join(tracks)


def key_notes(song, hand=None):
    return [(n.t, n.dur, n.midi, n.hand) for n in song.notes if hand is None or n.hand == hand]


def two_hand_midi() -> bytes:
    """3/4, 120 BPM, G major. A4 is 3 ticks late. D5 is held over the bar line."""
    conductor = track([(0, meta(0x51, (500000).to_bytes(3, "big"))), (0, meta(0x58, bytes([3, 2, 24, 8]))),
                       (0, meta(0x59, bytes([1, 0])))])
    right = track(notes(0, [(0, 480, 67), (483, 960, 69), (960, 1440, 71), (1440, 3360, 74)]), "Right hand")
    left = track(notes(1, [(0, 1440, 43), (1440, 2880, 50), (2880, 3360, 43)]), "Left hand")
    return midi_file([conductor, right, left])


# ---------------------------------------------------------------- MusicXML

class MusicXml(unittest.TestCase):
    def test_fixture(self):
        song, text = songs.import_bytes(FIXTURE.read_bytes(), FIXTURE.name)
        self.assertEqual((song.title, song.composer, song.tempo, song.kind), ("Ode to Joy (easy)", "Ludwig van Beethoven", 100, "musicxml"))
        self.assertEqual(len(song.measures), 16)
        self.assertEqual(song.measures[-1].t + song.measures[-1].length, 64)
        self.assertEqual(sum(n.hand == "R" for n in song.notes), 61)
        self.assertEqual(sum(n.hand == "L" for n in song.notes), 21)
        first = min((n for n in song.notes if n.hand == "R"), key=lambda n: n.t)
        self.assertEqual((first.t, first.dur, first.midi, first.finger, first.staff), (0, 1, 64, 3, 0))
        measure4 = [(n.t, n.dur, n.midi) for n in song.notes if n.hand == "R" and 12 <= n.t < 16]
        self.assertEqual(measure4, [(12, Fraction(3, 2), 64), (Fraction(27, 2), Fraction(1, 2), 62), (14, 2, 62)])
        self.assertEqual(song.warnings, [])
        assert text is not None
        self.assertIn("Ode to Joy", text)

    def test_pickup_chord_backup_tie_grace_and_other_parts(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <score-partwise version="3.1">
          <movement-title>Little tune</movement-title>
          <part-list><score-part id="P1"><part-name>Voice</part-name></score-part>
                     <score-part id="P2"><part-name>Piano</part-name></score-part></part-list>
          <part id="P1"><measure number="0" implicit="yes"><attributes><divisions>1</divisions></attributes>
              <note><rest/><duration>1</duration></note></measure>
            <measure number="1"><note><rest/><duration>3</duration></note></measure></part>
          <part id="P2">
            <measure number="0" implicit="yes">
              <attributes><divisions>2</divisions><key><fifths>1</fifths></key>
                <time><beats>3</beats><beat-type>4</beat-type></time><staves>2</staves></attributes>
              <direction><sound tempo="72"/></direction>
              <note><pitch><step>D</step><octave>5</octave></pitch><duration>2</duration><staff>1</staff></note>
            </measure>
            <measure number="1">
              <note><grace/><pitch><step>A</step><octave>4</octave></pitch><staff>1</staff></note>
              <note><pitch><step>G</step><octave>4</octave></pitch><duration>2</duration><staff>1</staff></note>
              <note><chord/><pitch><step>B</step><octave>4</octave></pitch><duration>2</duration><staff>1</staff></note>
              <note><pitch><step>F</step><alter>1</alter><octave>4</octave></pitch><duration>4</duration>
                <tie type="start"/><staff>1</staff><notations><tied type="start"/></notations></note>
              <backup><duration>6</duration></backup>
              <note><pitch><step>G</step><octave>2</octave></pitch><duration>6</duration><staff>2</staff>
                <notations><technical><fingering>5</fingering></technical></notations></note>
              <barline location="right"><repeat direction="backward"/></barline>
            </measure>
            <measure number="2">
              <note><pitch><step>F</step><alter>1</alter><octave>4</octave></pitch><duration>2</duration>
                <tie type="stop"/><staff>1</staff></note>
              <note><rest/><duration>4</duration><staff>1</staff></note>
            </measure>
          </part>
        </score-partwise>"""
        song = songs.parse_musicxml(xml)
        self.assertEqual(song.title, "Little tune")
        self.assertEqual([(m.label, m.t, m.length, m.time) for m in song.measures],
                         [("0", 0, 1, "3/4"), ("1", 1, 3, "3/4"), ("2", 4, 3, "3/4")])
        self.assertEqual(key_notes(song), [
            (0, 1, 74, "R"),                  # pickup
            (1, 3, 43, "L"), (1, 1, 67, "R"), (1, 1, 71, "R"),
            (2, 3, 66, "R"),                  # F#4 tied over the bar line: one note of 2 + 1 beats
        ])
        self.assertEqual([n.staff for n in song.notes if n.hand == "L"], [2])   # Voice has staff 0, piano staves 1-2
        self.assertEqual(next(n.finger for n in song.notes if n.midi == 43), 5)
        self.assertEqual((song.tempo, song.key_fifths), (72, 1))
        self.assertTrue(any("Not checked: Voice" in w for w in song.warnings))
        self.assertTrue(any("repeat signs" in w for w in song.warnings))

    def test_mxl_zip(self):
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("META-INF/container.xml",
                       '<container><rootfiles><rootfile full-path="score.xml"/></rootfiles></container>')
            z.writestr("score.xml", FIXTURE.read_bytes())
        song, text = songs.import_bytes(archive.getvalue(), "ode.mxl")
        self.assertEqual(len(song.notes), 82)
        assert text is not None
        self.assertTrue(text.startswith("<?xml"))

    def test_rejections(self):
        mscz = io.BytesIO()
        with zipfile.ZipFile(mscz, "w") as z:
            z.writestr("song.mscx", "<museScore/>")
        cases = {
            "MuseScore file": (mscz.getvalue(), "Download > MusicXML"),
            "PDF": (b"%PDF-1.7 ...", "PDF"),
            "entities": (b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "y">]><score-partwise/>', "entities"),
            "not music": (b"hello", "not supported"),
            "other XML": (b"<html><body/></html>", "not MusicXML"),
            "empty": (b"", "empty"),
        }
        for name, (data, words) in cases.items():
            with self.subTest(name):
                with self.assertRaises(songs.SongError) as caught:
                    songs.import_bytes(data, "file")
                self.assertIn(words, str(caught.exception))

    def test_keep_some_measures(self):
        text = FIXTURE.read_text(encoding="utf-8")
        start = songs.parse_musicxml(songs.trim_measures(text, 1, 4))
        self.assertEqual((len(start.measures), start.measures[-1].t + start.measures[-1].length), (4, 16))
        self.assertEqual(len(start.notes), 15 + 4)            # right hand 4+4+4+3, left hand 4 whole notes
        middle = songs.parse_musicxml(songs.trim_measures(text, 5, 8))   # needs measure 1's divisions, clefs, key
        self.assertEqual([m.label for m in middle.measures], ["5", "6", "7", "8"])
        self.assertEqual(key_notes(middle)[:3], [(0, 4, 48, "L"), (0, 1, 64, "R"), (1, 1, 64, "R")])
        self.assertEqual(middle.measures[-1].t + middle.measures[-1].length, 16)
        with self.assertRaises(songs.SongError):
            songs.trim_measures(text, 15, 17)
        self.assertEqual(songs._measure_range("17"), (17, 17))
        self.assertEqual(songs._measure_range("1-17"), (1, 17))

    def test_drop_text_directions(self):
        xml = ('<score-partwise><part-list><score-part id="P1"/></part-list><part id="P1"><measure number="1">'
               '<direction><direction-type><words>501</words></direction-type></direction>'
               '<direction><direction-type><dynamics><p/></dynamics></direction-type></direction>'
               '<direction><direction-type><words>Allegro</words></direction-type><sound tempo="120"/></direction>'
               '<note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration></note>'
               "</measure></part></score-partwise>")
        cleaned = songs.drop_text_directions(xml)
        self.assertNotIn("501", cleaned)
        self.assertIn("<dynamics>", cleaned)
        self.assertIn('tempo="120"', cleaned)
        self.assertEqual(len(songs.parse_musicxml(cleaned).notes), 1)

    def test_utf16_file(self):
        text = FIXTURE.read_text(encoding="utf-8").replace('encoding="UTF-8"', 'encoding="UTF-16"')
        song, shown = songs.import_bytes(text.encode("utf-16"), "ode.musicxml")
        self.assertEqual(len(song.measures), 16)
        assert shown is not None
        self.assertIn('encoding="UTF-8"', shown)


# ---------------------------------------------------------------- MIDI

class Midi(unittest.TestCase):
    def test_two_named_hands_quantized(self):
        song = songs.parse_midi(two_hand_midi(), "Test")
        self.assertEqual(key_notes(song, "R"), [(0, 1, 67, "R"), (1, 1, 69, "R"), (2, 1, 71, "R"), (3, 4, 74, "R")])
        self.assertEqual(key_notes(song, "L"), [(0, 3, 43, "L"), (3, 3, 50, "L"), (6, 1, 43, "L")])
        self.assertEqual([(m.label, m.t, m.time) for m in song.measures], [("1", 0, "3/4"), ("2", 3, "3/4"), ("3", 6, "3/4")])
        self.assertEqual((song.tempo, song.key_fifths, song.warnings), (120, 1, []))

    def test_sheet_music_round_trip(self):
        """The MusicXML made for a MIDI song reads back as the same notes (ties joined again)."""
        song = songs.parse_midi(two_hand_midi(), "Test")
        again = songs.parse_musicxml(songs.to_musicxml(song))
        self.assertEqual(key_notes(again), key_notes(song))
        self.assertEqual([(m.t, m.length) for m in again.measures], [(m.t, m.length) for m in song.measures])
        self.assertEqual((again.tempo, again.key_fifths), (120, 1))

    def test_one_track_split_running_status_and_drums(self):
        events = [(0, bytes([0x90, 60, 90])), (0, bytes([64, 90])),           # running status
                  (0, bytes([0x90, 48, 70])), (0, bytes([0x99, 36, 100])),    # drums on channel 10
                  (480, bytes([0x90, 60, 0])), (480, bytes([64, 0])),         # velocity 0 = note-off
                  (480, bytes([0x80, 48, 0])), (480, bytes([0x89, 36, 0]))]
        song = songs.parse_midi(midi_file([track(events)], fmt=0), "Test")
        self.assertEqual(key_notes(song), [(0, 1, 48, "L"), (0, 1, 60, "R"), (0, 1, 64, "R")])
        self.assertTrue(any("from C4 up" in w for w in song.warnings))

    def test_two_unnamed_tracks_higher_is_right(self):
        low = track(notes(0, [(0, 960, 48)]))
        high = track(notes(1, [(0, 480, 72), (480, 960, 74)]))
        song = songs.parse_midi(midi_file([low, high]), "Test")
        self.assertEqual(key_notes(song), [(0, 2, 48, "L"), (0, 1, 72, "R"), (1, 1, 74, "R")])

    def test_live_recording_warning(self):
        played = track(notes(0, [(0, 300, 60), (517, 900, 62), (1003, 1500, 64), (1391, 1800, 65)]))
        song = songs.parse_midi(midi_file([played]), "Test")
        self.assertTrue(any("not on an exact beat grid" in w for w in song.warnings))

    def test_key_of_the_start_and_a_later_key_change(self):
        """LilyPond writes no key event for C major. A later key event must not become the key of the whole song."""
        conductor = track([(0, meta(0x58, bytes([4, 2, 24, 8]))), (3840, meta(0x59, bytes([0xFD, 1])))])  # 3 flats, m3
        melody = track(notes(0, [(i * 1920, i * 1920 + 1920, key) for i, key in enumerate([60, 64, 63, 67])]))
        song = songs.parse_midi(midi_file([conductor, melody]), "Test")
        self.assertEqual(song.key_fifths, 0)
        self.assertTrue(any("key changes in measure 3" in w for w in song.warnings), song.warnings)

    def test_grace_notes_are_left_out(self):
        """LilyPond plays a grace note (43 of 384 ticks) before the beat (Petzold, BWV Anh. 114, m8), or on the beat
        with the main note late (Czerny op. 840/1). Snapped to 16ths, it became a false chord with the main note."""
        before = notes(0, [(0, 192, 72), (192, 340, 67), (340, 383, 71), (384, 768, 69)])    # C5 G4 (B4) A4
        on_beat = notes(0, [(0, 43, 81), (43, 288, 79), (288, 384, 78), (384, 768, 79)])      # (A5) G5 F#5 G5
        expected = {"before": [(0, Fraction(1, 2), 72), (Fraction(1, 2), Fraction(1, 2), 67), (1, 1, 69)],
                    "on the beat": [(0, Fraction(3, 4), 79), (Fraction(3, 4), Fraction(1, 4), 78), (1, 1, 79)]}
        for name, events in {"before": before, "on the beat": on_beat}.items():
            with self.subTest(name):
                song = songs.parse_midi(midi_file([track(events)], division=384), "Test")
                self.assertEqual([(n.t, n.dur, n.midi) for n in song.notes], expected[name])
                self.assertTrue(any("1 grace note" in w for w in song.warnings), song.warnings)
                self.assertFalse(any("beat grid" in w for w in song.warnings), song.warnings)

    def test_only_grace_notes(self):
        """When every note looks like a grace note, the grace-note rule is wrong for this file: keep them all."""
        song = songs.parse_midi(midi_file([track(notes(0, [(0, 43, 72), (43, 86, 74)]))], division=384), "Test")
        self.assertEqual([n.midi for n in song.notes], [72, 74])
        self.assertFalse(any("grace" in w for w in song.warnings), song.warnings)

    def test_damaged_files(self):
        cut = b"MThd" + (6).to_bytes(4, "big") + struct.pack(">HHH", 0, 1, 480) + b"MTrk" + (1).to_bytes(4, "big") + b"\x81"
        smpte = b"MThd" + (6).to_bytes(4, "big") + struct.pack(">HHH", 0, 1, 0xE728)
        for name, data in {"cut off": cut, "video frames": smpte}.items():
            with self.subTest(name):
                with self.assertRaises(songs.SongError) as caught:
                    songs.parse_midi(data)
                self.assertIn(name, str(caught.exception))


# ---------------------------------------------------------------- notation helpers

class Notation(unittest.TestCase):
    def test_spelling(self):
        self.assertEqual(songs.spell(70, -1), ("B", -1, 4))    # Bb4 in F major
        self.assertEqual(songs.spell(70, 0), ("B", -1, 4))     # Bb4 in C major
        self.assertEqual(songs.spell(66, 1), ("F", 1, 4))      # F#4 in G major
        self.assertEqual(songs.spell(60, 7), ("B", 1, 3))      # B#3 in C# major is middle C
        self.assertEqual(songs.spell(66, -1), ("G", -1, 4))    # Gb4 in F major, without a hint
        self.assertEqual(songs.spell(66, -1, "sharp"), ("F", 1, 4))
        self.assertEqual(songs.spell(65, 1), ("F", 0, 4))      # F natural in G major, not E#

    def test_melody_decides_sharp_or_flat(self):
        """C D E F# G in F major: F# goes up to G, so it is F#, not Gb; Bb going down to A stays Bb."""
        keys = [60, 62, 64, 66, 67, 70, 69]
        notes = [songs.SongNote(Fraction(i), Fraction(1), key, "R", 0) for i, key in enumerate(keys)]
        song = songs.Song("Scale", "", "midi", [songs.Measure("1", Fraction(0), Fraction(4), "4/4"),
                                                songs.Measure("2", Fraction(4), Fraction(4), "4/4")], notes,
                          key_fifths=-1)
        xml = songs.to_musicxml(song)
        self.assertIn("<step>F</step><alter>1</alter>", xml)
        self.assertNotIn("<step>G</step><alter>-1</alter>", xml)
        self.assertIn("<step>B</step><alter>-1</alter>", xml)

    def test_left_hand_clef_follows_its_notes(self):
        """A left hand around middle C reads better in the treble clef than on 1-3 ledger lines of the bass clef."""
        def clefs(left_keys):
            right = [songs.SongNote(Fraction(i), Fraction(1), 72, "R", 0) for i in range(4)]
            left = [songs.SongNote(Fraction(i, 2), Fraction(1, 2), key, "L", 1) for i, key in enumerate(left_keys)]
            song = songs.Song("Test", "", "midi", [songs.Measure("1", Fraction(0), Fraction(4), "4/4")], right + left)
            return re.findall(r'<clef number="(\d)"><sign>([GF])</sign>', songs.to_musicxml(song))
        self.assertEqual(clefs([60, 67, 65, 67, 64, 67, 60, 64]), [("1", "G"), ("2", "G")])   # Schumann op. 68/1
        self.assertEqual(clefs([48, 55, 52, 55, 48, 55, 52, 55]), [("1", "G"), ("2", "F")])   # C3 G3 E3 G3
        self.assertEqual(clefs([57, 64, 57, 64, 60, 60, 60, 60]), [("1", "G"), ("2", "F")])   # 8 ledger lines in both

    def test_clef_changes_where_the_hand_moves(self):
        """Schumann op. 68/3: the left hand plays around middle C in m1-8, then a bass line from m9. A clef change
        costs as much as 8 ledger lines, so one measure that is only a bit lower keeps the clef."""
        high, low, a_bit_lower = [60, 67, 65, 67, 64, 67, 60, 64], [48, 55, 52, 55, 48, 55, 52, 55], [55, 57, 59, 60] * 2
        measures = [songs.Measure(str(m + 1), Fraction(4 * m), Fraction(4), "4/4") for m in range(8)]
        left = [songs.SongNote(Fraction(4 * m) + Fraction(i, 2), Fraction(1, 2), key, "L", 1)
                for m, keys in enumerate([high, high, a_bit_lower, high, low, low, low, low]) for i, key in enumerate(keys)]
        xml = songs.to_musicxml(songs.Song("Test", "", "midi", measures, left))
        changes = re.findall(r'<measure number="(\d+)">(?:(?!</measure>).)*?<clef number="2"><sign>([GF])</sign>', xml, re.S)
        self.assertEqual(changes, [("1", "G"), ("5", "F")])
        self.assertEqual(sorted(key_notes(songs.parse_musicxml(xml))), sorted((n.t, n.dur, n.midi, "L") for n in left))

    def test_held_note_gets_its_own_voice(self):
        """Schumann op. 68/3, m9: the right hand holds a melody note while it plays eighths under it."""
        def song_of(right):
            left = [songs.SongNote(Fraction(0), Fraction(4), 48, "L", 1)]
            return songs.Song("Test", "", "midi", [songs.Measure("1", Fraction(0), Fraction(4), "4/4")], right + left)
        held = [songs.SongNote(Fraction(0), Fraction(2), 79, "R", 0), songs.SongNote(Fraction(2), Fraction(2), 76, "R", 0)]
        held += [songs.SongNote(Fraction(i, 2), Fraction(1, 2), key, "R", 0) for i, key in enumerate([67, 72, 71, 72])]
        song = song_of(held)
        xml = songs.to_musicxml(song)
        self.assertEqual(sorted(key_notes(songs.parse_musicxml(xml))), sorted(key_notes(song)))   # G5 keeps 2 beats
        self.assertIn("<voice>2</voice>", xml)
        # A chord whose notes end at different times, but not after the next note: still one voice.
        chord = [songs.SongNote(Fraction(0), Fraction(1), 72, "R", 0), songs.SongNote(Fraction(0), Fraction(1, 2), 76, "R", 0),
                 songs.SongNote(Fraction(1), Fraction(3), 74, "R", 0)]
        self.assertNotIn("<voice>2</voice>", songs.to_musicxml(song_of(chord)))

    def test_key_guess_prefers_fewer_accidentals(self):
        def guess(beats_per_key):
            return songs._guess_key([songs.SongNote(Fraction(0), Fraction(b), k, "R") for k, b in beats_per_key.items()])
        # 41 beats in C with F# for 1 beat and Bb for half a beat. Without the cost per flat, F major
        # (only the F# outside) would win: 1.0 < 1.5 beats outside the scale.
        self.assertEqual(guess({60: 10, 62: 5, 64: 8, 65: 6, 67: 6, 69: Fraction(9, 2), 66: 1, 70: Fraction(1, 2)}), 0)
        self.assertEqual(guess({67: 4, 69: 2, 71: 3, 72: 2, 74: 3, 76: 2, 78: 2}), 1)   # G major: F# throughout

    def test_note_values(self):
        third = Fraction(1, 4)
        self.assertEqual([(v, k, d) for _, v, k, d in songs._pieces(Fraction(0), Fraction(3))], [(3, "half", 1)])
        self.assertEqual([(v, k, d) for _, v, k, d in songs._pieces(Fraction(1, 2), Fraction(1))], [(1, "quarter", 0)])
        self.assertEqual([(v, k, d) for _, v, k, d in songs._pieces(third, Fraction(1))],
                         [(Fraction(3, 4), "eighth", 1), (Fraction(1, 4), "16th", 0)])


# ---------------------------------------------------------------- library and command line

class Library(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.saved_dir = songs.SONGS_DIR
        songs.SONGS_DIR = Path(self.folder.name)

    def tearDown(self):
        songs.SONGS_DIR = self.saved_dir
        self.folder.cleanup()

    def test_save_list_load(self):
        first = songs.import_and_save(FIXTURE.read_bytes(), FIXTURE.name)
        second = songs.import_and_save(FIXTURE.read_bytes(), FIXTURE.name)
        self.assertEqual((first["id"], second["id"]), ("ode-to-joy-easy", "ode-to-joy-easy-2"))
        self.assertEqual(first["notes"], {"R": 61, "L": 21})
        self.assertEqual([s["id"] for s in songs.list_songs()], ["ode-to-joy-easy", "ode-to-joy-easy-2"])
        song = songs.load("ode-to-joy-easy")
        self.assertEqual(song["notes"][0], {"t": 0, "dur": 4, "midi": 48, "hand": "L", "m": 0, "staff": 1, "finger": 5})
        self.assertEqual(song["measures"][3], {"n": "4", "t": 12, "len": 4, "time": "4/4"})
        self.assertTrue(songs.score_path("ode-to-joy-easy").read_text().startswith("<?xml"))
        for bad in ("../x", "", "A"):
            with self.subTest(bad), self.assertRaises(songs.SongError):
                songs.load(bad)

    def test_midi_song_gets_sheet_music(self):
        info = songs.import_and_save(two_hand_midi(), "My_tune.mid")
        self.assertEqual((info["id"], info["title"], info["format"]), ("my-tune", "My tune", "midi"))
        again = songs.parse_musicxml(songs.score_path("my-tune").read_text())
        self.assertEqual(len(again.notes), 7)

    def test_command_line(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(songs.main(["list"]), 0)
            self.assertEqual(songs.main(["import", str(FIXTURE), "--title", "Ode"]), 0)
            self.assertEqual(songs.main(["show", "ode"]), 0)
        text = out.getvalue()
        self.assertIn("No songs yet", text)
        self.assertIn("right hand 61 notes", text)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(songs.main(["show", "missing"]), 1)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(songs.main(["import", str(FIXTURE), "--measures", "9-12", "--title", "Ode part 3"]), 0)
        self.assertEqual(songs.load("ode-part-3")["measures"][0]["n"], "9")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(songs.main(["import", str(FIXTURE), "--measures", "9-99"]), 1)

    def test_command_line_composer(self):
        midi = Path(self.folder.name) / "minuet.mid"
        midi.write_bytes(two_hand_midi())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(songs.main(["import", str(midi), "--title", "Minuet", "--composer", "C. Petzold"]), 0)
        self.assertEqual(songs.load("minuet")["composer"], "C. Petzold")
        self.assertIn('<creator type="composer">C. Petzold</creator>', songs.score_path("minuet").read_text())

    def test_expected_notes_from_a_song(self):
        songs.import_and_save(FIXTURE.read_bytes(), FIXTURE.name)
        right = analyze.resolve_expected("song:ode-to-joy-easy:R:1-2")
        assert right is not None
        self.assertEqual(right.names, ["E4", "E4", "F4", "G4", "G4", "F4", "E4", "D4"])
        self.assertEqual(right.beats, [1.0] * 8)
        both = analyze.resolve_expected("song:ode-to-joy-easy:1-1")
        assert both is not None
        self.assertEqual(both.names, ["C3", "E4", "E4", "F4", "G4"])
        self.assertEqual(both.beats, [0.0, 1.0, 1.0, 1.0, 1.0])
        with self.assertRaises(ValueError):
            analyze.resolve_expected("song:ode-to-joy-easy:X")

    def test_chord_played_top_note_first(self):
        songs.import_and_save(FIXTURE.read_bytes(), FIXTURE.name)
        expected = analyze.resolve_expected("song:ode-to-joy-easy:1-1")
        events = []
        for t, key in ((0, 64), (12, 48), (600, 64), (1200, 65), (1800, 67)):
            events += [{"t": t, "type": "on", "note": key, "vel": 70}, {"t": t + 500, "type": "off", "note": key}]
        result = analyze.analyze_performance(analyze.pair_notes(events), expected)
        self.assertEqual((result["right"], result["mistakes"]), (5, []))


class PdfImport(unittest.TestCase):
    """The Audiveris step, with a fake program that writes a known .mxl file into its output folder."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        root = Path(self.folder.name)
        self.saved = (songs.SONGS_DIR, os.environ.get("PIANO_COACH_AUDIVERIS"))
        songs.SONGS_DIR = root / "songs"
        mxl = root / "song.mxl"
        with zipfile.ZipFile(mxl, "w") as z:
            z.writestr("META-INF/container.xml",
                       '<container><rootfiles><rootfile full-path="score.xml"/></rootfiles></container>')
            z.writestr("score.xml", FIXTURE.read_bytes())
        self.args_file = root / "args.txt"
        self.use_program("fake-audiveris",
                         "import pathlib, shutil, sys\n"
                         "args = sys.argv[1:]\n"
                         f"pathlib.Path({str(self.args_file)!r}).write_text(' '.join(args))\n"
                         "out = pathlib.Path(args[args.index('-output') + 1])\n"
                         f"shutil.copy({str(mxl)!r}, out / 'book.mxl')\n")
        self.pdf = root / "book.pdf"
        self.pdf.write_bytes(b"%PDF-1.7 not a real PDF")

    def tearDown(self):
        songs.SONGS_DIR, program = self.saved
        if program is None:
            os.environ.pop("PIANO_COACH_AUDIVERIS", None)
        else:
            os.environ["PIANO_COACH_AUDIVERIS"] = program
        self.folder.cleanup()

    def use_program(self, name: str, body: str) -> None:
        program = Path(self.folder.name) / name
        program.write_text(f"#!{sys.executable}\n{body}")
        program.chmod(0o755)
        os.environ["PIANO_COACH_AUDIVERIS"] = str(program)

    def test_source_path_is_left_out(self):
        """Audiveris writes the path of the PDF into the MusicXML; that path names the user's home folder."""
        text = FIXTURE.read_text(encoding="utf-8")
        self.assertEqual(text.count("</rights>"), 1)
        text = text.replace("</rights>", "</rights><source>/Users/someone/Downloads/book.pdf</source><miscellaneous>"
                            '<miscellaneous-field name="source-file">/Users/someone/Downloads/book.pdf</miscellaneous-field>'
                            '<miscellaneous-field name="source-sheet-28">1 2</miscellaneous-field></miscellaneous>')
        with zipfile.ZipFile(Path(self.folder.name) / "song.mxl", "w") as z:   # the file the fake program copies
            z.writestr("META-INF/container.xml",
                       '<container><rootfiles><rootfile full-path="score.xml"/></rootfiles></container>')
            z.writestr("score.xml", text)
        [info] = songs.import_pdf(self.pdf, "28", title="Twinkle")
        saved = songs.score_path(info["id"]).read_text(encoding="utf-8")
        self.assertNotIn("/Users/someone", saved)
        self.assertIn("source-sheet-28", saved)

    def test_pages_become_a_song(self):
        [info] = songs.import_pdf(self.pdf, "28", title="Twinkle", tempo=76)
        self.assertEqual((info["title"], info["format"], info["tempo_bpm"], info["measures"]), ("Twinkle", "pdf", 76, 16))
        self.assertIn("optical music recognition", info["warnings"][0])
        args = self.args_file.read_text().split()
        self.assertEqual(args[:2], ["-batch", "-export"])
        self.assertEqual(args[args.index("-sheets") + 1], "28")
        self.assertEqual(args[-2:], ["--", str(self.pdf)])

    def test_bad_pages_and_missing_program(self):
        for pages in ("all", "", "28,29"):
            with self.subTest(pages), self.assertRaises(songs.SongError):
                songs.import_pdf(self.pdf, pages)
        os.environ["PIANO_COACH_AUDIVERIS"] = str(Path(self.folder.name) / "missing")
        with self.assertRaises(songs.SongError) as caught:
            songs.import_pdf(self.pdf, "28")
        self.assertIn("needs Audiveris", str(caught.exception))

    def test_no_music_found(self):
        self.use_program("empty-audiveris", "print('WARN  no staves found on this page')\n")
        with self.assertRaises(songs.SongError) as caught:
            songs.import_pdf(self.pdf, "3")
        self.assertIn("no staves found", str(caught.exception))

    def test_command_line_needs_pages_for_a_pdf(self):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            self.assertEqual(songs.main(["import", str(self.pdf)]), 1)
        self.assertIn("--pages", errors.getvalue())


class Printing(unittest.TestCase):
    def test_printable_xml(self):
        """OCR files: page texts go, the song's title is used, a right bar line moves to the end of its measure."""
        xml = ('<score-partwise><credit><credit-words>171</credit-words></credit>'
               '<part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list>'
               '<part id="P1"><measure number="1"><attributes><divisions>1</divisions><staves>2</staves></attributes>'
               '<note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration><voice>1</voice><staff>1</staff></note>'
               '<barline location="right"><bar-style>light-heavy</bar-style></barline>'
               "<backup><duration>4</duration></backup>"
               '<note><pitch><step>C</step><octave>3</octave></pitch><duration>4</duration><voice>5</voice><staff>2</staff></note>'
               "</measure></part></score-partwise>")
        root = ET.fromstring(songs.printable_xml({"title": "My song", "composer": "Me"}, xml))
        self.assertEqual(root.findtext("work/work-title"), "My song")
        self.assertEqual(root.findtext("identification/creator"), "Me")
        self.assertIsNone(root.find("credit"))
        measure = root.find("part/measure")
        assert measure is not None
        self.assertEqual(list(measure)[-1].tag, "barline")
        self.assertEqual(len(songs.parse_musicxml(ET.tostring(root, encoding="unicode")).notes), 2)

    @unittest.skipUnless(shutil.which("lilypond") and shutil.which("musicxml2ly"), "LilyPond is not installed")
    def test_print_a_song(self):
        with tempfile.TemporaryDirectory() as folder:
            saved = songs.SONGS_DIR
            songs.SONGS_DIR = Path(folder) / "songs"
            try:
                info = songs.import_and_save(FIXTURE.read_bytes(), FIXTURE.name)
                pdf = songs.print_pdf(info["id"], Path(folder) / "prints")
                self.assertEqual(pdf.read_bytes()[:5], b"%PDF-")
            finally:
                songs.SONGS_DIR = saved


class StepSummary(unittest.TestCase):
    def test_summary_and_text(self):
        steps = [{"m": "1", "notes": ["E4"], "wrong": [], "ms": 800},
                 {"m": "1", "notes": ["E4"], "wrong": [], "ms": 700},
                 {"m": "2", "notes": ["F4"], "wrong": ["G4", "E4"], "ms": 4200},
                 {"m": "3", "notes": ["C3", "G4"], "wrong": ["A4"], "ms": 900}]
        take = {"mode": "songs", "label": "ode", "results": {"hands": "R", "from": "1", "to": "3", "steps": steps}}
        summary = analyze.summarize(take)
        self.assertEqual((summary["steps"], summary["clean"], summary["accuracy"]), (4, 2, 0.5))
        self.assertEqual((summary["wrong_notes"], summary["hardest_measures"], summary["median_ms"]), (3, ["2", "3"], 850))
        self.assertEqual(summary["slow_spots"], [{"measure": "2", "notes": ["F4"], "ms": 4200}])
        text = analyze.render(summary)
        self.assertIn("2 of 4 steps right the first time (50%)", text)
        self.assertIn("most in measures 2, 3", text)
        self.assertIn("Slow:     measure 2 (F4): 4.2 s", text)

    def test_no_steps(self):
        self.assertEqual(analyze.summarize({"mode": "songs", "results": {"steps": []}})["steps"], 0)


if __name__ == "__main__":
    unittest.main()
