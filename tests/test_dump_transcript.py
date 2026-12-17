"""Offline regression checks for transcript acquisition coverage."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import dump_transcript


class DumpTranscriptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)
        self.output = self.directory / "transcript.json"
        self.stdout = io.StringIO()
        self.stderr = io.StringIO()
        self.source = {
            "video_id": "fixture-video",
            "video_url": "https://www.youtube.com/watch?v=fixture-video",
            "title": "Fixture video",
            "duration": 665,
            "chapters": [],
            "segments": [
                {"start": "00:00:00.000", "end": "00:11:05.640", "text": "Fixture transcript."},
            ],
        }

    def run_dump(self, end):
        self.source["segments"][-1]["end"] = end
        with (
            patch.object(dump_transcript, "get_transcript", return_value=self.source),
            patch.object(dump_transcript, "get_video_dir", return_value=str(self.directory)),
            patch.object(sys, "argv", ["dump_transcript.py", self.source["video_url"]]),
            contextlib.redirect_stdout(self.stdout),
            contextlib.redirect_stderr(self.stderr),
        ):
            dump_transcript.main()

    def assert_saved(self, coverage):
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8")), self.source)
        self.assertIn(f"字幕覆盖率自检: {coverage}", self.stdout.getvalue())

    def test_complete_vtt_with_milliseconds_is_saved_without_changing_timestamps(self):
        self.run_dump("00:11:05.640")
        self.assert_saved("100.1%")

    def test_complete_transcript_with_whole_seconds_is_saved(self):
        self.run_dump("00:11:05")
        self.assert_saved("100.0%")

    def test_exactly_half_duration_with_milliseconds_is_accepted(self):
        self.run_dump("00:05:32.500")
        self.assert_saved("50.0%")

    def test_end_just_below_half_duration_is_rejected_before_saving(self):
        with self.assertRaises(SystemExit) as error:
            self.run_dump("00:05:32.499")
        self.assertEqual(error.exception.code, 3)
        self.assertIn("覆盖率过低", self.stdout.getvalue())
        self.assertFalse(self.output.exists())

    def test_invalid_end_timestamp_reports_format_error_before_saving(self):
        for end in ("not-a-time", "00:11:bad", "00:11:60", "00:11:nan"):
            with self.subTest(end=end):
                self.stdout.seek(0)
                self.stdout.truncate(0)
                self.stderr.seek(0)
                self.stderr.truncate(0)
                with self.assertRaises(SystemExit) as error:
                    self.run_dump(end)
                self.assertEqual(error.exception.code, 2)
                self.assertIn("字幕结束时间戳无效", self.stderr.getvalue())
                self.assertIn(end, self.stderr.getvalue())
                self.assertNotIn("覆盖率过低", self.stdout.getvalue())
                self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
