"""Tests for tools/analyze.py. Run: python3 -m unittest discover -s tests -v"""
import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import analyze  # pyright: ignore[reportMissingImports]  # noqa: E402  (path set on the line above)

FIVE = ["C4", "D4", "E4", "F4", "G4", "F4", "E4", "D4", "C4"]
VARIED = [64, 70, 66, 72, 68, 70, 65, 71, 67]   # natural small velocity changes


def events_for(names, gap=500.0, hold=480.0, vel=70, onsets=None, velocities=None, ch=1):
    """Synthetic note events: one note per name, every `gap` ms unless `onsets` is given."""
    events = []
    for index, name in enumerate(names):
        onset = onsets[index] if onsets else index * gap
        velocity = velocities[index] if velocities else vel
        pitch = analyze.note_to_midi(name)
        events.append({"t": onset, "type": "on", "note": pitch, "vel": velocity, "ch": ch})
        events.append({"t": onset + hold, "type": "off", "note": pitch, "ch": ch})
    return sorted(events, key=lambda e: e["t"])


class NoteNames(unittest.TestCase):
    def test_names_to_numbers(self):
        self.assertEqual(analyze.note_to_midi("C4"), 60)
        self.assertEqual(analyze.note_to_midi("A4"), 69)
        self.assertEqual(analyze.note_to_midi("Bb3"), 58)
        self.assertEqual(analyze.note_to_midi("f#5"), 78)
        self.assertEqual(analyze.note_to_midi("C-1"), 0)

    def test_numbers_to_names(self):
        self.assertEqual(analyze.midi_to_name(60), "C4")
        self.assertEqual(analyze.midi_to_name(61), "C#4")

    def test_bad_names(self):
        for bad in ("H2", "C", "", "4C"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                analyze.note_to_midi(bad)


class Alignment(unittest.TestCase):
    def kinds(self, expected, played):
        e = [analyze.note_to_midi(n) for n in expected.split()]
        p = [analyze.note_to_midi(n) for n in played.split()]
        return [kind for kind, _, _ in analyze.align(e, p)]

    def test_all_right(self):
        self.assertEqual(self.kinds("C4 D4 E4", "C4 D4 E4"), ["ok", "ok", "ok"])

    def test_wrong_note(self):
        self.assertEqual(self.kinds("C4 D4 E4", "C4 D#4 E4"), ["ok", "wrong", "ok"])

    def test_missed_note(self):
        self.assertEqual(self.kinds("C4 D4 E4 F4", "C4 E4 F4"), ["ok", "missed", "ok", "ok"])

    def test_extra_note_does_not_shift_the_rest(self):
        self.assertEqual(self.kinds("C4 D4 E4", "C4 C#4 D4 E4"), ["ok", "extra", "ok", "ok"])

    def test_nothing_played(self):
        self.assertEqual(self.kinds("C4 D4", ""), ["missed", "missed"])


class Pairing(unittest.TestCase):
    def test_dual_voice_copy_is_dropped_and_held_note_is_closed(self):
        events = [
            {"t": 0, "type": "on", "note": 60, "vel": 80, "ch": 1},
            {"t": 1, "type": "on", "note": 60, "vel": 80, "ch": 2},     # Dual voice copy
            {"t": 400, "type": "off", "note": 60, "ch": 1},
            {"t": 401, "type": "off", "note": 60, "ch": 2},
            {"t": 500, "type": "on", "note": 62, "vel": 70, "ch": 1},   # never released
            {"t": 900, "type": "cc", "cc": 64, "value": 127, "ch": 1},
        ]
        notes = analyze.pair_notes(events)
        self.assertEqual([n.pitch for n in notes], [60, 62])
        self.assertEqual(notes[0].offset, 400)
        self.assertEqual(notes[1].offset, 900)
        self.assertEqual(analyze.pedal_presses(events), 1)

    def test_note_on_with_velocity_zero_ends_the_note(self):
        events = [{"t": 0, "type": "on", "note": 64, "vel": 50}, {"t": 300, "type": "on", "note": 64, "vel": 0}]
        notes = analyze.pair_notes(events)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].offset, 300)


