#!/usr/bin/env python3
"""Analyze piano takes recorded by tools/rec or saved by the web app.

Examples:
  python3 tools/analyze.py last                     newest take; its label picks the pattern
  python3 tools/analyze.py last --expect "C4 D4 E4 F4 G4"
  python3 tools/analyze.py last --expect song:ode-to-joy-easy:R:1-4   song, hand, measures
  python3 tools/analyze.py sessions/<file>.json --json
  python3 tools/analyze.py --progress
  python3 tools/analyze.py --patterns

Middle C is C4 (MIDI 60). Yamaha manuals call middle C "C3".
Standard library only. server.py imports summarize(), so the browser and the
chat get the same numbers.
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT / "sessions"
PATTERNS_FILE = ROOT / "web" / "data" / "patterns.json"
MODES = ("explore", "notes", "technique", "chords", "songs", "rec")

CHORD_WINDOW_MS = 50   # onsets closer than this are one chord
DUPLICATE_MS = 5       # same key on two channels (Dual voice) within this is one key press

# Label bands: (upper limit, label). Values above the last limit get the "worst" label.
STEADINESS_BANDS = ((0.06, "very steady"), (0.12, "steady"), (0.20, "a bit uneven"))
EVENNESS_BANDS = ((6, "very even"), (12, "even"), (18, "a bit uneven"))


# ---------------------------------------------------------------- note names

_PITCH_CLASS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def note_to_midi(name: str) -> int:
    """'C4' -> 60, 'Bb3' -> 58, 'f#5' -> 78."""
    text = name.strip()
    letter, rest = text[:1].upper(), text[1:]
    if letter not in _PITCH_CLASS:
        raise ValueError(f"not a note name: {name!r} (use names like C4, F#3, Bb4)")
    shift = 0
    while rest[:1] in ("#", "b"):
        shift += 1 if rest[0] == "#" else -1
        rest = rest[1:]
    try:
        octave = int(rest)
    except ValueError:
        raise ValueError(f"not a note name: {name!r} (use names like C4, F#3, Bb4)") from None
    return (octave + 1) * 12 + _PITCH_CLASS[letter] + shift


def midi_to_name(number: int) -> str:
    return f"{_SHARP_NAMES[number % 12]}{number // 12 - 1}"


# ---------------------------------------------------------------- patterns

@dataclass
class Expected:
    title: str
    names: list[str]
    notes: list[int]
    beats: list[float]


def load_patterns() -> dict:
    try:
        return json.loads(PATTERNS_FILE.read_text())["patterns"]
    except FileNotFoundError:
        return {}


def resolve_expected(spec, patterns: dict | None = None) -> Expected | None:
    """spec: a pattern name, "song:<id>[:R|L][:<first>-<last>]", a string of note names, or a list of names."""
    if not spec:
        return None
    if isinstance(spec, str) and spec.startswith("song:"):
        return song_expected(spec)
    if patterns is None:
        patterns = load_patterns()
    if isinstance(spec, str) and spec in patterns:
        pattern = patterns[spec]
        names = list(pattern["notes"])
        beats = [float(b) for b in pattern.get("beats", [1] * len(names))]
        return Expected(pattern.get("title", spec), names, [note_to_midi(n) for n in names], beats)
    names = spec.replace(",", " ").split() if isinstance(spec, str) else [str(n) for n in spec]
    if not names:
        raise ValueError("no notes to expect")
    try:
        notes = [note_to_midi(n) for n in names]
    except ValueError as err:
        known = ", ".join(sorted(patterns)) or "(none)"
        raise ValueError(f"{err}. Pattern names: {known}") from None
    return Expected(" ".join(names), names, notes, [1.0] * len(names))


def song_expected(spec: str) -> Expected:
    """Notes of an imported song: song:<id>, then optional :R or :L and :<first>-<last> (printed measure numbers).

    Notes that start together (a chord) get 0 beats, so timing is judged from chord to chord.
    """
    import songs  # pyright: ignore[reportMissingImports]  # here, not at the top: songs.py imports this module

    fields = spec.split(":")
    song = songs.load(fields[1])
    hands, first, last = "RL", None, None
    for field in fields[2:]:
        if field.upper() in ("R", "L"):
            hands = field.upper()
        elif re.fullmatch(r"[^-]+-[^-]+", field):
            first, last = field.split("-")
        elif field:
            raise ValueError(f"not a hand (R, L) or measures (like 1-8): {field!r}")
    labels = [str(m["n"]) for m in song["measures"]]
    lo = labels.index(first) if first in labels else 0
    hi = labels.index(last) if last in labels else len(labels) - 1
    chosen = sorted((n for n in song["notes"] if n["hand"] in hands and lo <= n["m"] <= hi),
                    key=lambda n: (n["t"], n["midi"]))
    if not chosen:
        raise ValueError(f"{spec}: no notes for these hands and measures")
    beats = []
    for i, note in enumerate(chosen):
        after = [n["t"] for n in chosen[i + 1:i + 2]]
        beats.append(float(after[0] - note["t"]) if after else float(note["dur"]))
    hand_text = {"R": "right hand", "L": "left hand"}.get(hands, "both hands")
    title = f'{song["title"]} ({hand_text}, measures {labels[lo]}-{labels[hi]})'
    return Expected(title, [midi_to_name(n["midi"]) for n in chosen], [n["midi"] for n in chosen], beats)


# ---------------------------------------------------------------- events -> notes

@dataclass
class Note:
    onset: float     # ms from the start of the take
    offset: float
    pitch: int
    vel: int
    ch: int

    @property
    def name(self) -> str:
        return midi_to_name(self.pitch)


def pair_notes(events: list[dict]) -> list[Note]:
    """Join note-on and note-off events into notes, sorted by onset."""
    notes: list[Note] = []
    sounding: dict[tuple[int, int], Note] = {}
    end = 0.0
    for event in sorted(events, key=lambda e: float(e["t"])):
        t = float(event["t"])
        end = max(end, t)
        kind = event.get("type")
        if kind not in ("on", "off"):
            continue
        key = (int(event.get("ch", 1)), int(event["note"]))
        velocity = int(event.get("vel", 64))
        if kind == "on" and velocity > 0:
            if key in sounding:                  # its note-off was lost: end it here
                sounding.pop(key).offset = t
            note = Note(t, t, key[1], velocity, key[0])
            sounding[key] = note
            notes.append(note)
        else:                                    # note-off, or note-on with velocity 0
            note = sounding.pop(key, None)
            if note:
                note.offset = t
    for note in sounding.values():               # keys still down at the end
        note.offset = end
    return _drop_channel_twins(sorted(notes, key=lambda n: n.onset))


def _drop_channel_twins(notes: list[Note]) -> list[Note]:
    """Dual voice sends each key on two channels. Keep one copy."""
    kept: list[Note] = []
    for note in notes:
        twin = any(k.pitch == note.pitch and k.ch != note.ch and note.onset - k.onset <= DUPLICATE_MS
                   for k in kept[-8:])
        if not twin:
            kept.append(note)
    return kept


def group_onsets(notes: list[Note]) -> list[list[Note]]:
    """Notes that start within CHORD_WINDOW_MS of each other form one group (a chord)."""
    groups: list[list[Note]] = []
    for note in notes:
        if groups and note.onset - groups[-1][0].onset <= CHORD_WINDOW_MS:
            groups[-1].append(note)
        else:
            groups.append([note])
    return groups


def pedal_presses(events: list[dict]) -> int:
    presses, down = 0, False
    for event in sorted(events, key=lambda e: float(e["t"])):
        if event.get("type") == "cc" and event.get("cc") == 64:
            now_down = int(event.get("value", 0)) >= 64
            if now_down and not down:
                presses += 1
            down = now_down
    return presses


# ---------------------------------------------------------------- alignment

def align(expected: list[int], played: list[int]) -> list[tuple[str, int | None, int | None]]:
    """Match played notes to expected notes with the fewest edits (edit distance).

    Returns (kind, expected index, played index) steps in order.
    kind: "ok", "wrong" (another note played), "missed" (not played), "extra" (not expected).
    """
    n, m = len(expected), len(played)
    cost = [[0] * (m + 1) for _ in range(n + 1)]   # edits to turn expected[:i] into played[:j]
    for i in range(1, n + 1):
        cost[i][0] = i
    for j in range(1, m + 1):
        cost[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            change = 0 if expected[i - 1] == played[j - 1] else 1
            cost[i][j] = min(cost[i - 1][j - 1] + change, cost[i - 1][j] + 1, cost[i][j - 1] + 1)
    steps: list[tuple[str, int | None, int | None]] = []
    i, j = n, m
    while i or j:
        if i and j:
            same = expected[i - 1] == played[j - 1]
            if cost[i][j] == cost[i - 1][j - 1] + (0 if same else 1):
                steps.append(("ok" if same else "wrong", i - 1, j - 1))
                i, j = i - 1, j - 1
                continue
        if i and cost[i][j] == cost[i - 1][j] + 1:
            steps.append(("missed", i - 1, None))
            i -= 1
        else:
            steps.append(("extra", None, j - 1))
            j -= 1
    steps.reverse()
    return steps


# ---------------------------------------------------------------- performance

def analyze_performance(notes: list[Note], expected: Expected | None,
                        bpm: float | None = None, beat0: float | None = None) -> dict:
    """Notes, timing, touch and legato for one take."""
    result: dict = {"notes_played": len(notes)}
    if notes:
        result["length_s"] = round((max(n.offset for n in notes) - notes[0].onset) / 1000, 1)
    if expected is None:
        groups = group_onsets(notes)
        timed = [(i, group[0], group[0].name) for i, group in enumerate(groups)]
        beat_at = [float(i) for i in range(len(groups) + 1)]
        result["timing_assumes_equal_notes"] = True
    else:
        if 0 in expected.beats:   # the music has chords: order each played chord low to high, like the score
            notes = [n for group in group_onsets(notes) for n in sorted(group, key=lambda n: n.pitch)]
        steps = align(expected.notes, [n.pitch for n in notes])
        right = sum(kind == "ok" for kind, _, _ in steps)
        result["expected"] = {"title": expected.title, "count": len(expected.notes)}
        result["right"] = right
        result["accuracy"] = round(right / len(expected.notes), 3)
        result["mistakes"] = [_describe(step, expected, notes) for step in steps if step[0] != "ok"]
        # (expected index, note, name to show) for each note that took the place of an expected note
        timed = []
        for kind, ei, pi in steps:
            if kind in ("ok", "wrong") and ei is not None and pi is not None:
                timed.append((ei, notes[pi], expected.names[ei] if kind == "ok" else notes[pi].name))
        beat_at = _beat_positions(expected.beats)
    result["timing"] = _timing(timed, beat_at, bpm, beat0)
    result["touch"] = _touch(timed)
    result["legato"] = _legato([note for _, note, _ in timed])
    return result


def _beat_positions(beats: list[float]) -> list[float]:
    """Beat on which each expected note starts, plus the end."""
    positions = [0.0]
    for length in beats:
        positions.append(positions[-1] + length)
    return positions


def _describe(step, expected: Expected, notes: list[Note]) -> dict:
    kind, ei, pi = step
    out: dict = {"kind": kind}
    if ei is not None:
        out["position"] = ei + 1
        out["expected"] = expected.names[ei]
    if pi is not None:
        out["played"] = notes[pi].name
        out["at_s"] = round(notes[pi].onset / 1000, 2)
    return out


def _label(value: float, bands, worst: str) -> str:
    for limit, label in bands:
        if value <= limit:
            return label
    return worst


def _timing(timed, beat_at, bpm=None, beat0=None) -> dict:
    """Tempo, steadiness, drift and pauses. timed: (expected index, note, name) in playing order."""
    per_beat: list[float] = []   # ms per beat between neighbouring notes
    later = []                   # (note, name, beats) for the second note of each pair
    for (i1, n1, _), (i2, n2, name2) in zip(timed, timed[1:]):
        beats = beat_at[i2] - beat_at[i1]
        if beats > 0 and n2.onset > n1.onset:
            per_beat.append((n2.onset - n1.onset) / beats)
            later.append((n2, name2, beats))
    if len(per_beat) < 2:
        return {"note": "too few notes to judge timing"}
    median = statistics.median(per_beat)
    pauses, regular = [], []
    for ms, (note, name, beats) in zip(per_beat, later):
        extra = (ms - median) * beats
        if ms > 1.4 * median and extra > 150:
            pauses.append({"before": name, "extra_s": round(extra / 1000, 2), "at_s": round(note.onset / 1000, 2)})
        else:
            regular.append(ms)
    # Pauses are reported on their own, so steadiness and drift use the other intervals.
    basis = regular if len(regular) >= 2 else per_beat
    spread = statistics.pstdev(basis) / statistics.fmean(basis)
    out: dict = {
        "tempo_bpm": round(60000 / median),
        "spread_pct": round(spread * 100),
        "steadiness": _label(spread, STEADINESS_BANDS, "uneven"),
        "pauses_left_out": len(per_beat) - len(basis),
        "drift": None,
        "drift_pct": None,
        "hesitations": sorted(pauses, key=lambda p: -p["extra_s"])[:3],
    }
    if len(basis) >= 6:   # fewer intervals give a noisy drift
        half = len(basis) // 2
        first, second = statistics.median(basis[:half]), statistics.median(basis[half:])
        drift = (second - first) / first          # > 0: the beats got longer, so the tempo fell
        out["drift_pct"] = round(drift * 100)
        out["drift"] = "speeding up" if drift <= -0.05 else "slowing down" if drift >= 0.05 else "no drift"
    if bpm and beat0 is not None:
        out["vs_beat"] = _vs_beat(timed, beat_at, float(bpm), float(beat0))
    return out


def _vs_beat(timed, beat_at, bpm: float, beat0: float) -> dict:
    """Error of each note against the click. beat0: ms of the first beat of the pattern."""
    beat_ms = 60000 / bpm
    tolerance = 0.15 * beat_ms
    errors, off = [], []
    for i, note, name in timed:
        error = note.onset - (beat0 + beat_at[i] * beat_ms)
        errors.append(error)
        if abs(error) > tolerance:
            off.append({"note": name, "position": i + 1, "ms": round(error), "kind": "late" if error > 0 else "early"})
    return {
        "mean_ms": round(statistics.fmean(errors)),        # > 0: late on average
        "mean_abs_ms": round(statistics.fmean(abs(e) for e in errors)),
        "tolerance_ms": round(tolerance),
        "off_beat": off,
    }


def _touch(timed) -> dict:
    """How hard each key went down (velocity 1-127) and how even that was."""
    velocities = [note.vel for _, note, _ in timed]
    if len(velocities) < 3:
        return {"note": "too few notes to judge touch"}
    if len(set(velocities)) == 1:
        return {"note": f"every note has velocity {velocities[0]}: touch response may be off on the keyboard"}
    mean, spread = statistics.fmean(velocities), statistics.pstdev(velocities)
    limit = max(12.0, 1.5 * spread)
    outliers = [{"note": name, "diff": round(note.vel - mean)}
                for _, note, name in timed if abs(note.vel - mean) > limit]
    return {
        "mean": round(mean),
        "spread": round(spread),
        "evenness": _label(spread, EVENNESS_BANDS, "uneven"),
        "outliers": sorted(outliers, key=lambda o: -abs(o["diff"]))[:3],
    }


def _legato(notes: list[Note]) -> dict:
    """Gap between the end of one note and the start of the next (negative: overlap)."""
    gaps = [b.onset - a.offset for a, b in zip(notes, notes[1:]) if b.onset > a.onset]
    if len(gaps) < 2:
        return {"note": "too few notes to judge legato"}
    detached = sum(gap > 60 for gap in gaps)
    overlapping = sum(gap < -120 for gap in gaps)
    if detached > len(gaps) / 2:
        verdict = "detached: hold each key until the next key goes down"
    elif overlapping > len(gaps) * 0.3:
        verdict = "overlapping: lift each finger as the next key goes down"
    else:
        verdict = "smooth"
    return {"median_gap_ms": round(statistics.median(gaps)), "detached": detached,
            "overlapping": overlapping, "verdict": verdict}


# ---------------------------------------------------------------- drills with cards

def summarize_cards(cards: list[dict]) -> dict:
    """Note-reading and chord drills. One card = one target: {target, correct, ms}."""
    if not cards:
        return {"cards": 0, "note": "no cards"}
    right = [c for c in cards if c.get("correct")]
    answer_ms = [c["ms"] for c in right if c.get("ms") is not None]
    by_target: dict[str, list[dict]] = {}
    for card in cards:
        by_target.setdefault(str(card.get("target")), []).append(card)
    ranked = []
    for target, group in by_target.items():
        misses = sum(not c.get("correct") for c in group)
        slowest = max((c.get("ms") or 0) for c in group)
        ranked.append((misses, slowest, target))
    ranked.sort(reverse=True)
    return {
        "cards": len(cards),
        "right": len(right),
        "accuracy": round(len(right) / len(cards), 3),
        "median_ms": round(statistics.median(answer_ms)) if answer_ms else None,
        "weakest": [target for misses, slowest, target in ranked[:3] if misses or slowest > 3000],
    }


# ---------------------------------------------------------------- songs (wait mode)

def summarize_steps(results: dict) -> dict:
    """Song practice in wait mode. One step = the notes that start together: {m, notes, wrong, ms}.

    m is the printed measure number, wrong the keys pressed that are not in the step,
    ms the time from the step's start until all its notes were played.
    """
    steps = results.get("steps") or []
    if not steps:
        return {"steps": 0, "note": "no steps played"}
    clean = sum(not s.get("wrong") for s in steps)
    times = [s["ms"] for s in steps if isinstance(s.get("ms"), (int, float))]
    median = statistics.median(times) if times else None
    wrong_by_measure: dict[str, int] = {}
    for step in steps:
        measure = str(step.get("m"))
        wrong_by_measure[measure] = wrong_by_measure.get(measure, 0) + len(step.get("wrong") or [])
    hardest = [m for m, wrong in sorted(wrong_by_measure.items(), key=lambda item: -item[1]) if wrong][:3]
    slow = []
    if median is not None:
        slow = [{"measure": str(s.get("m")), "notes": list(s.get("notes") or []), "ms": round(s["ms"])}
                for s in steps if isinstance(s.get("ms"), (int, float)) and s["ms"] > max(2 * median, 1500)]
        slow = sorted(slow, key=lambda spot: -spot["ms"])[:3]
    return {
        "steps": len(steps),
        "clean": clean,
        "accuracy": round(clean / len(steps), 3),
        "wrong_notes": sum(len(s.get("wrong") or []) for s in steps),
        "median_ms": round(median) if median is not None else None,
        "hardest_measures": hardest,
        "slow_spots": slow,
        "hands": results.get("hands"),
        "measures": [results.get("from"), results.get("to")],
    }


# ---------------------------------------------------------------- whole take

def summarize(take: dict, expect=None) -> dict:
    """Summary of one take. expect (pattern name, song spec or note names) overrides the take's own."""
    mode = take.get("mode", "rec")
    out: dict = {"mode": mode, "label": take.get("label"), "started_at": take.get("started_at")}
    if mode in ("notes", "chords"):
        out.update(summarize_cards((take.get("results") or {}).get("cards", [])))
        return out
    if mode == "songs":
        out.update(summarize_steps(take.get("results") or {}))
        return out
    events = take.get("events", [])
    spec = expect or take.get("expected") or _pattern_named(take.get("label"))
    expected = resolve_expected(spec)
    out.update(analyze_performance(pair_notes(events), expected, take.get("bpm"), take.get("beat0")))
    out["pedal_presses"] = pedal_presses(events)
    return out


