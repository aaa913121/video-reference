# video-reference

原名 threads-video。把公開影片網址貼給 Codex，或提供本機 MP4，依時間點分析遊戲、特效和介面操作。下載、抽幀和音量分析在本機執行，內容解讀由助理完成。

## 安裝

需要 Python 3.9+、curl 與 FFmpeg 5.1+。macOS 有 Swift 及 AVFoundation 時可省略 FFmpeg，改用固定 10 幀，沒有聲音分析。其他平台來源另需相容的 yt-dlp。建議使用 Python 3.12。

```sh
git clone https://github.com/aaa913121/video-reference.git ~/.codex/skills/video-reference
python3 -m pip install imageio-ffmpeg yt-dlp
```

第二行適合在虛擬環境使用，已有 FFmpeg 和 yt-dlp 可省略。Windows 請用對應的 Python 啟動指令並將專案放在使用者的 .codex/skills 下。自訂 CODEX_HOME 時請改用其 skills 目錄。舊版使用者可把既有安裝目錄改名，再更新 Git remote 與拉取 main。若需要舊指令，可把 compatibility/threads-video 連結為技能根目錄下的 threads-video。開啟新對話後可直接貼連結，或指定 $video-reference。

## 要保留影片嗎？

預設不保留。可以直接說「比較這兩段，只保留第二支」或「下載前逐支問我」。已保存的原片不受快取清理影響。

在專案目錄使用下列指令，把 URL、ID 換成實際值。

```sh
python3 scripts/fetch.py URL
python3 scripts/fetch.py --ask URL1 URL2
python3 scripts/fetch.py --keep --output ./references URL
python3 scripts/fetch.py --local ./before.mp4 ./after.mp4
python3 scripts/fetch.py --finish ID
```

| 選項 | 行為 |
| --- | --- |
| 預設或 --discard | 抽幀後移除下載的 MP4，保留暫存圖片供查看 |
| --keep | 另存至 ~/Downloads/video-reference，或用 --output 指定資料夾 |
| --ask | 終端機逐支確認，空白或無輸入視為不保存 |
| --session | 暫留工作影片供補抽或試看。用完以 --finish 釋放 |
| --local | 只處理副本，原始 MP4 不變 |
| --finish ID | 清理這筆 JSON 的 session 對應工作目錄，不接受任意路徑 |

助理看完即清理。直接跑 CLI 請自行執行 --finish，超過 24 小時的工作目錄會在下次分析時清理。不是背景排程。強制中斷可能留下暫存，舊版無標記目錄不會自動刪除。

## 來源與輸出

- Threads 公開貼文與分享短網址使用嵌入頁。X、Instagram、YouTube 透過 yt-dlp 嘗試取得一支 HTTPS 單檔 MP4，不支援登入、直播、播放清單、分離影音或受限內容。這些額外平台仍待實站驗證。
- 每支下載目標上限 300 MiB，FFmpeg 分析最長 10 分鐘。按輸入順序每行輸出一筆 JSON，請檢查 error、status 和 clips。每支影片含 frames 的實際時間與路徑。基礎 10 個時間點，加上最多 8 個場景候選點前後的畫面，極短片可能較少。每 0.1 秒估算音量，volume_onsets 提示音量突增，不判定音源。
- 如已有 whisper.cpp 的 whisper-cli 和本機多語 GGML 模型，可加 --model /path/to/model.bin 產生帶時間戳的 speech。未安裝時不會自行下載。只使用有權處理的內容。助理讀取的影格和文字會依所用服務處理。
- 驗證可執行 `python3 -m unittest discover -s tests`。程式提供本機影片分析，操作錄影與專案比對由助理搭配各專案工具完成。
