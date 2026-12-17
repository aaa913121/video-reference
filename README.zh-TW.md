# video-reference

[English](README.md) · 繁體中文

這個技能讓 AI 程式開發助手能比較遊戲戰鬥、視覺特效和網站操作。貼上公開 Threads 連結或提供本機 MP4，技能會在本機抽幀並量測音量，讓助手 指出值得注意的畫面和時間點。

> 比較這兩段戰鬥影片。敵人的攻擊預警分別從哪一秒開始看得清楚？請標出時間，只保留第二支影片。

**預設不保留下載的影片。** 本機原檔維持不變。你可以請助手 只存指定影片，或每支都先問過你。

## 選擇安裝方式

需要 Git、curl 和 Python 3.9 以上版本，建議使用 Python 3.12。以下指令適用於 macOS 和 Linux 的 shell。**已實測 Codex 和獨立 CLI（macOS）**。其他助手的安裝方式依官方文件整理，尚未逐一實測。

| AI 程式開發助手 | 個人技能目錄 | 啟用或確認 |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `~/.agents/skills` | `$video-reference` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills` | `/video-reference` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `~/.gemini/skills` | `/skills list` |
| [Cursor](https://cursor.com/docs/context/skills) | `~/.cursor/skills` | 在 Agent 對話中指定 `video-reference` |

將下面的 `skills` 設為對應目錄。Claude Code 使用者請將第一行換成 `skills="$HOME/.claude/skills"`。Codex、Gemini CLI 和 Cursor 可共用預設的 `~/.agents/skills`，安裝一次即可。若現有安裝已能使用，無須另裝一份。

```sh
skills="$HOME/.agents/skills"
mkdir -p "$skills"
git clone https://github.com/aaa913121/video-reference.git "$skills/video-reference"
cd "$skills/video-reference"
python3 scripts/fetch.py --help
```

開啟新對話，附上連結或本機檔案路徑並說明想比較的內容。Gemini CLI 的 `/skills list` 用於確認技能已載入。助手需能執行指令和檢視本機圖片，下載公開影片另需網路權限。

**只用命令列**也可以。將專案複製到任意目錄，進入該目錄後依下方「終端機用法」操作。腳本會輸出影格和 JSON，畫面解讀可交由你選擇的工具完成。

### 影片處理工具

Mac 若有 Swift 與 AVFoundation，即可使用基本模式，最多抽取 10 幀，不含音訊分析。

要偵測場景變化與音量，請將 FFmpeg 5.1 以上版本加入 PATH。其他網站另需 yt-dlp。也可以用以下指令安裝到技能會自動偵測的專用環境。路徑沿用專案舊名 `threads-video`。已備妥兩項工具就可以跳過。

```sh
venv="$HOME/.local/share/threads-video/venv"
python3 -m venv "$venv"
"$venv/bin/python" -m pip install imageio-ffmpeg yt-dlp
```

從 `threads-video` 升級時，可將舊專案目錄改名為 `video-reference`，更新 Git 遠端網址後拉取 `main`。要沿用舊指令，可將[相容技能目錄](compatibility/threads-video/SKILL.md)連結到技能根目錄下的 `threads-video`。

## 適用範圍

| 來源 | 支援狀態 |
| --- | --- |
| Threads 公開貼文與分享短網址 | 已在 macOS 實測，讀取公開嵌入頁提供的 MP4。 |
| 本機 MP4 | 已在 macOS 實測，只處理暫存副本。 |
| X、Instagram、YouTube 和 Shorts | 實驗性支援，必須有 yt-dlp 能取得的公開 HTTPS 單檔 MP4。 |

Windows 和 Linux 尚待完整實測。每支影片的下載目標上限為 300 MiB，FFmpeg 最長分析 10 分鐘。不支援須登入的內容、直播、播放清單或影音分離的串流。

## 終端機用法

在專案目錄執行。請將 URL 換成實際網址並保留引號，ID 則換成 JSON 輸出的 session 值。

```sh
python3 scripts/fetch.py 'URL'
python3 scripts/fetch.py --ask 'URL1' 'URL2'
python3 scripts/fetch.py --keep --output ./references 'URL'
python3 scripts/fetch.py --local ./before.mp4 ./after.mp4
python3 scripts/fetch.py --finish ID
```

| 選項 | 檔案處理 |
| --- | --- |
| 預設或 `--discard` | 抽幀後移除下載的 MP4，暫留影格供檢視。 |
| `--ask` | 每支下載完成後詢問是否保存，直接按 Enter 就不保存。 |
| `--keep` | 另存到 `~/Downloads/video-reference`，也可用 `--output` 指定目錄。 |
| `--session` | 暫留工作影片供進一步查看，直到清理為止。 |
| `--finish ID` | 清理指定工作階段及其影格，已另存的影片會保留。 |

技能會要求 助手 在看完後清理。自行執行指令時，請對每筆工作階段執行 `--finish`。下次分析會清理超過 24 小時的工作目錄。沒有背景排程，舊版未標記的目錄也不會自動刪除。

## 解讀結果

每筆輸入會輸出一行 JSON。請檢查 `error`、`status` 和 `clips` 中各支影片的結果。使用技能時，助手 會根據這些資料解讀內容。

- **影格**附有檔案路徑與實際秒數。FFmpeg 先均勻抽取 10 個時間點，再找出最多 8 個可能的場景切換點，補抽前後畫面。極短影片可能取得較少影格。
- **音量**每 0.1 秒量測一次。`volume_onsets` 標記音量突增的時刻，辨認音效仍須實際聆聽。
- **語音轉錄**可選用 whisper.cpp 的 `whisper-cli` 與本機多語 GGML 模型。加上 `--model /path/to/model.bin` 可輸出帶時間戳的 `speech`。技能不會自動下載模型，實際模型轉錄仍待驗證。

請只處理有權使用的內容。影片預處理在本機完成，交給 助手 的影格與文字會由所使用的服務處理。

執行 `python3 -m unittest discover -s tests` 可驗證安裝。後續規劃見[待辦清單](TODO.md)。
