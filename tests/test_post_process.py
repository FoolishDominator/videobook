"""Links on screenshot cards must return to the correct source and timestamp."""
from html import unescape
from pathlib import Path
import re
import sys
import unittest
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from post_process import make_video_card


class ScreenshotLinksTests(unittest.TestCase):
    def test_youtube_card_preserves_id_and_seeks_instead_of_creating_a_second_query(self):
        html = make_video_card('youtube', 'F3lL98Pj90o',
            'https://www.youtube.com/watch?v=F3lL98Pj90o', '00:04:23', 'Map', 'images/shot.png')
        href = unescape(re.search(r'href="([^"]+)"', html)[1])
        self.assertEqual(parse_qs(urlsplit(href).query), {'v':['F3lL98Pj90o'],'t':['263s']})
        self.assertIn('在 YouTube 中打开', html)

    def test_bilibili_card_preserves_page_selection(self):
        html = make_video_card('bilibili', 'BV123', 'https://www.bilibili.com/video/BV123/?p=2&t=10',
                               '00:04:23', 'Map', 'images/shot.png')
        href = unescape(re.search(r'href="([^"]+)"', html)[1])
        self.assertEqual(parse_qs(urlsplit(href).query), {'p':['2'],'t':['263']})
        self.assertIn('在 B 站中打开', html)
