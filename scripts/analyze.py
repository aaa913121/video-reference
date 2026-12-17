"""Local, bounded media analysis. No network or model downloads."""

import array
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

LIMIT = 600
BIN = (
    Path.home()
    / ".local/share/threads-video/venv"
    / ("Scripts" if os.name == "nt" else "bin")
)


def executable(name):
    path = BIN / (name + (".exe" if os.name == "nt" else ""))
    return str(path) if path.is_file() else shutil.which(name)


def ffmpeg():
    if shutil.which("ffmpeg"):
        return shutil.which("ffmpeg")
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        if BIN.is_dir() and executable("python"):
            r = subprocess.run(
                [
                    executable("python"),
                    "-I",
                    "-c",
                    "import imageio_ffmpeg; print(imageio_ffmpeg.get_ffmpeg_exe())",
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
            if not r.returncode:
                return r.stdout.strip()
    return None


def run(cmd, seconds=180):
    try:
        return subprocess.run(cmd, check=False, capture_output=True, timeout=seconds)
    except subprocess.TimeoutExpired:
        raise ValueError("media command timed out") from None


def sound(wav):
    levels = []
    with wave.open(str(wav), "rb") as stream:
        while True:
            samples = array.array("h", stream.readframes(1600))
            if not samples:
                break
            if sys.byteorder != "little":
                samples.byteswap()
            levels.append(math.sqrt(sum(s * s for s in samples) / len(samples)))
    events = []
    for i in sorted(
        range(1, len(levels)), key=lambda j: levels[j] - levels[j - 1], reverse=True
    ):
        if levels[i] > max(100, levels[i - 1] * 1.8) and all(
            abs(i - x) >= 4 for x in events
        ):
            events.append(i)
        if len(events) == 8:
            break
    return [
        {"time": i / 10, "rms_dbfs": round(20 * math.log10(levels[i] / 32768), 1)}
        for i in sorted(events)
    ]


def audio_analysis(base, folder, info, model):
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        wav = Path(tmp) / "audio.wav"
        result = run(
            base
            + [
                "-t",
                str(LIMIT),
                "-map",
                "0:a:0",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-c:a",
                "pcm_s16le",
                str(wav),
            ]
        )
        if result.returncode:
            info["audio_error"] = "cannot decode audio"
            return
        info["volume_onsets"] = sound(wav)
        if model:
            cli = executable("whisper-cli")
            if not cli or not Path(model).is_file():
                info["transcript_error"] = "need whisper-cli and a local GGML model"
                return
            prefix = str(Path(tmp) / "speech")
            r = run(
                [
                    cli,
                    "-m",
                    str(Path(model).resolve()),
                    "-f",
                    str(wav),
                    "-l",
                    "auto",
                    "-oj",
                    "-of",
                    prefix,
                ],
                900,
            )
            if r.returncode:
                info["transcript_error"] = "whisper-cli failed"
                return
            data = json.loads(Path(prefix + ".json").read_text(encoding="utf8"))
            info["speech"] = [
                {
                    "time": s["offsets"]["from"] / 1000,
                    "end": s["offsets"]["to"] / 1000,
                    "text": s["text"],
                }
                for s in data["transcription"]
            ]


def analyze(video, model=None):
    ff = ffmpeg()
    if not ff:
        if sys.platform != "darwin":
            raise ValueError("install FFmpeg or imageio-ffmpeg")
        r = run(["swift", str(Path(__file__).with_name("frames.swift")), str(video)])
        if r.returncode:
            raise ValueError("AVFoundation sampling failed")
        return dict(
            json.loads(r.stdout),
            sampling="uniform (install FFmpeg for scene and audio analysis)",
        )
    base = [
        ff,
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-protocol_whitelist",
        "file,pipe",
        "-f",
        "mov",
        "-i",
        str(video),
    ]
    probe = run(base + ["-map", "0:v:0", "-frames:v", "1", "-f", "null", "-"])
    log = probe.stderr.decode(errors="replace")
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    if not match or probe.returncode:
        raise ValueError("cannot decode MP4")
    h, m, s = map(float, match.groups())
    length = h * 3600 + m * 60 + s
    if not 0 < length <= LIMIT:
        raise ValueError("analysis supports clips up to 10 minutes")
    fps = re.search(r"([\d.]+) fps", log)
    info = {
        "duration": length,
        "fps": float(fps[1]) if fps else None,
        "audio": "Audio:" in log,
        "sampling": "uniform + scene changes",
        "frames": [],
    }
    # Detect transitions on a small preview. Keep strong cuts spread across time.
    scan = run(
        base
        + [
            "-t",
            str(LIMIT),
            "-an",
            "-vf",
            "fps=12,scale=160:-2,scdet=threshold=0.8",
            "-f",
            "null",
            "-",
        ]
    )
    cuts = re.findall(rb"score: ([\d.]+), lavfi.scd.time: ([\d.]+)", scan.stderr)
    selected = []
    for score, t in sorted(((float(a), float(b)) for a, b in cuts), reverse=True):
        if 0 < t < length and all(abs(t - x) > 0.22 for x in selected):
            selected.append(t)
        if len(selected) >= 8:
            break
    info["scene_candidates"] = sorted(selected)
    times = [length * (i + 0.5) / 10 for i in range(10)]
    for t in selected:
        times.extend([max(0, t - 0.1), min(length - 0.001, t + 0.05)])
    # Decode once and report actual presentation timestamps, including VFR.
    expr = "+".join(
        f"(gte(t,{t:.6f})*(isnan(prev_selected_t)+lt(prev_selected_t,{t:.6f})))"
        for t in sorted(set(times))
    )
    pattern = video.parent / (video.stem + "-%03d.jpg")
    r = run(
        base
        + [
            "-t",
            str(LIMIT),
            "-map",
            "0:v:0",
            "-an",
            "-vf",
            "select='"
            + expr
            + "',scale=800:800:force_original_aspect_ratio=decrease,showinfo",
            "-fps_mode",
            "passthrough",
            "-frames:v",
            "26",
            "-q:v",
            "3",
            str(pattern),
        ]
    )
    for i, t in enumerate(re.findall(rb"pts_time:\s*([0-9.eE+-]+)", r.stderr), 1):
        frame = video.parent / (video.stem + f"-{i:03d}.jpg")
        if frame.is_file():
            info["frames"].append({"time": float(t), "path": str(frame)})
    if r.returncode or not info["frames"]:
        raise ValueError("FFmpeg frame extraction failed")
    if info["audio"]:
        try:
            audio_analysis(base, video.parent, info, model)
        except (OSError, ValueError, KeyError, wave.Error):
            info["audio_error"] = "audio or transcription failed"
    return info