def _pattern_named(label) -> str | None:
    return label if label and label in load_patterns() else None


# ---------------------------------------------------------------- text output

def render(s: dict) -> str:
    when = (s.get("started_at") or "")[:16].replace("T", " ")
    head = [str(x) for x in (when, s.get("mode"), s.get("label")) if x]
    if "notes_played" in s:
        head.append(f'{s["notes_played"]} notes')
    if s.get("length_s") is not None:
        head.append(f'{s["length_s"]} s')
    lines = ["Take:     " + " · ".join(head)]

    if s.get("mode") in ("notes", "chords"):
        if not s.get("cards"):
            return "\n".join(lines + ["Cards:    none"])
        text = f'{s["right"]} of {s["cards"]} right ({s["accuracy"]:.0%})'
        if s.get("median_ms"):
            text += f' · median answer {s["median_ms"] / 1000:.1f} s'
        lines.append("Cards:    " + text)
        if s.get("weakest"):
            lines.append("Weakest:  " + ", ".join(s["weakest"]))
        return "\n".join(lines)

    if s.get("mode") == "songs":
        if not s.get("steps"):
            return "\n".join(lines + ["Steps:    none"])
        hands = {"R": "right hand", "L": "left hand", "RL": "both hands"}.get(s.get("hands") or "", "")
        first, last = s.get("measures") or [None, None]
        if hands or first:
            lines.append("Practice: " + ", ".join(x for x in (hands, first and f"measures {first}-{last}") if x))
        text = f'{s["clean"]} of {s["steps"]} steps right the first time ({s["accuracy"]:.0%})'
        if s.get("median_ms"):
            text += f' · median {s["median_ms"] / 1000:.1f} s per step'
        lines.append("Steps:    " + text)
        if s.get("wrong_notes"):
            lines.append(f'Wrong:    {s["wrong_notes"]} wrong key{"s" if s["wrong_notes"] != 1 else ""}'
                         + (f' · most in measure{"s" if len(s["hardest_measures"]) > 1 else ""} '
                            + ", ".join(s["hardest_measures"]) if s.get("hardest_measures") else ""))
        for spot in s.get("slow_spots", []):
            lines.append(f'Slow:     measure {spot["measure"]} ({" ".join(spot["notes"])}): {spot["ms"] / 1000:.1f} s')
        return "\n".join(lines)

    if s.get("expected"):
        exp = s["expected"]
        lines.append(f'Exercise: {exp["title"]} ({exp["count"]} notes)')
        lines.append(f'Notes:    {s["right"]} of {exp["count"]} right ({s["accuracy"]:.0%})')
        for mistake in s["mistakes"][:6]:
            lines.append("          - " + _mistake_text(mistake))
        if len(s["mistakes"]) > 6:
            lines.append(f'          - and {len(s["mistakes"]) - 6} more')

    timing = s.get("timing", {})
    if "tempo_bpm" in timing:
        left_out = timing.get("pauses_left_out", 0)
        text = (f'about {timing["tempo_bpm"]} BPM · {timing["steadiness"]} (spread {timing["spread_pct"]}%'
                + (f' without the pause{"s" if left_out > 1 else ""} below' if left_out else "") + ")")
        if timing.get("drift") and timing["drift"] != "no drift":
            text += f' · {timing["drift"]} ({abs(timing["drift_pct"])}%)'
        if s.get("timing_assumes_equal_notes"):
            text += " · assumes equal note lengths"
        lines.append("Timing:   " + text)
        for pause in timing["hesitations"]:
            lines.append(f'          - pause before {pause["before"]}: +{pause["extra_s"]:.2f} s (at {pause["at_s"]:.1f} s)')
        beat = timing.get("vs_beat")
        if beat:
            lean = "late" if beat["mean_ms"] > 0 else "early"
            lines.append(f'On beat:  {abs(beat["mean_ms"])} ms {lean} on average · '
                         f'{len(beat["off_beat"])} notes outside ±{beat["tolerance_ms"]} ms')
            for item in beat["off_beat"][:4]:
                lines.append(f'          - note {item["position"]} {item["note"]}: {abs(item["ms"])} ms {item["kind"]}')
    elif timing.get("note"):
        lines.append("Timing:   " + timing["note"])

    touch = s.get("touch", {})
    if "mean" in touch:
        text = f'velocity {touch["mean"]} ± {touch["spread"]} · {touch["evenness"]}'
        if touch["outliers"]:
            text += " · " + ", ".join(
                f'{o["note"]} {"louder" if o["diff"] > 0 else "softer"} ({o["diff"]:+d})' for o in touch["outliers"])
        lines.append("Touch:    " + text)
    elif touch.get("note"):
        lines.append("Touch:    " + touch["note"])

    legato = s.get("legato", {})
    if "verdict" in legato:
        lines.append(f'Legato:   {legato["verdict"]} (median gap {legato["median_gap_ms"]} ms)')
    if "pedal_presses" in s:
        lines.append("Pedal:    " + (f'pressed {s["pedal_presses"]} times' if s["pedal_presses"] else "not used"))
    return "\n".join(lines)


