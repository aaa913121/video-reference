import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import analyze, fetch


class Storage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "saved"
        root = patch.object(fetch, "ROOT", self.root / "sessions")
        root.start()
        self.addCleanup(root.stop)

    def cli(self, *args, reply=""):
        def download(url, dest, *a, **kw):
            dest.write_bytes(b"ftyp1234")

        def frames(video, model):
            frame = video.with_suffix(".jpg")
            frame.write_bytes(b"jpg")
            return {"frames": [{"path": str(frame)}]}

        page = fetch.Media()
        page.videos = ["https://a.fbcdn.net/test.mp4"]
        with (
            patch.object(fetch, "get", download),
            patch.object(
                fetch, "read_page", side_effect=lambda url, folder: (page, url)
            ),
            patch.object(fetch, "analyze", frames),
            patch("sys.stdin", io.StringIO(reply)),
            patch("sys.stdout", new_callable=io.StringIO) as buf,
            patch("sys.stderr", io.StringIO()),
        ):
            fetch.main(
                [
                    "--output",
                    str(self.out),
                    *args,
                    "https://www.threads.com/@a/post/demo",
                ]
            )
            return json.loads(buf.getvalue())

    def test_default_and_finish(self):
        result = self.cli()
        path = Path(result["folder"])
        self.assertFalse(list(path.glob("*.mp4")))
        self.assertTrue(list(path.glob("*.jpg")))
        fetch.main(["--finish", result["session"]])
        self.assertFalse(path.exists())

    def test_confirmation(self):
        for reply in ("", "n", "否"):
            self.assertNotIn("saved", self.cli("--ask", reply=reply)["clips"][0])
        self.assertFalse(self.out.exists())
        for flags in [("--ask",), ("--keep",)]:
            d = self.cli(*flags, reply="y")
            fetch.finish(d["session"])
            self.assertEqual(Path(d["clips"][0]["saved"]).read_bytes(), b"ftyp1234")

    def test_expiry(self):
        session = self.cli("--session")
        self.assertTrue(Path(session["clips"][0]["file"]).exists())
        unrelated = fetch.ROOT / ("1" * 32)
        unrelated.mkdir()
        fresh = fetch.workspace()
        for p in (session["folder"], unrelated):
            os.utime(p, (0, 0))
        fetch.expire()
        self.assertFalse(Path(session["folder"]).exists())
        self.assertTrue(unrelated.exists() and fresh.exists())
        with self.assertRaises(ValueError):
            fetch.finish("../saved")

    def test_local_interrupt(self):
        original = self.root / "owned.mp4"
        original.write_bytes(b"mine")
        with (
            patch.object(fetch, "analyze", side_effect=KeyboardInterrupt),
            self.assertRaises(KeyboardInterrupt),
        ):
            fetch.main(["--local", str(original)])
        self.assertEqual(original.read_bytes(), b"mine")
        self.assertEqual(list(fetch.ROOT.iterdir()), [])

    def test_sites(self):
        for url in [
            "https://x.com/example/status/123",
            "https://www.instagram.com/reel/abc/",
            "https://www.youtube.com/watch?v=abcdefghijk",
            "https://youtu.be/abcdefghijk",
        ]:
            self.assertNotIn(
                "tracking",
                fetch.public_url(url + ("&" if "?" in url else "?") + "tracking=1"),
            )
        for url in [
            "https://x.com.evil.org/example/status/123",
            "https://x.com@localhost/example/status/123",
        ]:
            with self.assertRaises(ValueError):
                fetch.public_url(url)

    def test_real_scene(self):
        ff = analyze.ffmpeg()
        if not ff:
            self.skipTest("requires FFmpeg")
        video = self.root / "cuts.mp4"
        cmd = [
            ff,
            "-f",
            "lavfi",
            "-i",
            "color=black:s=160x120:d=1:r=24",
            "-f",
            "lavfi",
            "-i",
            "color=white:s=160x120:d=1:r=24",
            "-f",
            "lavfi",
            "-i",
            "sine=d=2",
            "-filter_complex",
            "[0:v][1:v]concat=n=2:v=1:a=0[v]",
            "-map",
            "[v]",
            "-map",
            "2:a",
            "-c:v",
            "mpeg4",
            str(video),
        ]
        self.assertEqual(analyze.run(cmd).returncode, 0)
        d = analyze.analyze(video)
        self.assertTrue(any(abs(t - 1) < 0.1 for t in d["scene_candidates"]))
        self.assertTrue(d["audio"] and "volume_onsets" in d)
        self.assertTrue(all(Path(f["path"]).exists() for f in d["frames"]))
