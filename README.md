# Harmony Drills

Local ear-training practice for recognizing diatonic chords in tonal context.

## Current scope

- Major-key practice sessions
- Ascending scale as the tonal context
- Piano playback rendered from `GM.sf2` via `fluidsynth`
- Keyboard-only answers
- Fixed key per practice session
- Configurable drill count, sequence length, allowed degrees, and optional diatonic sevenths
- Persistent local stats in SQLite

## Work In Progress

- Additional instruments, especially guitar and sustained strings
- Non-diatonic chord vocabulary
- More chord extensions beyond diatonic sevenths
- Inversions
- Broader harmonic movement, including future support for modulation

## Requirements

- Python 3.12+
- `fluidsynth` installed and available on `PATH`
- `GM.sf2` in the repository root

## Run

```bash
python3 app.py
```

Then open [http://127.0.0.1:8123](http://127.0.0.1:8123).

## Keyboard flow

- Type `1`-`7` into the chord boxes
- `Left` / `Right` arrows move between boxes
- `Backspace` on an empty box moves left
- `C` replays the scale
- `T` replays the tonic
- `R` replays the chord sequence
- `Space` replays the full prompt

## Notes

- Practice audio is pre-rendered when a practice session starts so playback and retries stay immediate.
- Stats are stored in `data/harmony_drills.sqlite3`.