def _mistake_text(m: dict) -> str:
    at = f' at {m["at_s"]:.2f} s' if "at_s" in m else ""
    if m["kind"] == "wrong":
        return f'note {m["position"]}: expected {m["expected"]}, played {m["played"]}{at}'
    if m["kind"] == "missed":
        return f'note {m["position"]}: {m["expected"]} was not played'
    return f'extra note {m["played"]}{at}'


# ---------------------------------------------------------------- progress

def progress(mode: str | None = None, per_label: int = 8) -> str:
    """Results over time, grouped by mode and label."""
    rows: dict[str, list[str]] = {}
    for path in sorted(SESSIONS_DIR.glob("*.json")):
        try:
            summary = summarize(json.loads(path.read_text()))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if mode and summary["mode"] != mode:
            continue
        stamp = path.name[:15]
        parts = [f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]} {stamp[9:11]}:{stamp[11:13]}"]
        if summary.get("accuracy") is not None:
            parts.append(f'{summary["accuracy"]:.0%} right')
        timing = summary.get("timing") or {}
        if "tempo_bpm" in timing:
            parts.append(f'{timing["tempo_bpm"]} BPM, {timing["steadiness"]}')
        if summary.get("median_ms"):
            parts.append(f'{"step" if summary["mode"] == "songs" else "answer"} {summary["median_ms"] / 1000:.1f} s')
        rows.setdefault(f'{summary["mode"]}: {summary.get("label") or "-"}', []).append(" · ".join(parts))
    if not rows:
        return "No takes yet in sessions/."
    lines = []
    for key in sorted(rows):
        lines.append(key)
        lines.extend("  " + row for row in rows[key][-per_label:])
    return "\n".join(lines)


