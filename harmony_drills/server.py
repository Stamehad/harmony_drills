from __future__ import annotations

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from harmony_drills.audio import AudioRenderer
from harmony_drills.drill_engine import ActiveSession, DrillEngine, parse_settings
from harmony_drills.storage import Storage
from harmony_drills.theory import KEY_NAMES

ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = ROOT / "harmony_drills" / "static"
DATA_DIR = ROOT / "data"
RUNTIME_DIR = ROOT / "runtime" / "sessions"
SOUNDFONT_PATH = ROOT / "GM.sf2"


class AppState:
    def __init__(self) -> None:
        self.storage = Storage(DATA_DIR / "harmony_drills.sqlite3")
        self.engine = DrillEngine()
        self.renderer = AudioRenderer(SOUNDFONT_PATH)
        self.active_session: ActiveSession | None = None

    def bootstrap_payload(self) -> dict[str, Any]:
        return {
            "defaults": {
                "keyChoice": "random",
                "exerciseCount": 20,
                "sequenceLength": 3,
                "allowedDegrees": [1, 2, 3, 4, 5, 6, 7],
                "includeSevenths": False,
            },
            "keys": ["random", *KEY_NAMES],
            "aggregateStats": self.storage.aggregate_degree_stats(),
        }

    def start_session(self, payload: dict[str, Any]) -> dict[str, Any]:
        settings = parse_settings(payload)
        key_name = self.engine.choose_key_name(settings.key_choice)
        session_id = self.storage.create_session(settings, key_name)
        runtime_dir = RUNTIME_DIR / str(session_id)
        if self.active_session is not None:
            self.storage.complete_session(self.active_session.session_id, status="abandoned")
        session = self.engine.generate_session(
            session_id,
            settings,
            runtime_dir,
            key_name=key_name,
        )
        self.renderer.render_session(session)
        self.active_session = session
        return self._session_payload(session, session.exercises[0])

    def submit_answer(self, answers: list[str]) -> dict[str, Any]:
        if self.active_session is None:
            raise ValueError("No active session.")
        exercise = self.active_session.exercises[self.active_session.current_index]
        normalized = [value.strip() for value in answers]
        if len(normalized) != len(exercise.expected_answers):
            raise ValueError("Answer length does not match the exercise.")
        correct_mask = [
            normalized[index] == exercise.expected_answers[index]
            for index in range(len(exercise.expected_answers))
        ]
        self.storage.log_attempt(
            session_id=self.active_session.session_id,
            exercise_index=exercise.index,
            answers=normalized,
            expected=exercise.expected_answers,
            correct_mask=correct_mask,
        )
        if all(correct_mask):
            self.active_session.current_index += 1
            if self.active_session.current_index >= len(self.active_session.exercises):
                self.storage.complete_session(self.active_session.session_id, status="completed")
                summary = self.storage.session_summary(self.active_session.session_id)
                payload = {
                    "status": "completed",
                    "correctMask": correct_mask,
                    "summary": summary,
                    "aggregateStats": self.storage.aggregate_degree_stats(),
                }
                self.active_session = None
                return payload
            next_exercise = self.active_session.exercises[self.active_session.current_index]
            return {
                "status": "correct",
                "correctMask": correct_mask,
                "session": self._session_meta(self.active_session),
                "exercise": self._exercise_payload(self.active_session, next_exercise),
            }
        return {
            "status": "incorrect",
            "correctMask": correct_mask,
            "exercise": self._exercise_payload(self.active_session, exercise),
        }

    def finish_session(self) -> dict[str, Any]:
        if self.active_session is None:
            raise ValueError("No active session.")
        session_id = self.active_session.session_id
        self.storage.complete_session(session_id, status="abandoned")
        summary = self.storage.session_summary(session_id)
        payload = {
            "summary": summary,
            "aggregateStats": self.storage.aggregate_degree_stats(),
        }
        self.active_session = None
        return payload

    def _session_payload(self, session: ActiveSession, exercise) -> dict[str, Any]:
        return {
            "session": self._session_meta(session),
            "exercise": self._exercise_payload(session, exercise),
        }

    def _session_meta(self, session: ActiveSession) -> dict[str, Any]:
        return {
            "id": session.session_id,
            "keyName": session.key_name,
            "currentExerciseIndex": session.current_index,
            "exerciseCount": session.settings.exercise_count,
            "sequenceLength": session.settings.sequence_length,
            "includeSevenths": session.settings.include_sevenths,
            "allowedDegrees": session.settings.allowed_degrees,
        }

    def _exercise_payload(self, session: ActiveSession, exercise) -> dict[str, Any]:
        return {
            "index": exercise.index,
            "sequenceLength": len(exercise.expected_answers),
            "audio": {
                kind: f"/audio/{session.session_id}/{name}"
                for kind, name in exercise.audio_files.items()
            },
        }


APP = AppState()


class HarmonyRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/":
            self._serve_file(STATIC_DIR / "index.html")
            return
        if path.startswith("/static/"):
            relative = path.removeprefix("/static/")
            self._serve_file(STATIC_DIR / relative)
            return
        if path == "/api/bootstrap":
            self._send_json(APP.bootstrap_payload())
            return
        if path.startswith("/audio/"):
            parts = path.split("/")
            if len(parts) != 4:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Audio not found.")
                return
            session_id = parts[2]
            filename = parts[3]
            audio_path = RUNTIME_DIR / session_id / filename
            self._serve_file(audio_path)
            return
        self._send_error_json(HTTPStatus.NOT_FOUND, "Not found.")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json_body()
            if path == "/api/sessions":
                self._send_json(APP.start_session(body), status=HTTPStatus.CREATED)
                return
            if path == "/api/submit":
                self._send_json(APP.submit_answer(body["answers"]))
                return
            if path == "/api/finish":
                self._send_json(APP.finish_session())
                return
            self._send_error_json(HTTPStatus.NOT_FOUND, "Not found.")
        except ValueError as error:
            self._send_error_json(HTTPStatus.BAD_REQUEST, str(error))
        except RuntimeError as error:
            self._send_error_json(HTTPStatus.INTERNAL_SERVER_ERROR, str(error))

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _read_json_body(self) -> dict[str, Any]:
        content_length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(content_length) if content_length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, "File not found.")
            return
        mime_type, _ = mimetypes.guess_type(path.name)
        content = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _send_json(self, payload: dict[str, Any], *, status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _send_error_json(self, status: HTTPStatus, message: str) -> None:
        self._send_json({"error": message}, status=status)


def run(host: str = "127.0.0.1", port: int = 8123) -> None:
    if not SOUNDFONT_PATH.exists():
        raise SystemExit(f"Missing soundfont: {SOUNDFONT_PATH}")
    server = ThreadingHTTPServer((host, port), HarmonyRequestHandler)
    print(f"Harmony Drills running at http://{host}:{port}")
    server.serve_forever()