class Performance(unittest.TestCase):
    def test_clean_take_uses_pattern_from_label(self):
        take = {"mode": "rec", "label": "c-five-finger-rh", "events": events_for(FIVE, velocities=VARIED)}
        s = analyze.summarize(take)
        self.assertEqual(s["expected"]["count"], 9)
        self.assertEqual(s["accuracy"], 1.0)
        self.assertEqual(s["timing"]["tempo_bpm"], 120)
        self.assertEqual(s["timing"]["steadiness"], "very steady")
        self.assertEqual(s["timing"]["drift"], "no drift")
        self.assertEqual(s["timing"]["hesitations"], [])
        self.assertEqual(s["legato"]["verdict"], "smooth")
        self.assertEqual(s["touch"]["evenness"], "very even")

    def test_pause_before_a_note_is_reported_and_is_not_drift(self):
        onsets = [0, 500, 1000, 1900, 2400, 2900, 3400, 3900, 4400]   # 400 ms extra before F4
        take = {"mode": "rec", "label": "c-five-finger-rh",
                "events": events_for(FIVE, onsets=onsets, velocities=VARIED)}
        timing = analyze.summarize(take)["timing"]
        self.assertEqual(timing["hesitations"][0]["before"], "F4")
        self.assertAlmostEqual(timing["hesitations"][0]["extra_s"], 0.4, places=2)
        self.assertEqual(timing["drift"], "no drift")
        self.assertEqual(timing["pauses_left_out"], 1)
        self.assertEqual(timing["steadiness"], "very steady")   # the pause is reported, not counted twice

    def test_wrong_note_is_named(self):
        played = ["C4", "D4", "E4", "E4", "G4", "F4", "E4", "D4", "C4"]
        s = analyze.summarize({"mode": "rec", "events": events_for(played, velocities=VARIED)}, "c-five-finger-rh")
        self.assertEqual(s["right"], 8)
        self.assertEqual(s["mistakes"],
                         [{"kind": "wrong", "position": 4, "expected": "F4", "played": "E4", "at_s": 1.5}])

    def test_same_velocity_everywhere_hints_at_touch_response(self):
        s = analyze.summarize({"mode": "rec", "label": "c-five-finger-rh", "events": events_for(FIVE, vel=100)})
        self.assertIn("touch response", s["touch"]["note"])

    def test_melody_rhythm_uses_beats(self):
        pattern = analyze.load_patterns()["hot-cross-buns-rh"]
        onsets, t = [], 0.0
        for beats in pattern["beats"]:
            onsets.append(t)
            t += beats * 600                               # 100 BPM
        velocities = [70 + i % 3 for i in range(len(onsets))]
        events = events_for(pattern["notes"], onsets=onsets, hold=250, velocities=velocities)
        s = analyze.summarize({"mode": "rec", "label": "hot-cross-buns-rh", "events": events})
        self.assertEqual(s["accuracy"], 1.0)
        self.assertEqual(s["timing"]["tempo_bpm"], 100)
        self.assertEqual(s["timing"]["steadiness"], "very steady")

    def test_error_against_the_click(self):
        onsets = [1000 + i * 1000 for i in range(9)]
        onsets[2] += 200                                   # E4 is 200 ms late; tolerance is 150 ms at 60 BPM
        take = {"mode": "technique", "label": "c-five-finger-rh", "bpm": 60, "beat0": 1000,
                "events": events_for(FIVE, onsets=onsets, velocities=VARIED)}
        beat = analyze.summarize(take)["timing"]["vs_beat"]
        self.assertEqual(beat["off_beat"], [{"note": "E4", "position": 3, "ms": 200, "kind": "late"}])

    def test_empty_take(self):
        s = analyze.summarize({"mode": "rec", "label": "c-five-finger-rh", "events": []})
        self.assertEqual(s["right"], 0)
        self.assertIn("too few", s["timing"]["note"])
        self.assertIn("Notes:    0 of 9 right", analyze.render(s))


class Cards(unittest.TestCase):
    def test_note_drill_summary(self):
        cards = [{"target": "E4", "correct": True, "ms": 1200},
                 {"target": "F3", "correct": False, "ms": 2500},
                 {"target": "G4", "correct": True, "ms": 800},
                 {"target": "F3", "correct": True, "ms": 3500}]
        s = analyze.summarize({"mode": "notes", "label": "L1", "results": {"cards": cards}})
        self.assertEqual((s["cards"], s["right"], s["accuracy"]), (4, 3, 0.75))
        self.assertEqual(s["median_ms"], 1200)
        self.assertEqual(s["weakest"], ["F3"])
        self.assertIn("3 of 4 right", analyze.render(s))


class PatternsFile(unittest.TestCase):
    def test_every_pattern_is_consistent(self):
        patterns = analyze.load_patterns()
        self.assertGreaterEqual(len(patterns), 8)
        for name, pattern in patterns.items():
            with self.subTest(pattern=name):
                notes = [analyze.note_to_midi(n) for n in pattern["notes"]]
                self.assertEqual(len(pattern["fingers"]), len(notes))
                self.assertTrue(all(1 <= f <= 5 for f in pattern["fingers"]))
                self.assertEqual(len(pattern.get("beats", notes)), len(notes))
                self.assertIn(pattern["hand"], ("RH", "LH"))
                self.assertIn(pattern["kind"], ("technique", "melody"))


class CommandLine(unittest.TestCase):
    def test_patterns_listing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = analyze.main(["--patterns"])
        self.assertEqual(code, 0)
        self.assertIn("c-five-finger-rh", out.getvalue())


if __name__ == "__main__":
    unittest.main()