# ---------------------------------------------------------------- command line

def newest_take() -> Path:
    takes = sorted(SESSIONS_DIR.glob("*.json"))
    if not takes:
        raise ValueError("no takes in sessions/ yet; record one with tools/rec")
    return takes[-1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze piano takes. Middle C is C4 (MIDI 60).")
    parser.add_argument("take", nargs="?", help='take file, or "last" for the newest take')
    parser.add_argument("--expect", help='pattern name, song:<id>[:R|L][:1-8], or note names like "C4 D4 E4"')
    parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    parser.add_argument("--progress", action="store_true", help="show results over time")
    parser.add_argument("--mode", choices=MODES, help="with --progress: show only this mode")
    parser.add_argument("--patterns", action="store_true", help="list the exercise names")
    args = parser.parse_args(argv)

    if args.patterns:
        for name, pattern in sorted(load_patterns().items()):
            print(f'{name:28} {pattern.get("title", "")}')
        return 0
    if args.progress:
        print(progress(args.mode))
        return 0
    if not args.take:
        parser.error('give a take file, or "last"')
    try:
        path = newest_take() if args.take == "last" else Path(args.take)
        summary = summarize(json.loads(path.read_text()), args.expect)
    except (OSError, ValueError) as err:
        print(f"analyze: {err}", file=sys.stderr)
        return 1
    summary["file"] = str(path)
    print(json.dumps(summary, indent=2) if args.json else render(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
