"""Regression checks for browser-only capture and retries."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import capture_frames
import login_utils


class DedicatedCaptureTests(unittest.TestCase):
    def test_new_cloud_task_captures_without_preexisting_login(self):
        with tempfile.TemporaryDirectory() as root:
            profile = Path(root) / 'new-profile'
            images = Path(root) / 'images'
            images.mkdir()
            with patch('playwright.sync_api.sync_playwright'), \
                    patch.object(capture_frames, '_run_capture', return_value=True) as run:
                self.assertIsNone(capture_frames.try_dedicated([], str(images), str(profile)))
            self.assertTrue(run.call_args.args[-1])

    def test_linux_uses_system_browser_then_playwright_binary(self):
        browser = MagicMock()
        browser.chromium.executable_path = sys.executable
        with patch.object(sys, 'platform', 'linux'), patch.object(login_utils.shutil, 'which') as which:
            which.side_effect = lambda name: '/usr/bin/chromium' if name == 'chromium' else None
            self.assertEqual(login_utils.find_chrome_exe(browser), '/usr/bin/chromium')
            which.side_effect = None
            which.return_value = None
            self.assertEqual(login_utils.find_chrome_exe(browser), sys.executable)

    def test_incomplete_headless_capture_retries_headful(self):
        with tempfile.TemporaryDirectory() as profile:
            (Path(profile) / 'initialized').touch()
            images = Path(profile) / 'images'
            images.mkdir()
            with patch('playwright.sync_api.sync_playwright', return_value=MagicMock()), \
                    patch.object(capture_frames, '_run_capture', side_effect=[False, True]) as run:
                error = capture_frames.try_dedicated([], str(images), profile, 'video', 'youtube')
        self.assertIsNone(error)
        self.assertEqual([call.args[-1] for call in run.call_args_list], [True, False],
                         'Missing headless frames must retry in a browser before suggesting a download')

    def test_all_incomplete_attempts_are_reported_as_failure(self):
        with tempfile.TemporaryDirectory() as profile:
            (Path(profile) / 'initialized').touch()
            images = Path(profile) / 'images'
            images.mkdir()
            with patch('playwright.sync_api.sync_playwright', return_value=MagicMock()), \
                    patch.object(capture_frames, '_run_capture', return_value=False):
                error = capture_frames.try_dedicated([], str(images), profile, 'video', 'youtube')
        self.assertIsNotNone(error, 'An incomplete browser capture cannot be reported as success')


if __name__ == '__main__':
    unittest.main()
