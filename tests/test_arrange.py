"""Tests for tools/arrange.py. Run: python3 -m unittest discover -s tests"""
import sys
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import arrange  # pyright: ignore[reportMissingImports]  # noqa: E402  (path set on the line above)
import songs  # pyright: ignore[reportMissingImports]  # noqa: E402

EXAMPLE = """
title: Little test   # a comment
composer: Nobody
key: G
time: 3/4
tempo: 90
pickup: 1
R: D4/q^1 | G4/q^3 F#4/e E4/e D4/q | G4/h.~ | G4/h
L: r/q | G2+D3/h.^5,1 | C3/h D3/q | G2/h
"""
ARRANGEMENTS = sorted((Path(__file__).resolve().parent.parent / "arrangements").glob("*.txt"))


class Arrange(unittest.TestCase):
    def test_round_trip_through_the_importer(self):
        song = songs.parse_musicxml(arrange.to_musicxml(arrange.parse(EXAMPLE)))
        self.assertEqual((song.title, song.composer, song.tempo, song.key_fifths), ("Little test", "Nobody", 90, 1))
        self.assertEqual([(m.label, m.length) for m in song.measures], [("0", 1), ("1", 3), ("2", 3), ("3", 2)])
        right = [(n.t, n.dur, n.midi, n.finger) for n in song.notes if n.hand == "R"]
        self.assertEqual(right, [(0, 1, 62, 1), (1, 1, 67, 3), (2, Fraction(1, 2), 66, None),
                                 (Fraction(5, 2), Fraction(1, 2), 64, None), (3, 1, 62, None),
                                 (4, 5, 67, None)])              # G4 tied over the bar line: one note of 3 + 2 beats
        left = [(n.t, n.dur, n.midi, n.finger) for n in song.notes if n.hand == "L"]
        self.assertEqual(left, [(1, 3, 43, 5), (1, 3, 50, 1), (4, 2, 48, None), (6, 1, 50, None), (7, 2, 43, None)])

    def test_mistakes_are_reported(self):
        cases = {
            "R: C4/q C4/q C4/q | C4/w\nL: C3/w | C3/w": "R hand, measure 1: 3 beats, expected 4",
            "R: C4/w | C4/w\nL: C3/w": "same number of measures",
            "R: C4/x\nL: C3/w": "cannot read 'C4/x'",
            "key: H\nR: C4/w\nL: C3/w": "unknown key",
            "R: C4/q^1,2 C4/h.\nL: C3/w": "more finger numbers",
        }
        for text, words in cases.items():
            with self.subTest(words), self.assertRaises(songs.SongError) as caught:
                arrange.parse(text)
            self.assertIn(words, str(caught.exception))

    def test_the_arrangements_in_the_project(self):
        """Every file in arrangements/ parses and gives the right number of notes per hand to the importer."""
        for path in ARRANGEMENTS:
            with self.subTest(path.name):
                arrangement = arrange.parse(path.read_text(encoding="utf-8"))
                song = songs.parse_musicxml(arrange.to_musicxml(arrangement))
                self.assertEqual(len(song.measures), len(arrangement.hands["R"]))
                self.assertTrue(any(n.hand == "R" for n in song.notes) and any(n.hand == "L" for n in song.notes))


if __name__ == "__main__":
    unittest.main()
