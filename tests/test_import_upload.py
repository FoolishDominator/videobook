"""Phone attachments can feed the normal workflow without contacting a platform."""

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import imageio_ffmpeg

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import asr_transcript
from import_upload import import_upload
from validate import validate_transcript


class UploadTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.url = "https://youtu.be/abcdefghijk"
        self.srt = self.root / "clip.srt"
        self.srt.write_bytes("1\r\n00:00:00,125 --> 00:00:01,900\r\n你好\r\n".encode("utf-8-sig"))

    def video(self):
        path = self.root / "clip.mp4"
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-f", "lavfi", "-i",
                        "testsrc2=size=96x64:rate=20", "-f", "lavfi", "-i",
                        "sine=frequency=550:sample_rate=44100", "-t", "2", "-c:v", "mpeg4",
                        "-c:a", "aac", str(path)], check=True)
        return path

    def test_subtitles_keep_original_bytes_precision_and_existing_task(self):
        task = import_upload(self.url, "演示", subtitles=self.srt, duration=2, root=self.root)
        data, _ = validate_transcript(task)
        self.assertEqual(data["segments"], [{"start": "00:00:00.125", "end": "00:00:01.900", "text": "你好"}])
        self.assertEqual((task / "original.srt").read_bytes(), self.srt.read_bytes())
        with self.assertRaisesRegex(ValueError, "已有任务"):
            import_upload(self.url, "修改", subtitles=self.srt, duration=2, root=self.root)
        self.assertEqual(validate_transcript(task)[0], data)

    def test_short_or_unknown_subtitle_coverage_does_not_create_a_task(self):
        for duration in (None, 100, float("nan")):
            with self.subTest(duration=duration), self.assertRaises(ValueError):
                import_upload(self.url, "演示", subtitles=self.srt, duration=duration, root=self.root)
            self.assertFalse((self.root / "output" / "abcdefghijk").exists())

    def test_mp4_supplies_duration_for_vtt_and_source_for_frames(self):
        video = self.video()
        vtt = self.root / "clip.vtt"
        vtt.write_text("WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nHi\n", encoding="utf-8")
        task = import_upload("https://www.bilibili.com/video/BV1kybV6DE47/", "演示",
                             subtitles=vtt, video=video, root=self.root)
        self.assertEqual(validate_transcript(task)[0]["duration"], 2)
        self.assertEqual((task / "video_source.mp4").read_bytes(), video.read_bytes())
        self.assertEqual((task / "original.vtt").read_bytes(), vtt.read_bytes())

    @unittest.skipUnless(importlib.util.find_spec("faster_whisper"), "optional ASR dependencies")
    def test_mp4_without_subtitles_reaches_whisper_offline_with_mono_float_samples(self):
        task = import_upload(self.url, "演示", video=self.video(), root=self.root)
        with (
            patch.object(asr_transcript, "get_video_dir", return_value=str(task)),
            patch.object(asr_transcript, "ensure_audio", side_effect=AssertionError("unexpected download")),
            patch("faster_whisper.WhisperModel") as model,
            patch.object(sys, "argv", ["asr_transcript.py", task.name, "--device", "cpu"]),
            patch("builtins.print"),
        ):
            mock_run = model.return_value.transcribe
            mock_run.return_value = ([SimpleNamespace(start=0, end=2, text="Hi", words=None)], None)
            asr_transcript.main()
        samples = mock_run.call_args.args[0]
        self.assertEqual(samples.shape, (32000,))
        self.assertEqual(samples.dtype.name, "float32")
        self.assertGreater(abs(samples).max(), 0.01)
        self.assertEqual(validate_transcript(task)[0]["video_url"], self.url)
