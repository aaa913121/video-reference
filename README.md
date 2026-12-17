# video-reference

English · [繁體中文](README.zh-TW.md)

A Codex skill for reviewing gameplay, visual effects, and UI recordings. Paste a public Threads link or point Codex at a local MP4. The skill samples frames and audio levels on your machine so Codex can refer to specific moments in its feedback.

> Compare these two clips. When does the enemy’s attack warning become visible in each one? Show the timestamps and keep only the second video.

**Downloaded videos are temporary by default.** Local originals stay untouched. You can ask Codex to save individual clips or confirm each one.

## Install

On macOS, use Git, curl, and Python 3.12. The core script supports Python 3.9+. Run these commands in a shell.

```sh
skills="${CODEX_HOME:-$HOME/.codex}/skills"
mkdir -p "$skills"
git clone https://github.com/aaa913121/video-reference.git "$skills/video-reference"
cd "$skills/video-reference"
python3 scripts/fetch.py --help
```

Start a new Codex conversation and paste a link, or invoke `$video-reference` explicitly. On a Mac with Swift and AVFoundation, the fallback samples up to 10 frames without audio analysis.

For scene detection and audio levels, install FFmpeg 5.1+ on your PATH. Additional sites require yt-dlp. Alternatively, install both tools in the dedicated environment the skill checks automatically. The path retains the original project name, `threads-video`. Skip this step if both tools are already available.

```sh
venv="$HOME/.local/share/threads-video/venv"
python3 -m venv "$venv"
"$venv/bin/python" -m pip install imageio-ffmpeg yt-dlp
```

Upgrading from `threads-video`? Rename your old checkout to `video-reference`, update its Git remote to the URL above, and pull `main`. For the old command, link [the compatibility skill](compatibility/threads-video/SKILL.md) into your skills directory as `threads-video`.

## What works

| Input | Availability |
| --- | --- |
| Public Threads posts and share links | Tested on macOS. Uses MP4 sources exposed by the public embed. |
| Local MP4 files | Tested on macOS. Only a temporary copy is processed. |
| X, Instagram, YouTube and Shorts | Experimental. Requires a public single-file HTTPS MP4 accessible to yt-dlp. |

Windows and Linux still need end-to-end testing. Downloads target a 300 MiB limit per clip. FFmpeg analysis accepts up to 10 minutes. Login-only content, livestreams, playlists, and separate audio/video streams are unsupported.

## Run from the terminal

Run from the project directory. Replace URL placeholders with quoted links and ID with a session value from the JSON output.

```sh
python3 scripts/fetch.py 'URL'
python3 scripts/fetch.py --ask 'URL1' 'URL2'
python3 scripts/fetch.py --keep --output ./references 'URL'
python3 scripts/fetch.py --local ./before.mp4 ./after.mp4
python3 scripts/fetch.py --finish ID
```

| Option | File handling |
| --- | --- |
| Default or `--discard` | Remove downloaded MP4s after sampling. Keep temporary frames for review. |
| `--ask` | Prompt for each downloaded clip. Empty input means discard. |
| `--keep` | Save a copy under `~/Downloads/video-reference` or the directory given by `--output`. |
| `--session` | Retain working videos for closer inspection until cleanup. |
| `--finish ID` | Remove one managed session, including its frames. Saved copies stay in place. |

Codex is instructed to finish sessions after review. When running the CLI yourself, run `--finish` for each session. The next analysis removes managed sessions older than 24 hours. No background cleanup runs, and unmarked folders from older versions are left alone.

## Read the results

The CLI prints one JSON object per input. Check `error`, `status`, and each entry in `clips`. Codex interprets the evidence when you use the skill.

- **Frames** include file paths and timestamps in seconds. FFmpeg samples 10 evenly spaced points and adds frames around up to 8 possible scene changes. Short clips may yield fewer frames.
- **Audio** uses 0.1-second windows. `volume_onsets` marks sudden increases in volume. Identifying the sound requires listening.
- **Optional speech** requires whisper.cpp’s `whisper-cli` and a local multilingual GGML model. Pass `--model /path/to/model.bin` for timestamped `speech`. The skill does not download models. Real-model validation is pending.

Use only content you have permission to process. Media preparation runs locally. Frames and text shared with Codex are processed by the service you use.

Run `python3 -m unittest discover -s tests` to verify the installation. See [planned work](TODO.md).
