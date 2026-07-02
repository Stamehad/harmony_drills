from __future__ import annotations

from dataclasses import dataclass

KEY_NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
KEY_NAME_TO_PC = {name: index for index, name in enumerate(KEY_NAMES)}
MAJOR_SCALE_OFFSETS = (0, 2, 4, 5, 7, 9, 11)

TRIAD_QUALITIES = {
    1: "major",
    2: "minor",
    3: "minor",
    4: "major",
    5: "major",
    6: "minor",
    7: "diminished",
}

SEVENTH_QUALITIES = {
    1: "major7",
    2: "minor7",
    3: "minor7",
    4: "major7",
    5: "dominant7",
    6: "minor7",
    7: "half-diminished7",
}


@dataclass(frozen=True)
class ChordSpec:
    degree: int
    label: str
    is_seventh: bool
    quality: str


def key_name_to_pc(name: str) -> int:
    return KEY_NAME_TO_PC[name]


def pc_to_key_name(pc: int) -> str:
    return KEY_NAMES[pc % 12]


def choose_pitch_for_pc(pc: int, *, target: int, low: int, high: int) -> int:
    candidates = []
    for octave in range(-1, 10):
        pitch = pc + octave * 12
        if low <= pitch <= high:
            candidates.append(pitch)
    return min(candidates, key=lambda pitch: abs(pitch - target))


def build_chord_spec(degree: int, is_seventh: bool) -> ChordSpec:
    quality = SEVENTH_QUALITIES[degree] if is_seventh else TRIAD_QUALITIES[degree]
    return ChordSpec(
        degree=degree,
        label=str(degree),
        is_seventh=is_seventh,
        quality=quality,
    )


def chord_root_pc(key_pc: int, degree: int) -> int:
    return (key_pc + MAJOR_SCALE_OFFSETS[degree - 1]) % 12


def context_scale_notes(key_pc: int) -> list[int]:
    tonic = choose_pitch_for_pc(key_pc, target=47, low=41, high=52)
    notes = [tonic + offset for offset in MAJOR_SCALE_OFFSETS]
    notes.append(tonic + 12)
    return notes


def tonic_reference_note(key_pc: int) -> int:
    return choose_pitch_for_pc(key_pc, target=47, low=41, high=52)
