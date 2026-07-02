from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import random

from harmony_drills.theory import (
    ChordSpec,
    build_chord_spec,
    choose_pitch_for_pc,
    chord_root_pc,
    key_name_to_pc,
)

VOICING_PATTERNS = {
    "major": (
        (12, 16, 19, 24),
        (7, 12, 16, 19),
        (4, 7, 12, 16),
        (12, 19, 24, 28),
    ),
    "minor": (
        (12, 15, 19, 24),
        (7, 12, 15, 19),
        (3, 7, 12, 15),
        (12, 19, 24, 27),
    ),
    "diminished": (
        (12, 15, 18, 24),
        (6, 12, 15, 18),
        (3, 6, 12, 15),
        (12, 18, 24, 27),
    ),
    "major7": (
        (12, 16, 19, 23),
        (7, 11, 16, 19),
        (11, 16, 19, 24),
        (4, 7, 11, 16),
    ),
    "minor7": (
        (12, 15, 19, 22),
        (7, 10, 15, 19),
        (10, 15, 19, 24),
        (3, 7, 10, 15),
    ),
    "dominant7": (
        (12, 16, 19, 22),
        (7, 10, 16, 19),
        (10, 16, 19, 24),
        (4, 7, 10, 16),
    ),
    "half-diminished7": (
        (12, 15, 18, 22),
        (6, 10, 15, 18),
        (10, 15, 18, 24),
        (3, 6, 10, 15),
    ),
}


@dataclass
class SessionSettings:
    key_choice: str
    exercise_count: int
    sequence_length: int
    allowed_degrees: list[int]
    include_sevenths: bool
    instrument: str = "piano"


@dataclass
class ChordEvent:
    spec: ChordSpec
    notes: list[int]


@dataclass
class Exercise:
    index: int
    chords: list[ChordEvent]
    expected_answers: list[str]
    audio_files: dict[str, str] = field(default_factory=dict)


@dataclass
class ActiveSession:
    session_id: int
    key_name: str
    key_pc: int
    settings: SessionSettings
    exercises: list[Exercise]
    runtime_dir: Path
    current_index: int = 0


def parse_settings(payload: dict) -> SessionSettings:
    allowed_degrees = sorted({int(value) for value in payload["allowedDegrees"]})
    if not allowed_degrees:
        raise ValueError("At least one scale degree must be enabled.")
    sequence_length = int(payload["sequenceLength"])
    exercise_count = int(payload["exerciseCount"])
    if not 1 <= sequence_length <= 8:
        raise ValueError("Sequence length must be between 1 and 8.")
    if not 1 <= exercise_count <= 200:
        raise ValueError("Exercise count must be between 1 and 200.")
    return SessionSettings(
        key_choice=str(payload["keyChoice"]),
        exercise_count=exercise_count,
        sequence_length=sequence_length,
        allowed_degrees=allowed_degrees,
        include_sevenths=bool(payload["includeSevenths"]),
    )


class DrillEngine:
    def __init__(self) -> None:
        self.random = random.Random()

    def choose_key_name(self, key_choice: str) -> str:
        if key_choice == "random":
            names = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
            return self.random.choice(names)
        return key_choice

    def generate_session(
        self,
        session_id: int,
        settings: SessionSettings,
        runtime_dir: Path,
        *,
        key_name: str | None = None,
    ) -> ActiveSession:
        key_name = key_name or self.choose_key_name(settings.key_choice)
        key_pc = key_name_to_pc(key_name)
        exercises = [
            self._generate_exercise(index=index, key_pc=key_pc, settings=settings)
            for index in range(settings.exercise_count)
        ]
        return ActiveSession(
            session_id=session_id,
            key_name=key_name,
            key_pc=key_pc,
            settings=settings,
            exercises=exercises,
            runtime_dir=runtime_dir,
        )

    def _generate_exercise(self, *, index: int, key_pc: int, settings: SessionSettings) -> Exercise:
        previous_top: int | None = None
        previous_degree: int | None = None
        chords: list[ChordEvent] = []
        for _ in range(settings.sequence_length):
            degree = self._choose_degree(settings.allowed_degrees, previous_degree)
            is_seventh = settings.include_sevenths and self.random.random() < 0.45
            spec = build_chord_spec(degree, is_seventh)
            root_pc = chord_root_pc(key_pc, degree)
            bass = choose_pitch_for_pc(root_pc, target=43, low=36, high=47)
            pattern = self._choose_voicing_pattern(spec.quality, bass, previous_top)
            notes = [bass, *[bass + interval for interval in pattern]]
            previous_degree = degree
            previous_top = notes[-1]
            chords.append(ChordEvent(spec=spec, notes=notes))
        return Exercise(
            index=index,
            chords=chords,
            expected_answers=[chord.spec.label for chord in chords],
        )

    def _choose_degree(self, allowed_degrees: list[int], previous_degree: int | None) -> int:
        if previous_degree is None or len(allowed_degrees) == 1:
            return self.random.choice(allowed_degrees)
        candidates = [degree for degree in allowed_degrees if degree != previous_degree]
        return self.random.choice(candidates)

    def _choose_voicing_pattern(self, quality: str, bass: int, previous_top: int | None) -> tuple[int, ...]:
        options = VOICING_PATTERNS[quality]
        if previous_top is None:
            return self.random.choice(options)
        ranked = sorted(
            options,
            key=lambda pattern: (
                0 if abs((bass + pattern[-1]) - previous_top) <= 2 else 1,
                abs((bass + pattern[-1]) - previous_top),
                self.random.random(),
            ),
        )
        return ranked[0]
