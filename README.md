# threads-video

讓 Codex 在收到 Threads 連結時，自動檢查公開影片、下載到 Mac 暫存目錄，並根據帶時間點的畫面回答問題。支援單篇貼文和多個分享短網址。

## 安裝

需要 macOS、Python 3.9 以上、curl、Swift 和 macOS SDK（Xcode Command Line Tools）。無需第三方 Python 套件。

```sh
mkdir -p ~/.codex/skills
git clone https://github.com/aaa913121/threads-video.git ~/.codex/skills/threads-video
```

開新對話，貼上 Threads 連結，或輸入「$threads-video 幫我比較這兩段遊戲影片的鏡頭和特效」並附上連結。若自訂 CODEX_HOME，請改用該目錄下的 skills。自動選用由 Codex 判斷，網路權限仍由執行環境控制。

## 單獨使用腳本

在專案目錄執行，將範例替換為公開貼文網址。

```sh
python3 scripts/fetch.py 'https://www.threads.com/@example/post/EXAMPLE' 'https://www.threads.com/share/EXAMPLE'
swift scripts/frames.swift '/path/to/1.mp4' 0.4 0.5 0.6
python3 -m unittest discover -s tests
```

每篇輸出一行 JSON，含輸入順序、暫存目錄、可取得的貼文摘要和影片資料。每支影片預設取 10 個等距時點，記錄實際解碼時間、JPEG 路徑、片長、標稱幀率及是否有音軌。腳本負責擷取，由支援看圖的助理解讀。腳本不轉錄音訊。請檢查每篇及各支影片的 error 或 status。

## 限制與隱私

僅擷取 Threads 公開頁面及嵌入頁列出的 MP4，每支下載上限設定為 300 MiB。登入限制、地區、平台改版、輪播或串流格式可能導致部分內容缺失。工具不使用瀏覽器登入資訊。影片與抽幀留在本機暫存目錄，未設定自動清除時間。交給助理檢視的影格會依所用服務的資料處理方式傳送。請只處理有權使用的內容，分享紀錄前移除私人路徑和貼文資料。
