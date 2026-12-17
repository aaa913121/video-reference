"""Public video references. No browser cookies or login."""

import argparse
import shutil
import time
import uuid

if __package__:
    from .analyze import analyze, executable, run
else:
    from analyze import analyze, executable, run
import html.parser
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit


class Media(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta, self.videos = {}, []
        self.inside = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "meta":
            self.meta[a.get("property")] = a.get("content", "")
        if tag == "video":
            self.inside = True
            self.videos.append(a.get("src"))
        if tag == "source" and self.inside and not self.videos[-1]:
            self.videos[-1] = a.get("src")

    def handle_endtag(self, tag):
        if tag == "video":
            self.inside = False


def check(url, cdn=False):
    p = urlsplit(url)
    host = p.hostname or ""
    if (
        p.scheme != "https"
        or p.netloc != host
        or "\\" in url
        or any(ord(c) < 33 for c in url)
    ):
        raise ValueError("invalid URL")
    if cdn:
        if not re.fullmatch(r"[a-z0-9.-]+", host) or not host.endswith(
            (".cdninstagram.com", ".fbcdn.net")
        ):
            raise ValueError("unexpected media host")
    elif host not in (
        "threads.net",
        "www.threads.net",
        "threads.com",
        "www.threads.com",
    ):
        raise ValueError("unexpected post host")
    return p


def get(url, dest, cdn=False):
    for _ in range(5):
        check(url, cdn)
        r = subprocess.run(
            [
                "curl",
                "-q",
                "-g",
                "-s",
                "--proto",
                "=https",
                "-A",
                "Mozilla/5.0",
                "--connect-timeout",
                "10",
                "--max-time",
                "150" if cdn else "30",
                "--max-filesize",
                str((300 if cdn else 8) * 1024**2),
                "-o",
                str(dest),
                "-w",
                "%{http_code} %{redirect_url}",
                url,
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if r.returncode:
            raise ValueError(f"curl {r.returncode}")
        status, _, target = r.stdout.partition(" ")
        if status == "200":
            return url
        if status not in ("301", "302", "303", "307", "308") or not target:
            raise ValueError("HTTP " + status)
        url = urljoin(url, target)
    raise ValueError("redirect limit")


def read_page(url, folder):
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        path = Path(tmp) / "page"
        final = get(url, path)
        page = Media()
        page.feed(path.read_text(errors="replace"))
        return page, final


post = r"/@[\w.]+/post/[\w-]+"


def process(raw, folder, result, options=None):
    path = unquote(check(raw).path).rstrip("/")
    if not re.fullmatch(post + r"|/share/[\w-]+|/t/[\w-]+", path):
        raise ValueError("expected post or share link")
    page, final = read_page("https://www.threads.com" + path, folder)
    canonical = unquote(check(page.meta.get("og:url") or final).path).rstrip("/")
    if not re.fullmatch(post, canonical) or (
        re.fullmatch(post, path) and canonical.split("/")[-1] != path.split("/")[-1]
    ):
        raise ValueError("could not resolve post")
    url = "https://www.threads.com" + canonical
    result.update(post=url, caption=page.meta.get("og:description", "")[:4500])
    embed, end = read_page(url + "/embed", folder)
    if unquote(check(end).path).rstrip("/") != canonical + "/embed":
        raise ValueError("embed unavailable")
    links = list(dict.fromkeys(filter(None, embed.videos + page.videos)))
    if not links:
        result["status"] = "no accessible video source; media type unconfirmed"
        return
    result["clips"] = []
    for i, link in enumerate(links, 1):
        clip = {"index": i}
        result["clips"].append(clip)
        try:
            video = folder / (f"{i}.mp4")
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                part = Path(tmp) / "clip"
                get(link, part, True)
                with part.open("rb") as f:
                    if b"ftyp" not in f.read(32):
                        raise ValueError("not MP4")
                part.rename(video)
            inspect_clip(video, clip, options)
        except (OSError, ValueError, subprocess.TimeoutExpired) as e:
            clip["error"] = str(e)[:120]


ROOT = Path(tempfile.gettempdir()) / (
    "video-reference-" + str(getattr(os, "getuid", lambda: "user")())
)
MARKER = ".video-reference-v1"
CAP = 300 * 1024 * 1024


def workspace():
    ROOT.mkdir(mode=0o700, exist_ok=True)
    if ROOT.is_symlink() or (
        hasattr(os, "getuid") and ROOT.stat().st_uid != os.getuid()
    ):
        raise ValueError("unsafe temporary directory")
    folder = ROOT / uuid.uuid4().hex
    folder.mkdir(mode=0o700)
    (folder / MARKER).write_text(folder.name)
    return folder


def finish(token):
    if not re.fullmatch("[0-9a-f]{32}", token):
        raise ValueError("invalid session id")
    folder = ROOT / token
    marker = folder / MARKER
    if not folder.exists():
        return
    if (
        ROOT.is_symlink()
        or folder.is_symlink()
        or marker.is_symlink()
        or not marker.is_file()
        or marker.read_text() != token
    ):
        raise ValueError("not a managed session")
    shutil.rmtree(folder)


def expire():
    if not ROOT.is_dir() or ROOT.is_symlink():
        return
    for folder in ROOT.iterdir():
        try:
            if not folder.is_symlink() and time.time() - folder.stat().st_mtime > 86400:
                finish(folder.name)
        except (OSError, ValueError):
            continue


def save_video(video, output):
    dest = Path(output).expanduser().resolve()
    if dest == ROOT or ROOT in dest.parents:
        raise ValueError("choose a location outside the cache")
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / ("video-" + video.parent.name + "-" + video.name)
    with target.open("xb") as out:
        try:
            with video.open("rb") as src:
                shutil.copyfileobj(src, out)
        except BaseException:
            out.close()
            target.unlink()
            raise
    return str(target)


def inspect_clip(video, clip, options):
    try:
        keep = options.keep
        if options.ask:
            print("保留這支影片？[y/N] ", end="", file=sys.stderr, flush=True)
            keep = sys.stdin.readline().strip().lower() in ("y", "yes", "是", "保留")
        if keep and not options.local:
            clip["saved"] = save_video(video, options.output)
        if options.session:
            clip["file"] = str(video)
        clip.update(analyze(video, options.model))
    finally:
        if not options.session:
            video.unlink(missing_ok=True)


def public_url(raw):
    p = urlsplit(raw)
    host = p.hostname or ""
    if p.scheme != "https" or p.netloc != host or any(ord(c) < 33 for c in raw):
        raise ValueError("expected a public HTTPS video URL")
    host = host.removeprefix("www.")
    if host in ("youtube.com", "m.youtube.com"):
        from urllib.parse import parse_qs

        key = (
            parse_qs(p.query).get("v", [""])[0]
            if p.path == "/watch"
            else p.path.removeprefix("/shorts/")
        )
        if re.fullmatch(r"[\w-]{11}", key):
            return "https://www.youtube.com/watch?v=" + key
    patterns = {
        "youtu.be": r"/[\w-]{11}",
        "instagram.com": r"/(?:p|reel|reels)/[\w-]+",
        "x.com": r"/\w+/status/\d+",
        "twitter.com": r"/\w+/status/\d+",
    }
    if host in patterns and re.fullmatch(patterns[host], p.path.rstrip("/")):
        return "https://" + host + p.path
    raise ValueError("unsupported post URL")


def other(raw, folder, result, options):
    video = folder / "1.mp4"
    if options.local:
        src = Path(raw).expanduser().resolve(strict=True)
        if not src.is_file() or src.stat().st_size > CAP:
            raise ValueError("expected a local MP4 up to 300 MiB")
        shutil.copyfile(src, video)
    else:
        result["post"] = public_url(raw)
        tool = executable("yt-dlp")
        if not tool:
            raise ValueError("install yt-dlp")
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            part = Path(tmp) / "video.mp4"
            r = run(
                [
                    tool,
                    "--ignore-config",
                    "--no-plugin-dirs",
                    "--no-playlist",
                    "--max-downloads",
                    "1",
                    "--max-filesize",
                    "300M",
                    "--socket-timeout",
                    "15",
                    "--retries",
                    "1",
                    "--no-progress",
                    "--match-filter",
                    "!is_live & duration <=? 600",
                    "-f",
                    "best[ext=mp4][protocol=https]",
                    "-o",
                    str(part),
                    "--",
                    result["post"],
                ]
            )
            if (
                r.returncode not in (0, 101)
                or not part.exists()
                or not 0 < part.stat().st_size <= CAP
            ):
                raise ValueError("no downloadable public single-file MP4 from yt-dlp")
            part.rename(video)
    result["clips"] = [{"index": 1}]
    inspect_clip(video, result["clips"][0], options)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--keep", action="store_true", help="save downloaded MP4s")
    choice.add_argument(
        "--ask", action="store_true", help="prompt once per downloaded clip"
    )
    choice.add_argument(
        "--discard", action="store_true", help="discard MP4s after sampling (default)"
    )
    parser.add_argument(
        "--session", action="store_true", help="retain working copies until --finish"
    )
    parser.add_argument(
        "--finish", metavar="ID", help="release a managed analysis session"
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help="analyze local MP4s without modifying originals",
    )
    parser.add_argument("--model", help="local whisper-cli GGML model path")
    parser.add_argument(
        "--output", default=str(Path.home() / "Downloads" / "video-reference")
    )
    parser.add_argument("inputs", nargs="*")
    args = parser.parse_args(argv)
    if args.finish:
        if args.inputs:
            parser.error("--finish takes a session ID only")
        finish(args.finish)
        return
    if (
        not args.inputs
        or (args.local and (args.keep or args.ask))
        or (args.discard and args.session)
    ):
        parser.error("provide URLs or --local files; use compatible retention flags")
    expire()
    for n, raw in enumerate(args.inputs, 1):
        folder = workspace()
        result = {"input": n, "folder": str(folder), "session": folder.name}
        try:
            try:
                if not args.local and urlsplit(raw).hostname in (
                    "threads.net",
                    "threads.com",
                    "www.threads.net",
                    "www.threads.com",
                ):
                    process(raw, folder, result, args)
                else:
                    other(raw, folder, result, args)
            except (ValueError, OSError) as e:
                result["error"] = str(e)[:180]
            if not any(
                c.get("frames") or c.get("file") for c in result.get("clips", [])
            ):
                finish(folder.name)
                result.pop("folder")
                result.pop("session")
            print(json.dumps(result, ensure_ascii=False), flush=True)
        except BaseException:
            finish(folder.name)
            raise


if __name__ == "__main__":
    os.umask(0o077)
    main()
