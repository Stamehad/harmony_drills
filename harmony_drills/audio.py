from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess

from mido import Message, MetaMessage, MidiFile, MidiTrack, bpm2tempo

from harmony_drills.drill_engine import ActiveSession, Exercise
from harmony_drills.theory import context_scale_notes, tonic_reference_note


@dataclass(frozen=True)
class Timing:
    bpm: int = 88
    scale_note_beats: float = 0.65
    full_gap_beats: float = 0.95
    chord_duration_beats: float = 1.45
    chord_gap_beats: float = 0.35


class AudioRenderer:
    def __init__(self, soundfont_path: Path, fluidsynth_bin: str = "fluidsynth") -> None:
        self.soundfont_path = soundfont_path
        self.fluidsynth_bin = fluidsynth_bin
        self.timing = Timing()

    def render_session(self, session: ActiveSession) -> None:
        session.runtime_dir.mkdir(parents=True, exist_ok=True)
        context_notes = context_scale_notes(session.key_pc)
        context_midi = self._session_context_notes(context_notes)
        context_path = session.runtime_dir / "context.wav"
        tonic_path = session.runtime_dir / "tonic.wav"
        self._render_clip(context_midi, context_path)
        self._render_clip(self._tonic_reference_notes(session.key_pc), tonic_path)
        for exercise in session.exercises:
            sequence_path = session.runtime_dir / f"exercise_{exercise.index:03d}_sequence.wav"
            full_path = session.runtime_dir / f"exercise_{exercise.index:03d}_full.wav"
            self._render_clip(self._exercise_sequence_notes(exercise), sequence_path)
            self._render_clip(self._full_prompt_notes(context_notes, exercise), full_path)
            exercise.audio_files = {
                "context": "context.wav",
                "tonic": "tonic.wav",
                "sequence": sequence_path.name,
                "full": full_path.name,
            }

    def _session_context_notes(self, context_notes: list[int]) -> list[dict]:
        notes = []
        for index, note in enumerate(context_notes):
            notes.append(
                {
                    "start": index * self.timing.scale_note_beats,
                    "duration": self.timing.scale_note_beats * 0.88,
                    "note": note,
                    "velocity": 82,
                }
            )
        return notes

    def _exercise_sequence_notes(self, exercise: Exercise) -> list[dict]:
        notes = []
        for index, chord in enumerate(exercise.chords):
            start = index * (self.timing.chord_duration_beats + self.timing.chord_gap_beats)
            for note_index, note in enumerate(chord.notes):
                velocity = 80 if note_index == 0 else 92
                notes.append(
                    {
                        "start": start,
                        "duration": self.timing.chord_duration_beats,
                        "note": note,
                        "velocity": velocity,
                    }
                )
        return notes

    def _tonic_reference_notes(self, key_pc: int) -> list[dict]:
        tonic = tonic_reference_note(key_pc)
        return [
            {
                "start": 0,
                "duration": self.timing.chord_duration_beats * 1.1,
                "note": tonic,
                "velocity": 90,
            }
        ]

    def _full_prompt_notes(self, context_notes: list[int], exercise: Exercise) -> list[dict]:
        notes = self._session_context_notes(context_notes)
        offset = len(context_notes) * self.timing.scale_note_beats + self.timing.full_gap_beats
        for item in self._exercise_sequence_notes(exercise):
            notes.append({**item, "start": item["start"] + offset})
        return notes

    def _render_clip(self, notes: list[dict], wav_path: Path) -> None:
        midi_path = wav_path.with_suffix(".mid")
        self._write_midi(notes, midi_path)
        command = [
            self.fluidsynth_bin,
            "-ni",
            "-F",
            str(wav_path),
            "-r",
            "44100",
            str(self.soundfont_path),
            str(midi_path),
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        try:
            midi_path.unlink(missing_ok=True)
        finally:
            if result.returncode != 0:
                raise RuntimeError(result.stderr.strip() or result.stdout.strip())

    def _write_midi(self, notes: list[dict], midi_path: Path) -> None:
        midi = MidiFile(ticks_per_beat=480)
        track = MidiTrack()
        midi.tracks.append(track)
        track.append(MetaMessage("set_tempo", tempo=bpm2tempo(self.timing.bpm), time=0))
        track.append(Message("program_change", program=0, time=0))

        scheduled = []
        for note in notes:
            start = round(note["start"] * midi.ticks_per_beat)
            end = round((note["start"] + note["duration"]) * midi.ticks_per_beat)
            scheduled.append((start, 1, Message("note_on", note=note["note"], velocity=note["velocity"], time=0)))
            scheduled.append((end, 0, Message("note_off", note=note["note"], velocity=0, time=0)))

        scheduled.sort(key=lambda item: (item[0], item[1]))
        previous_tick = 0
        for tick, _, message in scheduled:
            message.time = tick - previous_tick
            track.append(message)
            previous_tick = tick
        midi.save(midi_path)
