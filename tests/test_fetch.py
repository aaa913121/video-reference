import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import fetch


class PublicPosts(unittest.TestCase):
    def test_media(self):
        page = fetch.Media()
        page.feed(
            '<img src="poster"><video><source src="a?x=1&amp;y=2"><source src="b"></video><video src="c"></video>'
        )
        self.assertEqual(page.videos, ["a?x=1&y=2", "c"])

    def test_hosts(self):
        for url in [
            "http://www.threads.com/",
            "https://threads.com.example.org/",
            "https://x@threads.net/",
        ]:
            with self.assertRaises(ValueError):
                fetch.check(url)
        with self.assertRaises(ValueError):
            fetch.check("https://cdninstagram.com.example.org/a.mp4", True)

    @patch("scripts.fetch.read_page")
    def test_share(self, read):
        url = "https://www.threads.com/@demo/post/abc"
        read.side_effect = [
            (fetch.Media(), url + "?xmt=secret"),
            (fetch.Media(), url + "/embed"),
        ]
        result = {}
        fetch.process("https://threads.net/share/demo?xmt=secret", Path("."), result)
        self.assertEqual(result["post"], url)
        self.assertIn("unconfirmed", result["status"])
        self.assertEqual(read.call_args.args[0], url + "/embed")

    @patch("scripts.fetch.subprocess.run")
    def test_redirect(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = "302 https://example.org/file"
        with self.assertRaises(ValueError):
            fetch.get("https://www.threads.com/share/demo", Path("unused"))
        self.assertEqual(run.call_count, 1)
