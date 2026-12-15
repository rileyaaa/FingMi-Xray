# 593 TV acceptance contract

## 593 TV 開發與測試追蹤

**2026-12-15 更新｜目前比對版本 `43b49e4`｜只涵蓋 Leanback TV。** 這不是發版驗收。先看 [客製功能與已知問題](#tv-priority)，再看 [全功能巡檢](#tv-sweep)、[分層測試證據](#tv-evidence) 與 [逐輪紀錄](#tv-history)。563／590 是需求對照，測試對象都是 593。另見 [Freestyle Android 11 模擬器交接與避坑](FREESTYLE-ANDROID11.md)。

**優先待解**：Android 11 的 ARM 轉譯環境中，兩個 ABI 都能進首頁、播放合成影片，但有效設定的離線檢查和全新安裝後的儲存都曾令程序重啟。原生 x86_64 的獨立測試不能證明 ARM 已修好；實體電視、真實片源和海信待機仍未驗收。

- ✅ 僅代表該列所寫的版本、環境及操作通過。❌ 已執行但未達標，包含中斷、證據不足及已確認的功能差異，原因分列。⬜ 尚未執行該項驗收。**未測不等於失敗，程式已改也不等於通過。**
- **候選**：未加觀測事件的 593 測試 APK，非上游原版或正式發行包。**轉譯雙 ABI**：Android 11／API 30、x86_64 模擬器轉譯 ARM64 和 ARMv7。**觀測版**：相同來源另加事件標記。**獨立測試**：只編入指定元件，不是整個 App。**主機**：JVM、Go 或桌面原生測試，非 Android。
- 「最近證據」保留最後一次實際跑過的版本；**不是全表都在最新版重測**。待測列寫的是通過條件。每輪只更新有新證據的列；同一項、同一層重測成功，才把 ❌ 改為 ✅，原失敗留在逐輪紀錄。只記去識別的結果，不附私人輸入或原始日誌。

<a id="tv-priority"></a>

### 優先：563／590 客製功能與已知回歸

| 編號 | 狀態 | 驗收項目 | 最近證據／通過條件 |
|---|:---:|---|---|
| X01 | ✅ | 設定入口與錯誤輸入 | `0cff502` 候選、轉譯雙 ABI：方向鍵進入設定及 Xray；無效草稿拒絕，取消未寫入。 |
| X02 | ❌ | 有效草稿只做離線檢查（B03） | `0cff502` 候選、轉譯雙 ABI：點擊後程序重啟。須驗證顯示結果、不儲存、不重啟。 |
| X03 | ❌ | 全新安裝後儲存最小設定（D09） | `0cff502` 候選、轉譯雙 ABI：儲存後程序重啟。不能算已持久化。 |
| X04 | ⬜ | 永久儲存、重新開啟、清除與損毀恢復 | 測 Android 金鑰儲存、失敗回滾、舊資料遷移；取消或寫入失敗要保留前值。 |
| X05 | ⬜ | 單條分享、剪貼簿、UDP 與分段設定 | 在 App 逐項核對欄位、切換及保存；歷史解析樣本只通過主機層 H01。 |
| X06 | ❌ | 舊版首次使用的憑證指紋確認流程 | `43b49e4` 功能比對：可手動填入指紋，尚不能視為首次提示、拒絕、確認及憑證變更整套流程已恢復。 |
| X07 | ⬜ | 手動測速與取消 | 只在按下按鈕時執行；檢查逾時、改稿、離開前景，不得寫入或干擾目前播放。 |
| X08 | ✅ | 手機傳送：顯示 QR 與關閉 | `0cff502` 候選、轉譯雙 ABI：分享及直播規則視窗可開啟、撤銷，未確認不帶入；僅驗電視端。 |
| X09 | ⬜ | 手機掃碼送出到電視儲存 | 兩種資料各驗一次實機送出、電視確認、另按儲存；加測拒絕、重送、過期、換網及關屏。 |
| X10 | ⬜ | 內建清單、預設選單、自訂分組與頻道 | 電視上驗預設關閉、內建與自訂聯集、別名與重複命中、取消勾選保留自訂設定、回看不自動套用。規則比對見 H13。 |
| X11 | ⬜ | 直播、點播及回看的手動切換；清單強制代理 | 驗每次播放的實際路徑，換來源、改線、退回、切換播放核心後不得沿用不相干設定。 |
| X12 | ⬜ | 指定區網頻道、清單內相同台名與原始分組 | 實播確認區網直連，切回一般頻道後重新判斷；主機曾誤擋，修正見 H03。 |
| X13 | ❌ | RTSP／RTSPT 在指定代理模式的舊版對等性 | `43b49e4` 功能比對仍有不支援路徑；拒絕不支援的請求不算代理播放成功，非實機播放結論。 |
| X14 | ⬜ | 關閉背景播放後釋放，返回只恢復原項目 | 實播檢查服務、工作執行緒與監聽器；另驗允許背景、手動停止、快速離開重進。 |
| X15 | ⬜ | 連續切台、切換服務與退出 | 候選整合驗證：可重用時不重啟，來源改變時淘汰舊請求；退出後無殘留及晚到重啟。獨立測試見 I03–I05。 |
| X16 | ⬜ | 原生 ARM 與真實播放 | ARM64、ARMv7 各重測 X02／X03，再核對直連與指定代理的真實直播、點播、切台與停止。不得以轉譯結果代替。 |
| X17 | ⬜ | 海信電視待機後網路晚到 | 實體遙控喚醒、同一 Wi-Fi 重連、網路延遲恢復；首頁、節目表、直播及點播不強退即恢復。 |

<a id="tv-sweep"></a>

### 全功能巡檢：上游與整合功能也要跑一輪

#### 安裝、首頁、片庫與設定

| 編號 | 狀態 | 驗收項目 | 最近證據／通過條件 |
|---|:---:|---|---|
| A01 | ✅ | 雙 ABI 測試包組裝及安裝 | `0cff502` 測試組裝成功；`43b49e4` 候選轉譯雙 ABI 安裝、雜湊與版本核對通過。非正式簽章或升級驗證。 |
| A02 | ✅ | 冷啟動與焦點 | `0cff502` 候選、轉譯雙 ABI：啟動 8 秒後首頁仍在前景、取得焦點；`43b49e4` 再驗首頁。 |
| A03 | ⬜ | 暖啟動、背景、程序重建及升級 | 驗返回原頁、選取位置、歷史與設定遷移；不以全新安裝代替升級。 |
| A04 | ⬜ | 首頁導覽與遙控 | 測首頁分頁、收藏、歷史、滾動後焦點、返回鍵、長按、數字鍵、全螢幕與彈窗焦點恢復。 |
| A05 | ⬜ | 個人設定檔與站點配置 | 新增、編輯、切換、刪除、備份還原；舊帳本、舊頁面或延遲回覆不可污染新設定檔。 |
| A06 | ⬜ | 一般與進階設定 | 語言、版面、顯示名稱、輸出內容、解碼、預載效果、彈幕、網路和快取；驗重啟後保存及重設。 |
| A07 | ⬜ | 檔案管理、儲存權限與本機媒體 | 檔案選取、資料夾、外接儲存、授權／拒絕／撤銷、損壞檔案、掛載中斷及重試。 |
| A08 | ⬜ | 模組、擴充與入口限制 | 驗載入、停用、缺依賴及載入失敗不拖垮首頁；確認 TV 不自動開機或誤走上游更新。 |
| A09 | ✅ | 背景播放設定保存 | `43b49e4` ARM64 候選：切換、重新開啟後值仍在，再還原。未證明播放服務已釋放（X14）。 |
| A10 | ✅ | 輸出及預載設定入口 | `43b49e4` ARM64 候選：兩個畫面都能進入、返回；未驗實際輸出或預載。 |
| V01 | ✅ | 合成點播配置與首頁 | `43b49e4` ARM64 候選：匯入後首頁顯示片目，可進分類；冷啟動重新取得設定和首頁片目。 |
| V02 | ⬜ | 片庫進階瀏覽 | 篩選、分頁、重新整理、空清單、重新匯入與來源失效。 |
| V03 | ✅ | 合成片庫搜尋 | `43b49e4` ARM64 候選：精確搜尋找到指定片名，搜尋記錄可見。 |
| V04 | ⬜ | 點播完整路徑 | 從片庫開詳情、選線選集、解析、首畫面與聲音、換源、斷線重試；合成和真實來源分記。 |
| V05 | ✅ | 順播／倒播與第二集（ARMv7） | `43b49e4` 未加觀測候選：初始狀態、切換到倒播箭頭、還原順播箭頭、分集倒序、還原正序五步均過。選第 2 集後收到新 MKV 請求，Android MediaSession 顯示第 2 集且正在播放，不只預載。 |
| V06 | ⬜ | 歷史、收藏與續播的持久性 | 跨重啟保存、定位、播放進度、刪除、切換站點或設定檔不串資料。 |
| V07 | ✅ | 合成片目詳情與首集起播 | `43b49e4` ARM64 候選從詳情頁播放第一集；ARMv7 候選另驗首集播放、暫停。未確認實際解碼核心。 |
| V08 | ✅ | 增加收藏與觀看歷史 | `43b49e4` ARM64 候選：收藏後可在收藏頁找到新項目，回首頁可見新增歷史。 |
| V09 | ⬜ | 跨來源搜尋與詳情更新 | 取消、重試、快換片名時，封面、簡介、演員及分集不得串片。 |
| V10 | ⬜ | 分集重繪、續集與預載 | 重繪與晚到的片源、上／下一集、跳片頭片尾、連播、重播與單集循環。 |
| V11 | ❌ | 順播／倒播與第二集（ARM64） | `43b49e4` 上一輪未選中方向箭頭，詳情頁焦點檢查未過；這輪只重測 ARMv7，不沿用結果。 |

#### 直播、播放器與系統整合

| 編號 | 狀態 | 驗收項目 | 最近證據／通過條件 |
|---|:---:|---|---|
| L01 | ✅ | 合成 M3U 匯入與開始播流 | `0cff502`、`43b49e4` 候選、轉譯雙 ABI：收到媒體片段請求且播放工作階段啟用。未判定長播音畫。 |
| L02 | ✅ | 遙控切台（D07，另加觀測） | `43b49e4` ARM64 觀測版：第一鍵轉為導覽焦點，下一鍵送達 App；約 1.14 秒見新台片段請求、資訊改變且續播。 |
| L03 | ✅ | 遙控切台（D07，未加觀測，ARM64） | `43b49e4` 候選：進入導覽模式後按一次下鍵，447 ms 後收到新台片段請求，媒體資訊更新且持續播放。快速上下連按與退出停止也通過。 |
| L04 | ⬜ | 直播來源、清單與備援線 | TXT、M3U、STRM、請求標頭、換線、失效源、中途取消與清單更新回滾。 |
| L05 | ⬜ | 頻道管理與定位 | 分組、同名台、收藏、台號、最後頻道與切來源。 |
| L06 | ⬜ | 節目表（EPG）與台標 | 正在播／下一節、跨午夜及時區、快取、切台時慢回覆不覆蓋新頻道；驗請求時機及路徑。 |
| L07 | ⬜ | 回看與直播互轉 | 選節目、時間窗與進度、空節目、切線、快轉及回到直播；核對來源與實際內容。 |
| L08 | ✅ | 遙控切台（D07，未加觀測，ARMv7） | `43b49e4` 候選：確認導覽焦點後切台，470 ms 後收到新台片段請求，確認已播放新台。未驗 ARMv7 快速連按。 |
| P01 | ✅ | 合成 MP4 播放控制（D08） | `0cff502` 候選轉譯雙 ABI 各 3 輪通過；`43b49e4` ARM64 候選再驗 3 段本機 MP4：啟動、暫停時進度已前進、續播與退出。 |
| P02 | ⬜ | Media3／ExoPlayer | 直播及點播分驗首幀、聲音、硬解／軟解、切換畫面與失敗回退。 |
| P03 | ⬜ | MPV 與跨核心切換 | 模組配對、載入、軟硬解、切換核心後進度、音量與靜音一致；驗畫面銷毀再建立。 |
| P04 | ⬜ | 串流、封裝與保護內容 | HLS、DASH、漸進式媒體、RTMP、支援的 RTSP、DRM；確認依賴可用，缺少支援時有明確錯誤。 |
| P05 | ⬜ | 視訊與顯示 | H.264、HEVC、VP9、AV1 等可用格式，解析度、畫面比例、旋轉、色彩、硬解回退及影像預設。 |
| P06 | ⬜ | 音訊與輸出 | AAC、AC-3／E-AC-3 等，解碼、直通、多聲道、音軌切換、音效預設、延遲、音畫同步及音訊焦點。 |
| P07 | ⬜ | 播放控制與遙控 | 倍速、快轉倒退、拖曳、反覆定位、緩衝中取消、片尾、停止、重播及遙控按鍵回饋。 |
| P08 | ⬜ | 字幕與翻譯 | 內封／外掛、線上搜尋下載、雙字幕、字型、手動與連動偏移、快速編輯、翻譯服務失敗。 |
| P09 | ⬜ | 彈幕 | 搜尋、載入、開關、同步、密度、切換影片後舊請求與畫面清除。 |
| P10 | ⬜ | 外部播放、投放與畫中畫 | 外部播放器無進度／零進度返回、投放探索及中斷；系統支援時驗畫中畫、回前景與退出。 |
| P11 | ✅ | 選擇 MPV 後從外部 VIEW 入口播放 | `43b49e4` ARM64 候選：EXO 改選 MPV，另開本機合成 MP4，暫停時進度超過 500 ms，續播、退出、重開仍選 MPV，再還原 EXO。非 V07 首集，不證明底層解碼器、聲畫品質或無縫熱切。 |
| P12 | ⬜ | MKV 多音軌及字幕切換 | `43b49e4` ARMv7 已播放獨立 MKV（P14），但焦點仍在其他視窗，沒有執行音軌或字幕控制。 |
| P13 | ⬜ | 緩衝取消與恢復 | 在受控延遲下取消，再次進入時能播放，無過期畫面或播放狀態。 |
| P14 | ✅ | 由外部 VIEW 入口播放獨立合成 MKV（ARMv7） | `43b49e4` 未加觀測候選：收到開啟回執、出現新樣本請求，Android MediaSession 顯示正在播放。僅驗起播，不等於選軌、字幕或聲畫品質已驗。 |
| N01 | ⬜ | 網路切換與恢復 | Wi-Fi／有線、離線重試、網路不變但 DNS／閘道改變、權限受限；檢查首頁與播放各自恢復。 |
| N02 | ⬜ | HTTPS、憑證與錯誤提示 | 一般可信來源可讀；憑證失效、名稱不符或降級須拒絕，畫面及錯誤記錄不得暴露來源。 |
| N03 | ✅ | 合成標記的日誌檢查 | `43b49e4` ARM64 觀測版：這輪合成直播、點播標記未出現在受檢的 Android 日誌。非所有資料與錯誤路徑的保證。 |
| N04 | ⬜ | 長時間穩定性與資源 | 長播、反覆換台與背景往返，失敗後恢復；量測記憶體、執行緒、描述符、播放實例及服務是否回收。 |

<a id="tv-evidence"></a>

### 分層測試證據：不替代整機驗收

#### Android 11 獨立元件（`43b49e4`）

| 編號 | 狀態 | 對照組 | 實際結果 |
|---|:---:|---|---|
| I01 | ✅ | 原生 x86_64 核心 | B03、D09 探針和單取版本共 3/3，均回報 26.11.9；最小啟停後兩個本機監聽器均釋放。不是 UI 儲存測試。 |
| I02 | ❌ | 轉譯 ARM 核心 | 同樣三項，ARM64 在首次 JNI 回傳前收到 SIGILL，ARMv7 收到 SIGSEGV。連只讀版號都失敗，不能推論為草稿資料錯誤或實體 ARM 必然崩潰。 |
| I03 | ✅ | 原生 x86_64 獨立 Binder 服務 | 使用候選的服務原始碼及真實 JNI。綁定、啟動、兩次檢查、拒絕過期操作、停止、再啟動、解除綁定與釋放監聽器均有回執。 |
| I04 | ✅ | 服務程序內觀測 | 首次 JNI 呼叫前確認只有一條 Java HandlerThread。跨停止與再啟動，19.637 秒內 156 次均為同一物件及執行緒 ID；銷毀後 23 次均未再見。 |
| I05 | ✅ | Java 與作業系統執行緒交叉核對 | 以首次 JNI 前確認的執行緒身分比對，51 份狀態快照均有效。Linux 同名工作項由 1 增至 8，不代表有 8 條 Java HandlerThread。僅獨立服務通過，非 ARM 整機驗收。 |

#### 主機回歸（以下是分項檢查，不能相加當 App 通過率）

| 編號 | 狀態 | 版本與範圍 | 實際結果 |
|---|:---:|---|---|
| H01 | ✅ | `522b1a7` 分享格式與原生橋接 | Go 合成案例 44/44，包含拒絕錯誤輸入。沒有連線到真實服務。 |
| H02 | ✅ | `544b8ea` 手機表單與電視草稿 | 模擬瀏覽器與記憶體內收件測試 10 案、380 項斷言。`3683adb` 另驗剪貼簿交接 50/50、手動測速觸發 20/20；非手機實測。 |
| H03 | ✅ | `9730643` 指定區網直播台 | 路徑判定 76/124 → 124/124；提交狀態 12/12。未驗真實區網播放。 |
| H04 | ✅ | `fe33fee` EPG 與台標請求時機 | 節目表歸屬 435/435、直播圖片 132/132、分線圖片 248/248。未驗電視畫面。 |
| H05 | ✅ | `3d07aa1` 關背景與釋放 | 直播／點播 41 情境、239 項檢查；連切 16 次僅啟動一次，請求執行器回收 17/17。Android 服務與引擎使用替身。 |
| H06 | ✅ | `ada09ec` 待機與預設網路切換 | 延遲恢復 12/36 → 36/36；查詢中網路改變 10/20 → 20/20。模擬 API 24、25、32、33、37 共 545/545。 |
| H07 | ✅ | `fe33fee` 清單、匯入與重開 | M3U 頻道識別 420/420、播放欄位 174/174；中斷匯入後保留原狀、重開各 28/28。 |
| H08 | ✅ | `fe33fee` 順倒播、詳情與遙控焦點 | 分集排序 44/44、重繪焦點 480/480、晚到來源 32/32、詳情 48/48。 |
| H09 | ✅ | `fe33fee` 首頁與切換資料 | 首頁操作 184/184、內容 90/90、舊設定檔退出 43/43、書籤歸屬 96/96、彈幕範圍 117/117。 |
| H10 | ✅ | `36ead2a` 外部播放器返回 | 無有效時間不得倒退，明確的零位置仍有效；603/610 → 610/610。未呼叫真實外部 App。 |
| H11 | ✅ | `522b1a7` 影音解碼與封裝 | H.264、HEVC、VP9 各 16 幀解碼比對；AC-3 直通 8 段位元一致；MPEG-TS 內 26 幀視訊、32 幀 AC-3。非電視硬解或擴大機驗收。 |
| H12 | ✅ | `522b1a7` 字幕與播放控制 | 字幕量測 4,606 項，音訊延遲面板 272/272；命令及 MPV 工作流程模擬各 28/28。不是 Android 雙字幕實播。 |
| H13 | ✅ | `43b49e4` 版本保留的既有規則測試紀錄 | 四種預設開關與自訂組合、73 項區域條目與別名、重複命中、排除回看。僅 JVM 規則，不是電視選單或播放。 |

<a id="tv-history"></a>

### 逐輪紀錄（時間為 UTC+8）

Actions 時間取啟動時間。狀態以該輪為準，**單項通過不代表整輪通過**。後續追加日期、版號、環境、改動、重測結果及未過原因，不刪舊紀錄。

| 日期／時間 | 版本與證據 | 該輪結果 |
|---|---|---|
| 2026-12-15 03:38 | `721baff` [#49375106540](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49375106540) | ✅ 8/8 步驟，含 `ada09ec` 待機相關來源、SDK 37 與雙 ARM 模組；非 APK 或真機測試。 |
| 2026-12-15 08:31 | `522b1a7` [#49429800122](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49429800122) | ✅ 8/8 步驟，含 `544b8ea` 手機傳送相關來源、媒體與橋接；非 APK。 |
| 2026-12-15 09:00 | `5df84fc` [#49434339229](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49434339229) | ❌ 11/14 步驟通過。CatVod 有 7 項依賴未解析，組裝中止，未到安裝。 |
| 2026-12-15 09:22 | `02b0d17` [#49437660995](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49437660995) | ❌ 13/14。測試用依賴對齊後，雙 ABI 可組裝、安裝、進首頁、顯示及關閉 QR、控制合成 MP4；未定位到離線檢查與切台所需控制項。 |
| 2026-12-15 09:31–09:47 | `9730643`、`fe33fee`、`3d07aa1` | ✅ 主機分別回歸指定區網台、EPG／台標請求及背景釋放（H03–H05）。Android 對應項仍待驗。 |
| 2026-12-15 10:04 | `ceb6ba7` [#49443672653](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49443672653) | ❌ 13/14。無效輸入撤銷已過；有效草稿測試出現程序異常標記，切台未證實，全新儲存未取得可操作的編輯畫面。 |
| 2026-12-15 10:43 | `0cff502` [#49449062954](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49449062954) | ❌ 13/14。雙 ABI 都有合成直播片段請求、MP4 各 3 輪成功；B03、D09 皆重啟，D07 缺介面樹。 |
| 2026-12-15 13:30–13:31 | `697096c`、`43b49e4` | 服務收尾時拒絕排隊中的再啟動；目錄與媒體採平台 TLS 驗證、拒絕 HTTPS 降級並減少錯誤訊息中的來源資訊。這是程式變更，不是測試結論。 |
| 2026-12-15 | `43b49e4` 候選與獨立元件 | ✅ 轉譯雙 ABI 安裝、首頁、合成直播起播；✅ 原生 x86_64 核心與 Binder 分項；❌ 轉譯核心仍在 JNI 失敗，外部採樣亦未完成。分見 I01–I05。 |
| 2026-12-15 | `43b49e4` 兩種 APK 分驗 | ✅ ARM64 觀測版確認首次方向鍵只切換導覽模式，下一鍵送達後 1,136 ms 取得切台證據。❌ 未加觀測的候選補測遇控制連線逾時，保留 L03。 |
| 2026-12-15 | 環境記錄 | 模擬器開機退出，未進 App、未讀取真實片源。這輪不修改任何功能狀態。 |
| 2026-12-15 | 第二次開機中斷 | 暫存空間不足，無法建立 Android 使用者資料，合成備援亦未啟動。仍未進 App，未送真實來源。 |
| 2026-12-15 | `43b49e4` ARM64 候選重測 | ✅ Android 11 轉譯環境重新安裝、進首頁。未加觀測的 D07 已取到換台證據（L03），D08 三段均過（P01）。此輪只有 ARM64，ARMv7 仍缺 D07 證據（L08）。 |
| 2026-12-15 | `43b49e4` ARM64 合成片庫與設定 | ✅ V01、V03、V07、V08、A09、A10、P11。❌ V05 未命中箭頭，其後失去預期焦點；原因未定。⬜ 第二集 MKV 多音軌及字幕未測。 |
| 2026-12-15 | `43b49e4` 獨立服務重測 | ✅ 程序內 156 次身分一致，銷毀後 22 次均未見。❌ 外部 21 次採樣均無法單憑名稱判斷（I04、I05）。 |
| 2026-12-15 | 本輪邊界 | ⬜ 未送真實片源；HLS、DASH、HEVC、VP9、AV1、AC-3、E-AC-3、緩衝取消恢復與待機巡檢未驗。後段監看中斷，未取得候選日誌檢查結果；N03 仍只適用於觀測版。 |
| 2026-12-15 15:16 | `43b49e4` 冷啟動與 ARMv7 候選 | ✅ Android 11 模擬器冷啟動、安裝、進首頁，合成直播 D07 從無介面樹證據改為實際換台成功（470 ms，L08），合成點播首集播放及暫停通過（V07）。 |
| 2026-12-15 15:16 | `43b49e4` 片庫與 MKV | ❌ 影片恢復但詳情頁未取得焦點，未完成排序與第二集（V05）；獨立 MKV 亦停在首頁焦點檢查（P14）。⬜ 未測音軌切換、字幕、真實片源或實體電視待機。 |
| 2026-12-15 15:16 | `43b49e4` x86_64 獨立 Binder／JNI | ✅ 不再只看工作名稱，以 Java 物件與作業系統執行緒身分交叉驗證（I03–I05）。上輪採樣無法辨識的問題已釐清；不改轉譯 ARM 核心失敗紀錄（I02）。 |
| 2026-12-15 15:47 | `43b49e4` ARMv7 候選排序與第二集 | ✅ Android 11 轉譯環境以未加觀測候選驗過方向箭頭切換與還原、分集倒序與正序還原；實際播放第二集（V05）。ARM64 本輪未重測（V11）。 |
| 2026-12-15 15:47 | `43b49e4` ARMv7 獨立 MKV 與範圍 | ✅ 正式開啟、樣本請求與播放三項均有證據（P14）。⬜ 焦點未進控制區，未測音軌或字幕（P12）；全程合成，未測真實片源或實體電視。 |

---

Pinned FongMi/TV source commit: `cdc311120b03c310f8b475ae89108b6e178a052d`.
Candidate Xray-core: official stable `v26.11.9`, `676eaf66f8f05d4d558ee7a74b4736623d3feeb9`.
Only Leanback TV ARM64 and ARMv7 are supported. This line does not modify old branches or the upstream Mobile experience.

A planned result is not evidence. Maintain these separately:
1. JVM/Go local contracts on synthetic non-routable data and loopback only.
2. Cold clean packaging and artifact identity for the exact revision and both TV ABIs.
3. Physical TV acceptance (clean install, saved settings, reference links, actual playback, Hisense sleep/long background/ordinary re-entry and DNS/network changes). A successful computer-only APK must not be called a passed Hisense test.

The station table records owner-approved exact Hong Kong/Macau/Taiwan names and aliases only. Default OFF is custom-only. ON is a union. Catch-up, manual mode and VOD are distinct conditions; the built-in table must never enable these itself. Never put usable shares or playback URLs in the repository or validation logs.

## Build inputs and current evidence

- Xray-core commit `676eaf66f8f05d4d558ee7a74b4736623d3feeb9` and upstream libXray API source commit `5a0f7d8d1c28b34afb5727b04b26a10f6dbac7e3`. In the Go graph these are `v1.260327.1-0.20261109052709-676eaf66f8f0` and `v1.261109.0`, fixed independently of release labels. Check `native-bridge/go.mod` / `go.sum`. The project bridge reimplements the needed legacy transformations; it does not reuse an old packaged JNI binary.
- The isolated bridge uses Go 1.27.5, Java 21 and the verified Android SDK/NDK. The separate Android build remains gated by the [AGP dependency graph](#official-agp-953-dependency-input-receipt-not-build-readiness) and the matched media bundle. Do not treat an unavailable SDK or an old media AAR as a passing build.
- Verified locally: synthetic JVM policy and HTTP message-chain contracts; actual pinned Go Core accepted all 44 legacy synthetic configurations and preserved the asserted KCP, Reality, TLS and URI semantics. 116 policy checks, nine separate scoped HTTP checks and a 44-case cross-layer draft-admission check use exact JVM dependencies and perform no network I/O. Older explicitly insecure shares that lack a trusted pin are not usable after reinstall until trust is deliberately established.
- Host integration, CTS/device compatibility and fresh TV builds are separate gates. The supported products are only ARM64 and ARMv7 Leanback APKs.

### Legacy Shadowsocks authority compatibility

The full-Base64 legacy form separates the endpoint at the **last** `@`, preserving `@`, `+`, `:`, percent sequences, and Unicode in the literal credential. The same historical test shape emits the same settings as normalized SIP002 for domain, IPv4, and bracketed IPv6 authorities. Existing WebSocket/TLS plugin host/path and explicit certificate verification are unchanged. The pinned Core still rejects retired AES-CFB; that is not a malformed-Base64 diagnosis or a reason to restore a cipher.

On an isolated Linux loopback with the pinned 26.11.9 core, the original full-Base64 link with `@` failed before starting; the corrected form and its SIP002 equivalent returned the same verified synthetic HTTP range bytes through an authentic AES-128-GCM peer. Standard full-Base64, SIP002, and the existing WebSocket/TLS plugin also passed. The real peer rejected a wrong credential, and a wrong plugin certificate fingerprint failed TLS before Shadowsocks authentication. The IPv6/encoding and malformed controls are offline checks, not Android app or TV playback. This host result is separate from the private AAR rebuild documented below; no APK or Android device test.

### Local synthetic Core connections

Separate Linux loopback tests ran the real pinned `v26.11.9` Core with the project's emitted configuration and synthetic peers. The 44 offline conversion cases are a different layer. The hashes below identify normalized local witnesses; no share strings, certificates, captures, or locally built archives are published here.

| Historical share shape | Verified behavior and boundary | Normalized local witness (SHA-256) |
|---|---|---|
| Trojan, literal `+` password and old trust flag | Actual TLS and accepted data with the explicitly confirmed pin; wrong pin fails before media, and an unenrolled legacy draft cannot start. | `10d95ab2298b13ba97181edc395f5d615f974875057025a1b94887b0c8d55f87` |
| VMess, old Base64 JSON | Original QR-shaped profile (alterId 0) actually connects and returns the fixed test bytes. It shares the Trojan witness, not all VMess variants. | `10d95ab2298b13ba97181edc395f5d615f974875057025a1b94887b0c8d55f87` |
| VLESS, gRPC/TLS | Real TLS/HTTP2 and expected authority/service with native VLESS authentication; wrong pin, wrong service and wrong UUID did not deliver data. Not proof for Reality, XTLS or XHTTP. | `19ea140d6a0bc04b4abbdf218050aefc3d5a92631493e7cc3c3b2c5c45bcafef` |
| Hysteria2, authority plus legacy multi-port form | Same emitted options, real QUIC authentication and a data read across a port hop. Wrong pin and wrong protocol authentication are separately refused. Not SOCKS UDP/media or IPv6 runtime proof. | `897e6965147b98f4a0b32c1397a764847255e28308695602fb20555d473c85d9` |
| Shadowsocks, whole-Base64/SIP002 and WebSocket/TLS plugin | Native AES-128-GCM peers returned the same test bytes after correcting the literal delimiter; wrong credentials and an incorrect explicit plugin certificate pin were refused. Retired AES-CFB remains unsupported. | `e2d5ec3cf080f06195c2917e92ec481b180a716e1222b1b42dde84622fc7769f` |

All five families were witnessed on local synthetic endpoints only. This does not verify an existing user profile, Android JNI, its network lifecycle, or TV playback and is separate from the Android library build below.

## Player / runtime component BOM (593 Leanback)

This inventory is for TV ARM64 and ARMv7 only. **Inherited source/blob** does not mean it has been rebuilt or tested. **Blocked / not adopted** means it must not be represented as part of a build. Source availability, a GitHub asset digest and a package with matching ABI folders are distinct from authorization to redistribute, API compatibility and playback success. Keep the supplier source revision, real per-ABI artifact hashes, build options/patches and notices together when authorizing an input. Do not record media endpoints, accounts or keys.

| Component and owner | Version, primary source, artifact identity | What changes here / license and confirmation |
|---|---|---|
| TV host, Exo/MPV orchestration, settings/navigation, engine selection and existing playback UI | Official FongMi/TV 5.9.3 `cdc311120b03c310f8b475ae89108b6e178a052d`, tree `f80f964d6df691027060f181a16faaed6b2d21d3`. [Pinned app and flavor setup](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/app/build.gradle), [host license](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/LICENSE.md). | Inherited GPL-3.0 source, with enumerated narrow project-owned TV hooks in [PROJECT.md](PROJECT.md). Players are not replaced; ARMv7/ARM64 are configured, but no 593 APK or physical playback exists. |
| Media3 / Exo Java bundle (common/session, data source/OKHttp, extractors, Exo playback HLS/DASH/RTSP, UI, preload, transformer/audio) | The signed reference DEX identifies nominal Media3 `1.11.1`; its custom producer commit, patches and AAR hashes remain **unknown**. TV links local AARs and references `AudioClipReader`, `BufferedPlaybackPcmCapture`, `PreloadedMediaItemQueue`, `IsoDiscPreparation` etc. [Exact Exo consumer](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerEngine.java). [AndroidX Media license](https://github.com/androidx/media/blob/release/LICENSE) and [official source](https://github.com/androidx/media) cover their public project, not proof for the customized bytes. | **Blocked.** Public unmodified references are Apache-2.0, but the 593 producer's precise licensable source/patch/toolchain bundle is unknown. Do not use an arbitrary AAR namespace match. The catalog's `androidx.media:media:1.8.0` is separate legacy AndroidX Media, inherited declaration only, not an advertised Media3 version. |
| MPV engine / mpvplayer Java+JNI | **Host build** requires exact `lib-mpvplayer-release.aar`, `libmpv.so`, `libplayer.so`, `libc++_shared.so`. [593 verifier](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/buildSrc/src/main/groovy/com/fongmi/gradle/MpvNativeLibraries.groovy) demands unified FFmpeg and the correct machine for **each ABI**. [mpv primary licensing notes](https://github.com/mpv-player/mpv/blob/master/Copyright); exact native mpv tag/config and producer/AAR SHA **unknown**. | **Blocked** for host. Do not confuse the downstream FongMi module's version 1.1.6 with an mpv core version. Keep actual license/build flags/linked libraries and build sources together; neither official runtime APK nor a fork's JNI folders fill the compile contract. |
| FFmpeg/codec extensions, optional Dolby Vision JNI | **Host build** requires exact `lib-decoder-ffmpeg-release.aar`, `libffmpeg.so`, `libffmpegJNI.so`; if present, `libffmpegDoviJNI.so` uses the same unified FFmpeg too. [593 source verifies DT_NEEDED and ELF](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/buildSrc/src/main/groovy/com/fongmi/gradle/MpvNativeLibraries.groovy). The signed reference host's unified FFmpeg version label and packaged ELF identities were statically observed (see the acceptance gates); complete producer SHA, build flags, external codecs and matching AARs remain **unknown**. | **Blocked**, required for both ARM ABIs. [FFmpeg's own licensing and corresponding-source checklist](https://ffmpeg.org/legal.html) depends on enabled options; do not choose LGPL/GPL or declare Dolby Vision support from the filename. No workaround with split `libav*.so` or empty JNI. |
| Libass / multi-track subtitle renderer, external fonts, transcript | Inherited host calls `LibassConfiguration`, `LibassPlaybackSession`, `LibassSubtitleController`, `LibassPlayerViewController`, `SubtitleTranscriptSession`. [Pinned subtitle integrations](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/app/src/main/java/com/fongmi/android/tv/player/exo/ExoSubtitleController.java); [public libass project license](https://github.com/libass/libass/blob/master/COPYING) is ISC. Exact library/wrapper revision, transitive fonts/typography dependencies and per-ABI hashes **unknown**. | **Blocked** as part of the compatible producer, no patches adopted. An arbitrary libass library does not implement Media3's custom player controls. |
| Disc/ISO/BD-J | Inherited Media3 disc code is part of the blocked bundle; independently installable BD-J runtime compatibility string from [593 packaging](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/buildSrc/src/main/groovy/com/fongmi/gradle/AbiApkPackaging.groovy) is `libbluray-1.4.1-openjdk8-zero-v1`, not a complete upstream revision receipt. [libbluray upstream](https://www.videolan.org/developers/libbluray.html) and [OpenJDK 8](https://openjdk.org/projects/jdk8/) are source references; no runtime producer/build or license bundle adopted. | **Inherited interface / not packaged here**. Module metadata below is downstream verification only. Not a source/bytecode replacement for missing ISO preparation or disc menus. |
| UDF filesystem reader (separate optical input slice) | Unmodified VideoLAN [libudfread 1.2.0 source](https://download.videolan.org/pub/videolan/libudfread/); SHA-256 `bb477cbd4cfbfc7787d9d05b71ee5e70430f5cfebf1297497f7e83547958050f`. [Ubuntu 26.04 signed archive](https://archive.ubuntu.com/ubuntu/dists/resolute/InRelease) lists identical original bytes in source package `1.2.0-2`. | LGPL-2.1-or-later, separate shared library, no upstream patches. New GPL-3.0-only TV JNI/DataSource adapter. **Independent verified candidate**: genuine Linux and API-24 ARMv7/ARM64 link; offline unencrypted UDF reads through Media3. **Not adopted as a 593 App dependency** and not demux, menu or BD-J. See [PROJECT.md](PROJECT.md) for receipts, boundaries and reproducible verification. |
| Hook and TVBus | Only inherited host AARs tracked at the pinned [app/libs tree](https://github.com/FongMi/TV/tree/cdc311120b03c310f8b475ae89108b6e178a052d/app/libs). `hook-release.aar` SHA-256 `50cb2376064781c79ec3708fe2c29d1c1efcec56cfb471b25172b433172cb9b7`; `tvbus-release.aar` `b759805bf99d6b9fd0ed4882d12614fc4431fc613ef7e3dcb963d8a35d2160b4`; both archives have no JNI payload. | **Inherited blobs, byte-inspected only**, no replacement or physical test. Standalone source version/license provenance not supplied by these wrappers; release review required, not a claim of source sufficiency. |
| Ancillary media libraries | [593 Gradle catalog](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/gradle/libs.versions.toml): [NewPipeExtractor](https://github.com/TeamNewPipe/NewPipeExtractor) `v0.26.5`, [Android RTMP client](https://github.com/mcxinyu/LibRtmp-Client-for-Android) `v3.2.0.m2`, [Glide/AVIF](https://github.com/bumptech/glide) `5.0.10`, [jUPnP](https://github.com/jupnp/jupnp) `3.0.6`. The same catalog records legacy `androidx.media:media:1.8.0`. | **Inherited version declarations only**; dependency downloads, transitive license notices, runtime ABI and actual AVIF / DLNA / RTMP behavior not verified here. No project-owned media-library patches. |
| Runtime modules for sources: Python, Node.js, QuickJS, Thunder | [593 profiles](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/buildSrc/src/main/groovy/com/fongmi/gradle/AbiApkPackaging.groovy) and [actual independent packager](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/runtime/build.gradle). [Chaquopy](https://chaquo.com/chaquopy/) declared 17.2.0 / Python 3.10; [Node.js](https://nodejs.org/) exact prebuilt version unknown; [QuickJS-NG](https://github.com/quickjs-ng/quickjs) compatibility string 0.17-v13, not producer revision. Thunder comes from the inherited Xunlei SDK blobs, supplier source/licensing not established. Blob digests and ABI evidence below. | **Inherited source or bytes, not separately packaged or executed by this branch.** The FongMi compatibility string and upstream license are not a review of a vendor blob, Chaquopy wheels or an external download. |
| Optional OCR / speech detection and transcription | Inherited OCR Google ML Kit (base and CJK `16.0.1` in catalog), Silero packaged host model SHA-256 `f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31` / [embedded MIT notice](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/runtime/src/silero/assets/speech/LICENSE.txt), [ONNX Runtime](https://github.com/microsoft/onnxruntime) `1.32.0`, each optional runtime profile controls artifacts. | **Inherited definitions; not built, not exercised.** ML Kit binaries are not public model source; this branch does not redistribute new runtime packages. These modules do not replace Media3's host audio clip/PCM or subtitle APIs. |
| Xray Core / libXray / gomobile and project bridge | **Networking, not a media engine.** [Xray stable v26.11.9](https://github.com/XTLS/Xray-core/releases/tag/v26.11.9) `676eaf66f8f05d4d558ee7a74b4736623d3feeb9` MPL-2.0; [libXray](https://github.com/XTLS/libXray/tree/5a0f7d8d1c28b34afb5727b04b26a10f6dbac7e3) `v1.261109.0` MIT. [golang.org/x/mobile](https://go.googlesource.com/mobile/+/197770444867) pinned `v0.0.0-20261011034528-197770444867`, BSD-style; transitive lock in [go.sum](../native-bridge/go.sum). Historical project AAR SHA-256 `62397cd726ebca37a9ddf5fc42497b76978f6b6583e31ccbe5ae0086452da154`; [repeatable bridge producer](#reproducible-offline-xray-android-bridge) current private candidate `5fb718ac5965513d7c275f4d1cb8be03f7ad2483fda8b6ad46d9ac1d88d116f6` for bridge source `7a27ae7`; prior repeatable snapshot `aec66ed665b3ebacbe547dae96388fe418e3965ad3f8e2d2a314b3046473f08e` predates the legacy Shadowsocks delimiter change. | **Built and verified as an isolated candidate** on actual ARMv7/ARM64 ELF with 16 KiB alignment; upstream Core/libs unchanged, new project bridge and TV-only session/route code. 44 positive synthetic parsing/configurations and negative trust cases passed. [Separate Linux loopback witnesses](#local-synthetic-core-connections) used true local peers; the private Android AAR was inspected, not executed. No external node, TV stream or APK was tested. Transitive notices need their own release review. |

Additional inherited binary receipts (SHA-256, verified against pinned files, not claimed as our runtime output):

- Node.js `libnode.so` ARM64 `2c591838e691f3d0f18f4c5e4232a75f467a08cea33d8637aa6ea5a8d47bc416`, ARMv7 `e9a2f2e6489398fb8968134f75ed385e27563ff2c56ec614b224d354e298511b`; ELF64 AArch64 and ELF32 ARM respectively, LOAD alignment 16 KiB on inspection.
- QuickJS runtime AAR `d6c42a48e9102739bc88c6c29949fd0d56cde1dc6694511f2c96e6eacc12a470` contains both ARM folders; wrapper JAR `a8ed7aaec3de6f62da4b2c1dbe12626012117bfed4306656df00c267de19913c` is managed. Presence is not app runtime evidence.
- Thunder `libxl_stat.so` ARM64 `16d89692e499316519e1da9d6431e31fd4692626c03a2f1509950582cea8521f` / ARMv7 `52093068e0ed5651d8565fb2f560de35d72cf73071319cf0d411be55b6983eba`; `libxl_thunder_sdk.so` ARM64 `22a3fafe7fcd0ed1a76d4b75efdad78f5017297c70d370022abf6b84a74500cb` / ARMv7 `e0837b42f7884fe50b99644607c8b0fb1ef996193dc2e28f11b07c43a59a9136`. Verified ELF64/ELF32, LOAD 64 KiB/4 KiB respectively; separated by the host packaging profile.
- Owned JVM validation uses [OkHttp](https://github.com/square/okhttp) `5.5.1` `4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047`, [Okio](https://github.com/square/okio) `3.18.1` `b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be`, and [Kotlin stdlib](https://github.com/JetBrains/kotlin) `2.1.21` `263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8`. These hashes identify Maven JVM test inputs, not transitive APK library bytes.

#### Supplier comparison (all NOT_ADOPTED)

- Official [5.9.3 Release](https://github.com/FongMi/Release/releases/tag/5.9.3) exposes app APKs only. The release-only git pointer `ca6641c0f9bb61a001f6c11c78debbd94e6403a9` is not the host source `cdc3111…`. Upstream TV ARM64 APK metadata digest `c273df292f4724b3bbc713cd908b9da27c13758589fe84d43336ca9d2e02346f`, ARMv7 `45168e0a605475ce97ec846f661e999a2039f6967b58a8be175cdf41edb3fbb5`. Both host APKs matched those digests and were inspected offline; neither was installed, executed or reused as a build input.
- The [current official module release](https://github.com/FongMi/Release/releases/tag/module) contains **runtime** MPV 1.1.6 (ARM64 `ddf409fe596845341d41a7717d453275ba9c09bf93d3fc61e7b79d19eb8399b2`, ARMv7 `134d3a6f1819d477a57d6ec13abbc07677bcda321ce7cd32ddb88d4fb84ad061`), BD-J 1.0.2 (ARM64 `fca661800b711724c6827748dc6b972f93d609bcd5756a12edae463bc7776e86`, ARMv7 `e9ee58c1f072c006318fbc12d3278ffcefd2d0a4fda37f164db3d602557eec4d`) and catalog metadata hash `e9df84abf31517634b638915ad3850cff976f43c78f2e39bcca356b436f4e16f`. Catalog asset `840420892` bytes (6,674) also match that catalog hash. It declares MPV `mpv-jni-ffmpeg-shared-v1` and BD-J `libbluray-1.4.1-openjdk8-zero-v1`, versions 116/102 and minSdk24 for both ABIs; those interface IDs match the pinned host. No `requiresHost` field is declared; actual MPV runtime packaging separately embeds native host-library hashes. Both MPV APKs matched those digests and were statically paired with the respective official hosts. BD-J here remains release metadata only. The current catalog is not proven frozen at 593, nor a source/compile input.
- Author public [FongMi/media main `b1af1b8`](https://github.com/FongMi/media/commit/b1af1b8fc3df798d35d619eae4169bbbf2ba5f98), [release `2bc2078`](https://github.com/FongMi/media/commit/2bc207851df311340767e913931ca7b28cab1794), [prior public baseline `3c2cbe8`](https://github.com/FongMi/media/commit/3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d) did not provide equivalent 593 producers. The author's [issue 817](https://github.com/FongMi/TV/issues/817) discusses unpublished 590-era media input; it's not proof about 593 by itself. All eight author branches checked in the current public tree lacked the required API set. The 591 host (`6bd5f44`) already expects customized PCM and audio clip APIs and 592 (`eb75f14`) already needs the later preload and MPV EDL inputs: a 591/592 label alone does not supply a matching compatible producer.
- Public [webhtv `0eedf2f`](https://github.com/webhtv/webhtv/tree/0eedf2f806dd569c95c82269945bb8ce30a5d495) and [Silent1566/webhtv `5411709`](https://github.com/Silent1566/webhtv/tree/5411709052632e7ea009a82d211dbf61e86177f1) provide older derivative source and ARMv7/ARM64 packaging, not exact Java APIs. Inspected source JAR inventories lack several sentinel classes, transformer is not in those bundles, and the [MPV service](https://github.com/Silent1566/webhtv/blob/5411709052632e7ea009a82d211dbf61e86177f1/app/src/main/java/androidx/media3/mpvplayer/MpvPlayer.java) lacks new EDL / PCM capture / audio-passthrough and subtitle-visibility interfaces. Their previously published Exo AARs were inspected using recorded SHA-256: WebHTV `47f90bd4fc52567738847ceb59c435ddeb6d35b987866d6899de87de3170bdf6` and Silent `e1ff563c9d14269aad2b1131bba18f701159a78fb6131a4558fc02fd560be080`. They have real earlier functionality, not a compatible 593 drop-in. Individual license/corresponding-source and the different native graph would still require review.
- Independently useful but not interchangeable: [AVBox ISO `4c978a1`](https://github.com/XiaochangXu/AVBox/tree/4c978a19145f2346616d89d9afd456ad46bd8700/app/src/main/kotlin/com/github/avbox/osc/player/engine/iso) is a different Kotlin resolver over stock Media3 1.11.1 (AGPL-3.0 project); [peerless2012/libass-android `0b3617a`](https://github.com/peerless2012/libass-android/tree/0b3617ace00b12aea552d0974978ca7e05a0c488) is an MIT wrapper with its own renderer model; [Lumera assrender `3542e5a`](https://github.com/LumeraD3v/assrender/tree/3542e5a2f099664d47832d03043bd499c1504a1a) provides an Apache-2 wrapper with separate native licensing/ABI review. None supplies the 593 API or fully substitutes ISO, MPV or dual subtitle behavior.
- Selection rule: use the *suitable* independently verifiable source and consistent Java/JNI ABI set rather than the latest label. Do not copy 590 implementation, binaries, build assembly, or private artifacts, and do not substitute a reduced Exo-only player without explicit scope approval.

#### Exact owned native proof cohort and notices

This is the source-built Leanback **proof**, not FongMi's published 5.9.3 AAR/JNI or signed MPV module. It does not supply the missing custom App media classes. [4ddef928](https://github.com/rileyaaa/FingMi-Xray/commit/4ddef92890c38dcb1fbdb9242bc3d4b3bf8d0d3c) is the normal strict-start layout. [3a390e40](https://github.com/rileyaaa/FingMi-Xray/commit/3a390e40b8e4d829a6b4f9f2cfcbf42550eff5fe) preserves its default bytes and eleven JNI methods on both ABIs. The source adds a **separate, default-off** proof with thirteen JNI methods, still one event receiver, no App activation, and paired MPEG-TS/SPDIF inputs bound to [the approved cohort](../scripts/mpv-surface-probe/OWNED_AUDIO_EXPERIMENT.md) SHA-256 `06883354f84a0c3ebfbf58c28d2ff8a1db43fa08969e33b593cff1a548277d61`. Do not mix files across profiles.

| Pinned source and source-archive SHA-256 | Actual build and original notices |
| --- | --- |
| [mpv 0.41.0](https://github.com/mpv-player/mpv/tree/41f6a645068483470267271e1d09966ca3b9f413), `ee21092a5ee427353392360929dc64645c54479aefdb5babc5cfbb5fad626209` | Both Android variants set Meson `gpl=true`, `libmpv=true` and AudioTrack enabled. The default upstream mode is GPL-2.0-or-later, **not** its own optional LGPL-only mode. Keep original [Copyright and license texts](https://github.com/mpv-player/mpv/blob/41f6a645068483470267271e1d09966ca3b9f413/Copyright), exact sources and [recipe's ordered patch receipts](../scripts/fingmi593-mpv-open-spike.sh): Lanczos allocation fix, public AudioTrack, post-clip PCM, frame tagging and owned segment guard with their helpers. No vendor JNI source is used. |
| [FFmpeg 8.1.4](https://github.com/FFmpeg/FFmpeg/tree/b591b1fc0f69af869a2462963b96ef8aeeb456b6), `8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac` ([release archive](https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz), [signature](https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz.asc)) | Both ABI/profile pairs have `GPL=0`, `VERSION3=0`, `NONFREE=0`, `JNI=1`. The demuxer/muxer flags are 0/0 normally and 1/1 only in the approved experiment. This is FFmpeg's LGPL-2.1-or-later configuration, not a license for the whole media set. Keep [LICENSE.md, LGPL text and applicable per-file notices](https://github.com/FFmpeg/FFmpeg/blob/b591b1fc0f69af869a2462963b96ef8aeeb456b6/LICENSE.md). |
| [libass 0.17.5](https://github.com/libass/libass/blob/0.17.5/COPYING), `2dca25c0e0c837ddf00b52011b3f82cac1e4ddd3ad018227806b0c2288864acc` | ISC notice for libass itself. The DSO incorporates static [FreeType 2.15.0](https://freetype.org/license.html) `93cd47eb719c325107f2d3cf087d06299e944c3b48a40b55537302304dea1dd5` (FTL or GPLv2), [FriBidi 1.0.18](https://github.com/fribidi/fribidi/blob/v1.0.18/COPYING) `1de5e8073d035388b71d0b2d452b1da1f8caeea8a7702997b401fe1b6250727f` (LGPL text), and [HarfBuzz 12.3.2](https://github.com/harfbuzz/harfbuzz/blob/12.3.2/COPYING) `6f6db164359a2da5a84ef826615b448b33e6306067ad829d85d5b0bf936f1bb8` (Old MIT and per-file notices). Retain all original notices and [static input recipe](../scripts/fingmi593-ass-open-spike.sh); do not describe the DSO as ISC-only. |
| [libplacebo 7.351.0](https://github.com/haasn/libplacebo/blob/3188549fba13bbdf3a5a98de2a38c2e71f04e21e/LICENSE), `716954501d9b76e6906fddda66febc5886493d0673dd265ec1e6e52f4e5cd7c6`; [GLAD 73db193](https://github.com/Dav1dde/glad/blob/73db193f853e2ee079bf3ca8a64aa2eaf6459043/LICENSE), `33dbeae44d8315ece57e14eba4b1b4a02ac5406d1c4f49cd20048c91522a6b9a` | Preserve libplacebo's LGPL text and per-file notices. GLAD is a generator; its notice distinguishes its MIT source from generated interfaces/specification notices. The two proof layouts use the same pins but have different libplacebo output hashes. Do not substitute one for the other. |
| [Android NDK r30 Linux ZIP](https://developer.android.com/ndk/downloads), 30.0.16248370, `753611f410d002cfcd3f3dc2ef49aad532089d3180b436c060a90bf0fcb64df2` | Google's archive SHA-1 `5107f898313790e449e87eee2183d9a20602dee9` matched. Targets: API 24, ARMv7 ELF32 ARM and ARM64 ELF64 AArch64. `libc++_shared.so` is the unchanged NDK prebuilt for each ABI; retain the ZIP's `NOTICE` and `NOTICE.toolchain`. Its ARMv7 `PT_LOAD` alignment is 4 KiB, ARM64 is 16 KiB; the authored bridge targets 16 KiB. This is not whole-APK alignment or device acceptance. |

**Staged ELF SHA-256, not released binaries.** “Both” means these exact byte receipts agree across the two variants, not across the two ABIs.

| Scope | DSO | ARMv7 | ARM64 |
| --- | --- | --- | --- |
| Both | `libass.so` | `45f2ee0dcc7840e4c447d0d025c7fbb8a12af0aeb6be2f4ad292029899e0f9a2` | `cf492b2dd150c7f6b383cd94dba3433efca4f21e2e7af309e9ca39d6adf81a62` |
| Both | `libc++_shared.so` | `2ee592c9ba3372da027384deb1070def5ae76f3ea2246bd447360faa73ac22f4` | `7466ed097631a564ed6bff0b47768caa76bf03270d2047b5a65c03f497b824df` |
| Normal | `libffmpeg.so` | `373ca30bafc9caa3b44d2f5b01ace1fe35d2b1f0785f22d4fcf4373353445969` | `31a186d8b7bccd4bfd9c09c404f55104ec857d0756c7feb2155d0cdd1dab3b0c` |
| Experiment | `libffmpeg.so` | `ff92ac23f4793c46c017affdaf1916585ac61b842e8b3d257270d0b12d6a6a3e` | `70ec06eb0fda0090e2ec6f881c1e436d3db84cd8a36dba13f09126228d2d30c3` |
| Both | `libffmpegJNI.so` | `ce5978582e197dbf55c8389596385152046e9aacfd29c09ef96509825183b9d2` | `89baf64b264463ab30aa4c93c2b81707ac639df2167df9385970d6bbfc585f29` |
| Normal | `libfingmi593-owned-stream.so` | `8a0667208de4333e1b8b86cda2be957668ef53562b31b5e8bfb723ff4e74f46b` | `7aa2f1bbe33f8c97de49120de23e923c00bb42875d28906bfe32298fd1b1bb75` |
| Experiment | `libfingmi593-owned-stream.so` | `43659f97540a53670e47fa9052faa33c7b0e66d45fcc64038ec244a578126811` | `39d7548c208a5104c73f45c768b81d5c725b388a159548357d69b274ca84e549` |
| Normal | `libmpv.so` | `c873d93115eed1992c7bbd8fb91a73e185599313ea9ab54e2de470c88dc0635c` | `d0791c88275a480425757bd9756f1ba8b55e680fd9ce1efcf38db38bfe29647e` |
| Experiment | `libmpv.so` | `f59eee7a80d1476a790107c2571b08cd02666aabfbe946501c4c542aa72dffdb` | `62a0a98facef0a7456ee83e6049f852b836473d85b292acec492ff167a27377e` |
| Normal | `libplacebo.so` | `6e2c667b3628d22d3e1861ab16e991132cff9c3c99757b8f79a2d003c50f1c13` | `2612c9c12de5483d387d6746d9c407e73f381118274e2327e779d3a89f075e55` |
| Experiment | `libplacebo.so` | `dd1b4dabdee55ee1a2cd0f0ff5863ee06670bc63edc9a74c08d84dc9645259ff` | `0a255a4dd0d146168065459ad0637ba7542f51fbbfef76312a631b3170236eac` |

**Only a host validation classpath.** These stock artifacts do not implement the official custom 593 Media3 or MPV classes. The [pinned runner](../scripts/mpv-surface-probe/run-progressive-input.sh) binds them before any test:

| Test input (not an APK dependency) | Exact SHA-256 |
| --- | --- |
| Google [Media3 Common 1.11.1](https://dl.google.com/dl/android/maven2/androidx/media3/media3-common/1.11.1/media3-common-1.11.1.module) AAR / extracted classes.jar | `50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b` / `6ccfbd7e31867c81b4c213332000ebc8111daaee2ff780ca7c3b6c1d1e6c9f4d` |
| Google [Media3 DataSource 1.11.1](https://dl.google.com/dl/android/maven2/androidx/media3/media3-datasource/1.11.1/media3-datasource-1.11.1.module) AAR / extracted classes.jar | `490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b` / `b9c76f3740a48fc2e17ae7333f934396acc4bf713f25b5a2ccdf30e9125bd480` |
| SDK 37.0 r02 android.jar typecheck / API 34 [Robolectric android-all](https://repo.maven.apache.org/maven2/org/robolectric/android-all/14-robolectric-10818077/) host framework | `bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177` / `6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977` |
| Gradle-bundled Guava 33.4.6-jre in this runner | `958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716` |

The real JVM proof used local [JBR 21.0.13.1](https://github.com/JetBrains/JetBrainsRuntime/tree/03394265dd30a62b87d02d6e2e3145a3f5813bb3). Its toolchain, SDK/JDK, stock [AndroidX](https://github.com/androidx/media/blob/1.11.1/LICENSE) and [Guava](https://github.com/google/guava/blob/e7a6a200d7171c78774d5805be77351b7b84eab5/LICENSE) references, host framework and JNI property fixture were not bundled. Their notices do not establish rights to unrelated vendor binaries.

**Fonts are test-only; do not package these fixture copies.** The ASCII DejaVu Sans fixture retains its [upstream notices](https://dejavu-fonts.github.io/License.html). CJK controls used exact upstream [Noto Sans](https://github.com/notofonts/noto-fonts/blob/c58682b28b18fd5d3755f4371635f862870c1531/hinted/ttf/NotoSans/NotoSans-Regular.ttf) blob `7e9c1696ae43d387278f5fae47a2590dd6f1b0f8` and [Noto Sans CJK Sans2.004](https://github.com/notofonts/noto-cjk/blob/523d033d6cb47f4a80c58a35753646f5c3608a78/Sans/OTC/NotoSansCJK-Regular.ttc) blob `a2033d0e4e53f568c3f418a7d5d8c951af3f76c1`. Keep original copyrights and both OFL-1.1 notices ([Noto Sans](https://github.com/notofonts/noto-fonts/blob/c58682b28b18fd5d3755f4371635f862870c1531/LICENSE), [Noto CJK](https://github.com/notofonts/noto-cjk/blob/523d033d6cb47f4a80c58a35753646f5c3608a78/LICENSE)). No fixture fonts or host test data were added to the App, AAR or sidecar. Android font routing remains unverified.

**Publication requires review of the actual binary set.** Retain original notices, matching corresponding source and all local modifications, producer scripts/config and confirmed hashes together. Assess obligations for the actual combination and delivery method, including GPL source and LGPL replacement/relinking where applicable, the statically built libass dependencies, and Android toolchain/source notices. [FFmpeg's own checklist](https://ffmpeg.org/legal.html) is one reference; default ELF linkage, a license URL and matching hashes are not clearance, a reason to redistribute an official sidecar, or proof of signing, installation or playback.

#### Sidecar signer and native pairing

[RuntimeModule.verifyPackage](https://github.com/FongMi/TV/blob/cdc311120b03c310f8b475ae89108b6e178a052d/catvod/src/main/java/com/github/catvod/utils/RuntimeModule.java#L487-L497) requires the installed/downloaded module's signing certificate set to match the running application's certificate set. A newly signed 593 cannot simply install official/previous-signer runtime APKs even if the package, host profile and ARM ABI match. If a feature requires a module (MPV, BD-J or one of the explicitly external source/OCR/Silero modules), preserve the verification: rebuild the needed module from authorized inputs, match host libraries and ABI metadata, and sign it with the same new 593 key after separate owner approval. Do not re-sign another publisher's prebuilt APK to bypass provenance, trust an unrelated signing certificate, or turn off the host checks. MPV also verifies the packaged host `libc++_shared.so` hash. No fresh runtime package is currently available from this branch, and no key has been generated.

#### External media directory and verification

Use the same approved absolute external directory and receipt SHA-256 for Leanback and the separate MPV runtime: `-PfingmiMediaDir` and `-PfingmiMediaReceiptSha256`. Before either Gradle invocation, run `python3 scripts/fingmi593-media-preflight.py "<receipt>" --expected-receipt-sha256 "<approved digest>"` (Python 3.11+). The approved JSON binds the TV source, origin/permission evidence and every AAR hash. Gradle materializes approved independent copies in checkout-local ignored build output and both graphs share the content-addressed snapshot. A partial or mismatched copy is not exposed to compilation. Mobile and non-MPV runtime keep their existing inputs. This is input identity verification, not proof of ownership, linkage or availability of a compatible media set. See [shared media verification](RECOVERY.md#same-media-lock-for-the-tv-host-and-mpv-runtime).

### Official-baseline acceptance gates (TV only, not a release)

Keep **observed official reference**, **owned host/ELF witness**, **built Android app**, and **physical TV** as separate verdicts. These are ordered admission steps, not instructions to fetch or install official APKs as dependencies. Use generated inputs and the exact approved cohort only. A later gate remains open even if an earlier one passes.

| Gate / how to check | Pass condition and evidence boundary |
|---|---|
| **1. Read-only official reference pair** | Both official 5.9.3 Leanback hosts and the corresponding official MPV 1.1.6 sidecars matched their public SHA-256 and same v2 signer on static inspection. The hosts have identical DEX and separate ARM ELFs. Their unified FFmpeg/JNI and C++ runtime stay in the host; the sidecar carries `libmpv.so` and `libplayer.so`, no DEX. The sidecars' stored host C++ digests, own payload sizes/digests, and the exact ABI match. Each host's 22 declared MPV JNI names and each sidecar's 282 versioned FFmpeg imports have a matching official provider; this is not a loader, native calling-convention or playback test. [Official host assets](https://github.com/FongMi/Release/releases/expanded_assets/5.9.3) and [sidecar assets](https://github.com/FongMi/Release/releases/expanded_assets/module) are references only. |
| **2. Owned launch/resume/audio**: [tracked native profiles](../scripts/mpv-surface-probe/OWNED_AUDIO_EXPERIMENT.md) and [local audio witness](../scripts/mpv-surface-probe/run-audio-witness.sh). | Only the exact restored preference plus matching receipt from the original MPV event receiver may authorize a fresh load. An independent Linux proof retired the old source/render handle, ignored an unrelated reply, loaded only the latest authorized request once, and observed PCM→AC-3→PCM plus a new same-scope frame. Cancellation or a wrong restored value does not start the new item. Keep the existing strict-start profile and separate default-off experiment; these host/ELF proofs are not Android audio output, HDMI, automatic engine switching or App activation. |
| **3. Optical lifetime**: run the [tracked admission replay](../scripts/optical-admission-check/replay.sh) and keep these acceptance cases when wiring a real player. | The existing protected ISO refusal must not fall back to the inherited direct/cache path. Independent clear DVD and Blu-ray Linux checks opened two different owned permits for the same image: after replacement, the old actual delayed read was rejected without touching the destination, closed once, and the new one continued. A deliberately unrevoked old lease exposed old bytes in the control. Require actual source revocation and callback fencing, not just equality of image URI. No adopted optical engine, DRM, menus, BD-J or Android runtime pass. |
| **4. Scoped HTTP**: use the [host carrier replay](../scripts/mpv-surface-probe/run-progressive-stream-host.sh) with its approved HTTP inputs and the [range gate](#owned-mpv-http-partial-responses-must-match-the-requested-byte-range). | Freeze the existing typed `Call.Factory`, auth and headers with the selected request; refuse an equally named source with different ownership before load, never silently reopen through a generic factory. Separate Linux loopback fixtures played different synthetic audio through two exact factories at the same URI and canceled the old blocked read without copying bytes or stopping the new native clock. This proves the selected HTTP boundary, not the missing App `MpvPlayer.Builder`, production TLS, adaptive/optical routing or TV playback. |
| **5. Complete dependency inputs, then real Leanback compile**: run the [approved-media input gate](../scripts/fingmi593-media-preflight.py), [Builder/type contract gate](../scripts/fingmi593-mpv-link-check.py) and check the [AGP receipt boundary](#official-agp-953-dependency-input-receipt-not-build-readiness). | Require an authorized, coherent set of custom Media3 classes and real MPV Builder/JNI/FFmpeg for both ABIs, one approved external media receipt for Leanback and MPV, and an actually resolved AGP 9.5.3 graph with the product's unchanged JetBrains JDK criteria. Then compile the real Leanback variant. Stock Media3, a partial Gradle graph, source-only host tests and renamed fixture JNI cannot satisfy these. The host subtitle proofs use real stock types but do not supply the five custom subtitle calls, Android Loader/Looper, or two simultaneous text renderers. |
| **6. Packaged and real-device gates**: use the [paired verifier](../scripts/fingmi593-verify-mpv-pair.py) only on separately authorized completed artifacts, then test Android and TV. | Match package, ABI, hash-locked host/module inputs and the same approved new signer for both pairs. The official host declares boot/quick-boot receivers; keeping **no boot autostart or always-on recovery** in 593 is intentional. Verify packaged boot declarations separately from ordinary foreground reopen or user-started LAN/DLNA. Test true Loader/Looper, actual playback/seek/selection, clean install and Hisense wake/reopen on appropriate devices; no Android guest boot was attempted on the Linux host: no approved emulator or system image was present and KVM was not exposed. An x86_64 guest can help with managed/UI checks but is not dual ARM or OEM acceptance. |

Verified official binaries are not build inputs. The signed official FFmpeg reports `19e35b1`; the public [matching version-header commit](https://github.com/FFmpeg/FFmpeg/commit/19e35b1cecd98ddd517573056526ba3c84a6fb79) provides context, not a build or provenance attestation for all patches. The owned source proof is FFmpeg 8.1.4; neither ABI resolves those official versioned sidecar imports against that proof. Do not combine either provider with the other cohort or bypass signer checks. Source-proven behavior, an input receipt, and a passing paired APK check are still not physical playback or distribution permission.

### TV settings local evidence

The TV has separate explicit clipboard-to-draft and offline check / Save actions. There is no launch-time clipboard inspection, remote clipboard collection or content URI resolution. For the separate, opt-in cleartext LAN form see the phone draft section below. Valid synthetic cases used for the native matrix are also checked for lossless TV draft admission; this is not physical clipboard or pin enrollment acceptance. A settings write that Android publishes only in memory is not accepted following a failed commit; test cases check restoration/fail-closed outcomes and stale ownership. Any required phone QR sharing still needs its own protected transport. The new settings paths do not depend on the missing Media3 producer.

The framework-only TV recovery adapter compiles against the official SDK too. Screen/wake and meaningful network identity tests exercise stale owner replacement, duplicate events and unchanged/reordered/transient DNS. They do not use simulated Media3 producers and do not attest physical screen, player, or DLNA behavior. An additional isolated production-class DEX was emitted using JDK 21 and the official Build Tools 37 D8 (`9.2.4-dev` SDK revision) targeting API 24 and read back by `dexdump` (`scripts/fingmi593-owned-dex.sh`); this contains the new framework guard and settings classes only, not the inherited app, complete merged DEX, APK or a device run.

## Packaging permission boundaries

The upstream Pages deployment workflow is not part of this TV product and is omitted from this branch only. The read-only dependency checks below do not establish a product validation build, signing run, or release. Only when the exact candidate has passed its offline matrix may an intentional `.ac-trigger` change on this branch run one unsigned, read-only validation. Other pushes do not run signing and this path never receives key material or publishes a release. Manually signed builds and release promotion are separate; GitHub's manual entry must exist at an existing path in the default branch. Do not change retired product branches to add a trigger.

Repository Actions Secrets are the planned ephemeral CI source. Do not place their values in shell traces, Git, ordinary test reports, or chat. The contemplated repository recovery material must be encrypted, with unlock information in separate owner custody; no key or recovery material has been generated here. Before release verify the recovered certificate equals the APK signer, both ABI identities, absence of private inputs, and separate owner permission. Same package/new signer is intentionally a clean installation and not an in-place transition.

## Local checkpoint: 2026-12-09, not an APK

- SDK input: official Google repository manifest r02 `platforms;android-37.0` SHA-1 `ed8ebf7f8822a4de5686d427f237d2fa30ff7410`; Build Tools 37.0.0 `70954e99f4c3d9d46ee70fa32624672fe7cd6ebe`; r30 NDK 30.0.16248370 `5107f898313790e449e87eee2183d9a20602dee9`. Package hashes were checked before use.
- Historical real Android Xray AAR SHA-256 `62397cd726ebca37a9ddf5fc42497b76978f6b6583e31ccbe5ae0086452da154`, generated from `scripts/fingmi593-native.sh` using official Go/NDK inputs. Verified embedded classes.jar, ARMv7 (ELF32 ARM) and ARM64 (ELF64 AArch64) with all ELF LOAD segments aligned to `0x4000`, and manifest API floor 24. Preliminary AAR `903fea9d…` is superseded. The earlier owned Settings/Store/Service and HTTP-factory slice linked the historical AAR, SDK37 and upstream-matched OkHttp. The current general JVM smoke also needs the now-expanded Media3/CatVod classpath. Neither earlier nor current bridge evidence constitutes a full Gradle APK or host compile.
- Expanded Go/Core suite: 44 successful synthetic share projections and explicit negative cases for unusable or untrusted profiles. 26 historical native cases plus 13 v2rayN and five synthetic real-shape cases. This is a buildable offline configuration proof, not TLS/live playback/interoperability evidence.
- Full TV blocker: public FongMi/TV `cdc3111` only includes hook and tvbus AARs; the app expects extra matching Media3/MPV binaries in its fileTree, without a public dependency coordinate. Official FongMi/media `b1af1b8` / `2bc2078` scans and [upstream issue 817](https://github.com/FongMi/TV/issues/817) do not supply the missing matched set. Simple source scan reported 80 nonmatching imported names for the main/Leanback host (including nested types), not a count of all incompatible signatures. The issue predates 593; the actual 593 build keys and public source were independently checked. A separate method-level check located 57 actual call sites in the app source. Three inspected official Media3 1.11.1 AARs supply five independently checked stock Java descriptors, but their `ExoPlayer`/`Player` types lack the app's dynamic-subtitle query and both add-subtitle call shapes. The available owned MPV bridge's generated header, DEX and both ARM ELFs agree for ten JNI methods; a same-name wrong return type was refused by both NDK compilers. Those are positive controls only. The actual missing `lib-mpvplayer-release.aar` must bind its `MpvPlayer` classes to both ABI `libplayer.so` implementations by corresponding source/generated registration evidence, together with the matching `lib-decoder-ffmpeg-release.aar` and custom Media3 set. The upstream installable APK is not that input.
- Missing examples: MPV EDL/native audio capture and subtitle visibility, Libass player/subtitle session and font controls, ISO/BD-J preparation, new audio-clip/type/transcript utilities, decoder/track settings and preload queues. The 590 patched media assemblies do not build the 593 consumer contract. `scripts/fingmi593-media-preflight.py` rejects missing source receipt, missing matched bytes or missing foundational APIs; a passing input gate would still need real full Android compile.
- A genuinely open Exo-only compatibility route would require explicit new scope, real ordinary formats and owned TV feature tests, and separately mark unsupported inherited MPV/disc/translation/advanced subtitle features. Do not ship a cut-down pretend 593. Exact compatible AARs plus verified origin/distribution status are the path to full parity.

## Public source import receipt (not a Gradle build)

GitHub's `FingMi-Xray_5.9.3-clean` initially read back at `a6d66a7a40249db5c4bbf01d22a9e095f2b0abfd` on 2026-12-09. This is the clean upstream ancestry ending in official `cdc311120b03c310f8b475ae89108b6e178a052d`, followed by the original five 593 development commits. The one-time [import run 48341126828](https://github.com/rileyaaa/FingMi-Xray/actions/runs/48341126828) verified the closed history and bundle digest, brought the first two commits in via their original chain and advanced the remaining three fast-forward only. It deleted its own temporary operations branch after checking the 593 head and the two unchanged old branch heads. There is no import workflow on the product branch and no routine per-commit validation or release got triggered. The job used only its scoped repository token; no APK, signing, release, or paired media producer was involved.

### Protected Leanback Live STRM admission

The Leanback Activity captures its network choice and exact request lease before the ViewModel enqueues URL work. `LiveApi.resolveUrl` uses the **same** HTTP `.strm` classification as the inherited extractor. For a protected pointer the ordinary `Source` callback is never called: the raw locator stays in the in-process result, tagged with that lease. The TV opens its already-supported scoped session and allows only that exact Call.Factory and still-current playback binding to fetch the pointer. The scoped HTTP decoder accepts a bounded UTF-8 body and one valid public HTTP(S) media URL; canceled/moved owners cannot deliver that result. Scope changes and Android binding loss cancel the pending pointer. An HTTP origin change strips auth and other non-allowlisted headers before native playback. Missing/expired/rejected scope does not retry the pointer directly.

Measured locally: **12** executable tests of the actual admission gate, **10** of the same-factory loader, **19** synthetic-response decoder tests, and **13** assertions parsing the actual `LiveApi`, ViewModel, Activity and factory Java source topology without type-resolution stubs. Owned production classes compiled using actual Android SDK37 and isolated D8 API24 emitted 90,196 bytes (SHA-256 `f1e842aa88ce1de3ec71621367482fffcf96de0be686c44436be2a3ba20f0a01`); no test connected to a media server. Existing policy/HTTP/share tests and the Media3 preflight were rerun.

Still **not end-to-end tested**: Android activity/runtime, installed service/Binder, actual concrete player, formats/null ownership quirks, and the full APK all require the matched Media3/MPV inputs. The standard non-protected and Mobile paths retain their inherited extractor flow. Plain Live direct HTTP/other extractors, external media-browser sessions, VOD and auxiliary requests are not proof of universal Xray routing here. Manual protected catch-up `.strm` refuses safely before the original extractor because catch-up formatting needs a resolved media URL; timed catch-up parity remains undone.

## Independent player producer: unified FFmpeg and stock audio JNI

**Evidence scope: open-source prototype only, not adopted by Gradle.** The existing 593 playback dependency gate still applies. The prototype replaces a missing *producer* for one native dependency without using 590 code or artifacts or changing any installed feature. It does not supply the complete host media AAR or use opaque extracted libraries.

| Evaluated component | Pinned provenance and role |
|---|---|
| FFmpeg 8.1.4 (LGPL-2.1-or-later configuration), [official source release](https://ffmpeg.org/download.html#releases) / [source commit](https://github.com/FFmpeg/FFmpeg/commit/b591b1fc0f69af869a2462963b96ef8aeeb456b6) | The [release tarball](https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz) (SHA-256 `8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac`) is authenticated against the upstream [PGP signature](https://ffmpeg.org/releases/ffmpeg-8.1.4.tar.xz.asc) and [signer](https://ffmpeg.org/ffmpeg-devel.asc) with the full release-page fingerprint. FFmpeg's source is unchanged; the new build links selected PIC archives into one shared library, with a constrained symbol export table instead of disabling ARM64 NEON. Filter and software-audio test options are in the script; this restricted file-only experiment is not the final playback feature matrix. |
| AndroidX Media3 1.11.1 software-audio JNI (Apache-2.0), [exact upstream source](https://github.com/androidx/media/blob/8c6678b657ede1e7883fc164ef73ed483c7796c3/libraries/decoder_ffmpeg/src/main/jni/ffmpeg_jni.cc) | The unchanged [JNI input](https://raw.githubusercontent.com/androidx/media/8c6678b657ede1e7883fc164ef73ed483c7796c3/libraries/decoder_ffmpeg/src/main/jni/ffmpeg_jni.cc) is pinned by hash, compiled against the candidate headers and linked dynamically to the single `libffmpeg.so` for both ARM ABIs. This is the public Media3 audio extension's JNI only, not the absent 593 video/Libass/MPV Java APIs. Its shared C++ runtime must come from the same eventual Android NDK producer graph, not an unrelated ZIP. |

Reproduce locally on Linux by placing those four public inputs in a standalone source directory with the filenames in the links, using the official Android NDK r30 (`30.0.16248370`) and running:

```bash
ANDROID_NDK_HOME=/path/to/ndk/30.0.16248370 bash scripts/fingmi593-ffmpeg-open-spike.sh /path/to/source-inputs /path/to/new-output-directory
```

This does not download the inputs, require a real media URL, or run Gradle/CI. The two Android ELF files per ABI must have their expected machine/class, 16 KiB LOAD alignment, correct SONAME, no text relocations, no split libav dependencies, and a real JNI registration export linked to the unified library. A related Linux build from the same sources actually decoded six synthetic clips (AC-3, E-AC-3, DTS, AAC, FLAC and TrueHD) to non-silent 48 kHz PCM. A generated 25 Hz video produced 37 moving output frames in a 50 Hz time base, including 18 odd-PTS output slots; the test does not grade the synthesized frames. This tests the underlying algorithms, not Android media output, TV 60/120 Hz switching or hardware smoothness.

Fresh local replay receipts (SHA-256): ARMv7 unified library `a2ba809743e76010835a9c7220483c95bb3660157fb52661868bafe8ce3d4944`, JNI `ce5978582e197dbf55c8389596385152046e9aacfd29c09ef96509825183b9d2`; ARM64 unified library `d48b89edda828db65f2ef9df0470a62e22fde3dd3a298e0d2186ba1d20936e70`, JNI `89baf64b264463ab30aa4c93c2b81707ac639df2167df9385970d6bbfc585f29`. A modified JNI input was rejected before configuration. These identify this run, not bytes expected across every absolute build path.

There has been no Android JNI execution. Its registration requires the matching 1.11.1 Java classes and [consumer keep rules](https://github.com/androidx/media/blob/8c6678b657ede1e7883fc164ef73ed483c7796c3/libraries/decoder_ffmpeg/proguard-rules.txt). Any later distribution must carry the corresponding sources, build recipe/export map, licensing notices and ability to replace the LGPL library under [FFmpeg's published guidance](https://ffmpeg.org/legal.html); a release link alone is not distribution evidence.

Next producer gate: build a licensed `libmpv` and Java/JNI library against this one FFmpeg and a single NDK C++ runtime; replace the Exo-side controller with real frame/event handling and explicit render fallback before calling interpolation supported. ISO/BD-J still needs compatible parsing, random-access transport, navigation, and a compatible runtime. Libass needs real styled subtitle rendering and synchronization. The missing implementations are not enabled or removed by this commit.

## Independent player producer: Libass timed subtitle rendering

**Native probe only; not an app dependency, Exo/MPV renderer replacement, or an APK.** The source recipe rebuilds Libass with its shaping stack and links the resulting test library to the already validated single FFmpeg shared library. It does not remove or bypass the real 593 media gate.

| Pinned public input | Role and license at this checkpoint |
|---|---|
| [Libass 0.17.5](https://github.com/libass/libass/releases/tag/0.17.5) | ISC. Unmodified native ASS renderer; compiled against the pinned FreeType/HarfBuzz/FriBidi below. Maintainer archive checksum in the script. |
| [FreeType 2.15.0](https://freetype.org/#news) | FreeType License option for this probe. [Maintainer’s release archive and checksum](https://sourceforge.net/projects/freetype/files/freetype2/2.15.0/). Public source, no patch. |
| [HarfBuzz 12.3.2](https://github.com/harfbuzz/harfbuzz/releases/tag/12.3.2) and [FriBidi 1.0.18](https://github.com/fribidi/fribidi/releases/tag/v1.0.18) | OpenType shaping (MIT-style notices) and bidirectional text processing (LGPL-2.1-or-later). Both source archive checksums pinned from upstream release metadata; no patches. |
| [Meson 1.10.0](https://pypi.org/project/meson/1.10.0/) and [Ninja 1.13.1](https://github.com/ninja-build/ninja/releases/tag/v1.13.1) | Host-only build tooling, SHA-256 pinned. No dependency downloads when building. For ARMv7/ARM64 the official NDK r30 target is Android API 24 and the same C++ runtime as the FFmpeg JNI probe. |

Run the prior FFmpeg producer above first. Place the pinned public source tarballs, the Meson `meson-1.10.0-py3-none-any.whl`, and `ninja-linux.zip` in an input directory; provide DejaVuSans.ttf (fixture SHA-256 `57f73e11f51999432bf7ab22ce55b6f945d5eca1bf824404cfa9ec2e3718c84e`). No font is shipped. The script re-extracts the checked public FFmpeg headers, pins the generated public config header for these three targets, snapshots the input libraries, and compares Android bytes with the previous local receipt. A caller must supply the unmodified, trusted output of the prior recipe; that unsigned receipt is not independent binary provenance.

```bash
ANDROID_NDK_HOME=/path/to/ndk/30.0.16248370 bash scripts/fingmi593-ass-open-spike.sh /path/to/inputs /path/to/ffmpeg-output /path/to/DejaVuSans.ttf /path/to/new-output
```

The native smoke calls the **rebuilt library**. It verifies 17 frame timestamps at 25 Hz, 15 with visible subtitle pixels, with exact start/end and overlap in two screen regions. Copy-on-write leaves other references to the frame unchanged, and unsupported inputs are rejected. The ASCII subtitle fixtures do not claim CJK fallback, RTL shaping, complex style, or real seek coverage. Both Android objects must resolve FFmpeg to the earlier unified library and pass ABI and 16 KiB alignment checks. Linux rendering does not constitute an Android native load or a device play test.

Local verification receipt: ARMv7 probe SHA-256 `6a46dae137b456fb1630c43b9280f60edd1bf1867db353a0c6d08770e420799c`, ARM64 probe `4b53238907e77bc7cbdddef11df40450c4ca486640e9be3eb161d60a1f0472b7`. The NDK r30 C++ runtime digests are `2ee592c9ba3372da027384deb1070def5ae76f3ea2246bd447360faa73ac22f4` (ARMv7) and `7466ed097631a564ed6bff0b47768caa76bf03270d2047b5a65c03f497b824df` (ARM64); the input FFmpeg digests exactly match the prior native receipt above. Deliberately altered Libass source and a modified FFmpeg public configuration header were rejected before compilation.

No custom 593 subtitle API is supplied by the upstream tarball. The production integration still needs an owned media clock/generation, external fonts and bounded cache, embedded/source replacement events, secondary selection and visibility, style/UI behavior and rendering over the actual playback surface. The probe deliberately has no system font discovery or Unicode line-breaking extension. Do not compare it to the expected CJK/styling integration or ship it as a reduced fallback. Distributing static FriBidi and other native binaries requires corresponding components, notices, and a compliant user relink/replace path, not just these links.

MPV evaluation remains a distinct step. The [v0.41.0 build](https://github.com/mpv-player/mpv/blob/v0.41.0/meson.build) accepts FFmpeg/Libass API levels covered by these sources but requires libplacebo 6.338.2 or newer. Binary/API and playback parity still require a separately built full codec/output profile; this prototype does not fill that requirement. Public [EDL format](https://github.com/mpv-player/mpv/blob/v0.41.0/DOCS/edl-mpv.rst) and [subtitle options](https://mpv.io/manual/stable/) offer legitimate functionality to wrap. The [libmpv event API](https://github.com/mpv-player/mpv/blob/v0.41.0/include/mpv/client.h) has audio format-change boundaries, not the real PCM sample callback required by the current app; retaining that feature requires a genuine capture/clock implementation, not an empty compatibility method.

## Unified FFmpeg link compatibility correction

A real libmpv consumer exposed two public FFmpeg version functions that the original export map made local: `swresample_version` and `swscale_version`. Their implementation was already present in the upstream objects; the producer now exports the public `swresample_*` and `swscale_*` namespaces. The revised gate checks both symbols on both ARM architectures without exposing internal transform aliases or introducing split shared libraries. No FFmpeg version, feature switches, or AndroidX JNI source changed.

The clean replay retained six decoded audio fixtures and the 25-to-50-Hz motion filter timing result; the prior Libass native smoke also passed against the corrected Linux library. Revised unified-library SHA-256 receipts: ARMv7 `95067529f0e0ef5f047d3d29ba162e7afeee556cc7eb215d68c15180bd3ba863`, ARM64 `57e53853b0394dffcf4c3b5c815f4748c7b82098a06bedb7bb38bfd951feb2dd`. The two JNI digests are unchanged. This supplements the previous artifact receipt; it does not turn either prototype into an APK or count as device validation.

## Independent player producer: MPV, Android EGL linkage and Linux playback

**Native producer proof only; not installed in the FingMi app.** This is a distinct source-based route for the missing media dependencies. Build from the corrected FFmpeg receipt above and the trusted local Libass build, not from old 590 AARs or extracted release binaries. There is no change to the existing player or media admission gate.

| Source input | Exact identity / scope |
|---|---|
| [mpv v0.41.0](https://github.com/mpv-player/mpv/releases/tag/v0.41.0) | Signed tag resolves to `41f6a645068483470267271e1d09966ca3b9f413`; archive SHA-256 `ee21092a5ee427353392360929dc64645c54479aefdb5babc5cfbb5fad626209`. Unmodified source, GPL-2.0-or-later profile, public native client API 2.5. Android EGL profile and separate Linux headless profile; no Java bridge. |
| [libplacebo v7.351.0](https://github.com/haasn/libplacebo/releases/tag/v7.351.0) | Signed tag resolves to `3188549fba13bbdf3a5a98de2a38c2e71f04e21e`; archive SHA-256 `716954501d9b76e6906fddda66febc5886493d0673dd265ec1e6e52f4e5cd7c6`. LGPL-2.1-or-later; unmodified core, Android OpenGL enabled and Vulkan not evaluated. |
| [GLAD public gitlink used by libplacebo](https://github.com/Dav1dde/glad/tree/73db193f853e2ee079bf3ca8a64aa2eaf6459043) and host-only generators | GLAD exact commit `73db193f853e2ee079bf3ca8a64aa2eaf6459043`, archive SHA-256 `33dbeae44d8315ece57e14eba4b1b4a02ac5406d1c4f49cd20048c91522a6b9a`; upstream notices include loader/spec generator material. [Jinja 3.1.6](https://pypi.org/project/Jinja2/3.1.6/) and [MarkupSafe 3.0.3](https://pypi.org/project/MarkupSafe/3.0.3/) are SHA-pinned host generators, not APK contents. |
| Corrected unified FFmpeg and prior Libass shaping libraries | Version 8.1.4 unchanged, but now with its real scale/resample version exports. Existing Libass 0.17.5/FreeType/HarfBuzz/FriBidi verification artifacts are used to assemble shared `libass.so`; the two profiles explicitly reuse the same NDK r30 C++ runtime. The local handoff and receipt consistency checks are not a publisher binary attestation. |

The recipe expects the five pinned archives listed in the script and both earlier trusted source-probe result directories. Linux requires Python 3.12+ for the standard WAV parser, a C/C++ compiler and a local FFmpeg CLI only to create the synthetic subtitle container. No network is needed for the builds or tests.

```bash
ANDROID_NDK_HOME=/path/to/ndk/30.0.16248370 bash scripts/fingmi593-mpv-open-spike.sh /path/to/source-archives /path/to/corrected-ffmpeg-result /path/to/libass-result /path/to/new-output
```

Strict Android linking rejects unresolved native symbols. On both ARM ABIs the actual MPV library references real EGL and libplacebo OpenGL creation, links the single FFmpeg library and shared Libass, and has no split libav dependencies. The three producer objects per ABI are inspected for their correct ELF machine/class and 16 KiB load alignment. This is **native link evidence only**, not execution of Android EGL, audio output or JNI.

Linux actually played two local EDL segments. It wrote 57,600 decoded 48 kHz PCM samples in the expected order (approximately 437 Hz then 877 Hz). The native client also selected an embedded Matroska ASS subtitle and produced its synthetic cue text on the playback timeline. No subtitle image was captured by MPV in this test. The limited FFmpeg link profile has neither standalone ASS nor SRT demux/decoder modules; a future full-media configuration must validate external subtitles and actual visual playback, including CJK/RTL, alternate tracks, and seeks.

The final clean replay recorded these SHA-256 digests for the Android-native probes (by run, not a promise of identical bytes across directories):

| ABI | MPV | Libass | libplacebo |
|---|---|---|---|
| ARMv7 | `f7107d3f0c86f369704155c2a997494295aaa91796738b05f85981ef8c44e808` | `c6d80173f66de9466d314ff9a90e38fb9102f53283e7bfa0d70cc3f4bd379800` | `2f432bcee8b483c3acae4651ec34ab3cad2c5f5a6090b93412fce9679c691619` |
| ARM64 | `4fe14759d7da6f02d605cf2000393c0c1751a60bb295e7ca663b4d8d3b7b4eae` | `394a9d76f0e7c92d5200a0cf097bbed804ee7bd703a393e1aa796836cc0645cf` | `6f59912ce1c2a9560ac86550de24fcdd920c9dae125499c75d565d675a8bfe45` |

As a negative control, the exact older FFmpeg probe without the public resample/scale version exports was rejected **before** any Android setup. There is no incomplete-build fallback.

Remaining gates: Android Java/JNI lifecycle and the real player surface; GPU-next/Vulkan shader toolchain, device/context negotiation and 60/120 Hz switching; reliable real-time PCM capture/clock (the local PCM file is solely a fixture output); original codec and streaming coverage; ISO/BD-J navigation. No engine, feature, dependency or fallback was removed from the production app to achieve the probe.

## Independent MPV software frame and subtitle-pixel proof

The optional local `software-video` FFmpeg proof profile adds **only** MPEG-4 video decoding/parsing and ASS/SubRip decoding/demux. Matroska support was already in the probe. The normal default remains the original `audio` proof profile. This does not change the product's media input gate or the TV player, and the new profile is not an advertised real-stream codec matrix.

Run the three source proofs in order, using trusted local outputs from the prior steps:

1. Set `FINGMI593_FFMPEG_PROFILE=software-video` when running `scripts/fingmi593-ffmpeg-open-spike.sh` into a fresh directory.
2. Run `scripts/fingmi593-mpv-open-spike.sh` with that FFmpeg result and the prior Libass result. This rebuilds and verifies the strict ARMv7/ARM64 EGL dependency graph, plus the Linux headless consumer.
3. Run `bash scripts/fingmi593-mpv-open-video.sh <new MPV result> <DejaVuSans.ttf> <new output directory>`. The recipe checks the known fixture font and generates the 160×96 test media locally; no media files are checked into Git.

The Linux test uses the real libmpv [software framebuffer API](https://github.com/mpv-player/mpv/blob/41f6a645068483470267271e1d09966ca3b9f413/include/mpv/render.h) on the rebuilt native consumer. It checks actual MPEG-4 picture pixels and requires both matching cue text and visible subtitle pixels for three separate paths: Matroska-embedded ASS, external ASS, and external SRT (the latter two through the acknowledged native `sub-add` command). The before/after controls independently confirm that the desired subtitle track is selected. OSD is disabled apart from subtitles. The no-subtitle control had 658 red picture pixels and zero white subtitle pixels. All three tracks had zero white subtitle pixels at 0.12/0.92 seconds; at 0.48 seconds they had 109/109/26 white pixels, respectively, with the expected text. These are start-time snapshots plus paused external-add behavior, not a claim about arbitrary seek/recovery, CJK/RTL, every styling option or an Android display.

Local SHA-256 receipts for this run:

| ABI | Unified FFmpeg | MPV EGL-linked native object | libplacebo |
|---|---|---|---|
| ARMv7 | `a80be5395005b0be61d28d978712fa87647f17e7de551261d6095c438aa19e58` | `787d9019a82da5c5dd9164b9545eadf22ab33362610fafbde4995b2e934d08d6` | `4e6b6338e73f4c0d42a31ec6c49fb278452a342b3417d31185eb9dc5bb73d266` |
| ARM64 | `f1d6931b5167e0d476a28da65508318cd8a304f4216522fe21ef41ffc848217e` | `82fefbb36ecc02039056c9a7c6714570df9aa43fb32805f031611074937dd3cb` | `543ac0dd7e869043c00aff9433b041e687705ce71468cc1f57b2fa3ed4ce3784` |

Previous Linux six-format audio, timing-filter and EDL regressions still pass with the new profile. Rebuilding with no profile option produced the identical default-audio ARM library/JNI digests from the link compatibility correction; an unknown profile was rejected before output setup. The Libass and FFmpeg JNI object hashes are unchanged from their respective earlier receipts. The two Android objects still only establish native linking/ABI and 16 KiB alignment, **not** actual Android video, subtitle or JNI execution. Full codec/streaming behavior, Android surface/JNI, GPU-next/Vulkan and optical-disc navigation remain separate acceptance gates; no APK was built and no app feature was removed.

## Independent MPV Android JNI and surface-lifetime proof

**Standalone producer and test only, not adopted by the app, a replacement media AAR, or an APK.** Own C++/Java source under `scripts/mpv-surface-probe/` uses unmodified mpv v0.41.0's [client and render APIs](https://github.com/mpv-player/mpv/tree/41f6a645068483470267271e1d09966ca3b9f413/include/mpv) and the same source-built FFmpeg 8.1.4, Libass 0.17.5 and libplacebo v7.351.0 described above. The Android NDK, its shared C++ runtime, and the Android platform APIs are the only other inputs at runtime. The Linux-only check uses the local Mesa llvmpipe EGL/GLES software driver, not any Android window or packaged library.

The Java adapter borrows a `Surface` and obtains its own native reference with `ANativeWindow_fromSurface`. The newest requested generation supersedes previously queued requests; discarded, never-bound references are released outside the mailbox lock. Only the native render worker makes EGL or render API calls and retires **bound** window references. It parks the same EGL context on a small pbuffer, destroys the retired drawable, then makes the replacement surface current. A queued old wake has no window, Java object or status to publish; only the current generation can draw or report binding. A swap that already passed the last generation check may finish on its old drawable before physical retirement; it cannot target the new one. `BOUND` means EGL binding only, not first frame or successful playback. A closed handle immediately refuses further work; completion of `closeAsync()` means the worker and native resources have finished retiring. Cancelling one caller's returned future does not cancel teardown. EGL/MPV calls are not made under the mailbox lock, and no process-wide Android display is terminated by the probe.

Rebuild the prior `software-video` FFmpeg profile, then add only the optional host EGL flag to the trusted MPV source recipe. The flag is not an app setting; its absence retains the original Linux headless producer path.

```bash
FINGMI593_MPV_HOST_EGL=1 ANDROID_NDK_HOME=/path/to/ndk/30.0.16248370 \
  bash scripts/fingmi593-mpv-open-spike.sh /path/to/source-archives /path/to/video-ffmpeg-output /path/to/libass-output /path/to/new-mpv-output
ANDROID_HOME=/path/to/sdk ANDROID_NDK_HOME=/path/to/ndk/30.0.16248370 JAVA_HOME=/path/to/jdk21 \
  bash scripts/fingmi593-mpv-android-probe.sh /path/to/new-mpv-output /path/to/new-surface-output
```

The Android build requires SDK Platform 37 and Build Tools 37.0.0. It rejects mismatched local receipt bytes, builds both real JNI objects against the actual Android window/EGL/MPV APIs with strict linking, checks the six expected JNI exports, same NDK C++ runtime, ABI and 16 KiB alignment, and compiles the real Java adapter to min-API 24 DEX. Those artifacts were **not** executed on Android. Invalid producer mode and a deliberately mismatched native receipt were rejected before their build steps. The native mailbox passed 100 independent host repetitions with deterministic supersession, reentrant release, replacement while the prior owner is retained, detach, and a wake after closure.

Mesa's separate real EGL test ran the shared renderer with the local generated MPEG-4 test clip, verified its matching load reply/video reconfiguration and EOF, parked the original context, checked the old EGL drawable became invalid, then reused the context on a differently sized drawable. It rejected an old-generation draw/status and verified both real surfaces with independent solid-color GL readback controls. The 3 normal and 9 additional host repetitions all passed the lifecycle and load/EOF gates (29–30 native draws per run). The decoded-video pixel counts are only a diagnostic: 9 runs read 676/240 red pixels before/after rebind; 3 read 0/0 even though the clip decoded and the EGL lifecycle succeeded. This probe does not declare GPU pixel output reliable or treat the GL control paint as playback evidence. The earlier CPU/software-framebuffer 10-snapshot proof is separate.

Exact local replay SHA-256: ARMv7 JNI `104658d68b54d10efe391ab3827f80751a22f39763064c0d9f0d47afc69714c6`, ARM64 JNI `02992f45091c7b035a5b8f052179173a6ce12199631545ac40b89344bccbc4ff`, adapter DEX `a42e1f03bba3617a91f6d793f917ef6fef0841059c066be69bca27e70644af0a`. No generated binary, media or dependency is committed. Android Surface/driver and context-loss behavior, physical TV playback and standby, audio output/PCM, complete inherited Media3 integration, full codec coverage, and ISO/BD-J navigation remain unverified.

## Lanczos GPU lookup table: reproducible black-frame correction

The intermittent software-EGL black picture above happened before the first drawable replacement. On the exact rebuilt host stack, the same local MPEG-4 source consistently produced real software-rendered video and subtitle pixels. In instrumented black runs the decoded luma/chroma samples, input geometry, output geometry and accepted EGL/MPV calls matched good runs. Changing the EGL surface, allocating a separate FBO, inserting a GPU wait, disabling dither or decoder direct rendering, or substituting Mesa softpipe for llvmpipe did not reliably fix it.

The [pinned mpv v0.41.0 scaler](https://github.com/mpv-player/mpv/blob/41f6a645068483470267271e1d09966ca3b9f413/video/out/gpu/video.c#L1841-L1867) uploaded an eight-float texture row for a six-tap Lanczos kernel, but [mp_compute_lut](https://github.com/mpv-player/mpv/blob/41f6a645068483470267271e1d09966ca3b9f413/video/out/filter_kernels.c#L127-L172) only initialized the six filter coefficients. In a controlled 16/16/16 replay, leaving the padding untouched produced 7 all-black runs and 9 normal ones; setting only the two unused channels to zero gave 16 normal runs; putting NaNs only in those unused channels gave 16 all-black runs. The six actually used weights were unchanged, finite and normalized in all three groups. Every all-black unmodified run in that diagnostic had non-finite values in those unused channels. The diagnostic library is not a producer input and was not published.

The new producer applies one source patch to the exact signed-tag input: zero-initialize the packed LUT allocation before the same existing weight calculation. The patch changes neither the scaler selection (default Lanczos remains) nor any of the generated coefficients, codecs, render features or JNI interfaces. Source recipe, pinned tag and GPL-2.0-or-later configuration otherwise remain unchanged. Patch SHA-256: `da8289530666a554fa91afd610bcd57f1670e8cd2a67cef2189cc4c6a6aed018`. Build replay requires `patch` with zero fuzz and records the patch digest; the local consumer rejects a missing or mismatched patch receipt.

The host lifecycle smoke now fails if it does not observe the actual decoded red picture on most draws at 160×96 and again after replacement at 96×64; its separate solid-color EGL readback controls are not playback evidence. This resolves the reproduced desktop default-Lanczos failure without substituting software video, bilinear chroma, or disabling any playback feature. It remains a producer-only improvement: Android driver playback, media3 `MpvPlayer` consumption of the JNI and surface contract, real audio/PCM, full codec coverage and the complete TV APK are not yet verified or shipped.

Two clean producer builds applied byte-identical C source and passed 45/45 strict host replays in total (28 llvmpipe and 17 softpipe), including 13 executions on the final exact patch receipt. The intentionally bad-padding producer failed the same hard pixel gate 5/5, and an altered patch receipt was rejected before any JNI/DEX output. The corrected ARMv7 and ARM64 MPV SHA-256 digests in the final replay were `b0d779a308f0c34e896e365d15e30e31177bd1e05c99d37dd6e5a2b6154dcc90` and `4daaff3df5b77153ead863c7c95ec5b00e269d5ba11958fa35811c4a3aa32131`. Both Android native objects and the standalone JNI still passed strict linking/ABI checks; the JNI and DEX bytes are unchanged from the preceding proof. The 100 mailbox checks, real native EDL and embedded ASS regressions were rerun.

### Android AudioTrack initialization: isolated integration candidate

**Not adopted or activated.** A later source-owned Android runtime candidate still selected `ao=null`, although its paired mpv build included AudioTrack. It also omitted the process JavaVM registration required by [mpv 0.41.0's JNI helper](https://github.com/mpv-player/mpv/blob/41f6a645068483470267271e1d09966ca3b9f413/misc/jni.c) and [FFmpeg 8.1.4's JNI module](https://github.com/FFmpeg/FFmpeg/blob/b591b1fc0f69af869a2462963b96ef8aeeb456b6/libavcodec/jni.c). AudioTrack being compiled in is not sufficient to initialize it. This is an isolated candidate integration gap, not an observed failure in a shipped 593 APK.

An unpublished narrow correction obtains the real VM from `JNIEnv`, registers and rechecks that same identity before `mpv_create`, and selects `audiotrack` with null-output fallback disabled. Null environments, pending Java exceptions and conflicting VM identity are rejected. Registration is process-scoped; a player release must not unset it.

- **Host execution:** real JDK 21 with `-Xcheck:jni` exercised the unmodified FFmpeg `libavcodec/jni.c` translation unit compiled with JNI enabled. Same-VM repetition and invalid-input refusal passed; the real upstream setter refused replacement by a distinct opaque identity. The JNI-disabled build refused initialization. Removing only registration made the positive assertion fail. This is a focused source-module test, not an Android VM or an assertion that the existing Linux FFmpeg DSO has JNI enabled.
- **Android build evidence:** both API-24 ARMv7 and ARM64 complete candidate JNI objects linked against their existing matching source-built mpv/FFmpeg cohort with strict undefined-symbol checking. Both depend directly on the matching unified `libffmpeg.so`; VM getter/setter imports resolve there. The same 20 native exports are retained, and disassembly confirms registration precedes `mpv_create`. The earlier minified-DEX proof exercised 16 reachable native declarations, a different count.
- **Still not tested:** Android loading/execution, AudioTrack creation or audible output, audio focus and device routing, speaker/HDMI, A/V timing, and whole-app lifecycle. The earlier Linux file-PCM/picture proof does not close these gates. This documentation-only update changes no implementation, packaging, loader, factory, or default-off activation. No media AAR or APK is supplied.

Private candidate ELF SHA-256 receipts: ARMv7 `ae09475344f75aa38217d00f176190ca74cdb803d0171732677afad96f644de8`; ARM64 `f6561527350f6eed294aa8a7217066cae71edf35256f7ff2b2cf9207cc32074b`. These identify compile/link witnesses only, not releasable binaries.

## MPV-to-Media3 first-frame and raw-output integration boundary

The real 593 `PlaybackActivity.bindPlayerOutput` hands a Media3 `Player` to `PlayerView`; `MpvPlayerEngine` must continue to own that Player, rather than putting an independent player inside the Activity. The source-only `MpvMedia3Output` slice in the existing MPV surface proof binds a caller-owned raw Android `Surface`, clears it only for the matching object (or explicit unconditional clear), and projects the first rendered frame into the real stock [Media3 `SimpleBasePlayer.State.Builder`](https://developer.android.com/reference/androidx/media3/common/SimpleBasePlayer.State.Builder#setNewlyRenderedFirstFrame(boolean)). It does not implement or substitute the complete unavailable `androidx.media3.mpvplayer.MpvPlayer`, change the Activity, advertise unsupported Player commands, or consume user URLs. Its optional compile-only stock Media3-common 1.11.1 [official AAR](https://dl.google.com/dl/android/maven2/androidx/media3/media3-common/1.11.1/media3-common-1.11.1.aar) is verified against [Google Maven’s metadata](https://dl.google.com/dl/android/maven2/androidx/media3/media3-common/1.11.1/media3-common-1.11.1.module): SHA-256 `50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b`. Supply it as the optional third argument to `fingmi593-mpv-android-probe.sh`. It is used as a compiler classpath only, not included in the DEX output or promoted as the app's media dependency.

The native worker correlates the real asynchronous `loadfile` command's `playlist_entry_id` with the matching start/load lifecycle, distinguishes a newly decoded frame from a requested redraw, and only acknowledges an actual successful EGL swap. Redrawing a known current picture after changing only the output may acknowledge the new surface once; it cannot become the first frame of a different stream. Both the native mailbox and Java application-looper adapter reject superseded media/surface generations and duplicate deliveries. The weak JNI notification posts to the app's supplied Handler; there is no background Handler polling. Receiving the bind acknowledgement alone does not open the Media3 shutter. A bad command/event queue, a stale replaced media completion, and the closed surface are not successful first frames.

The next admission gate is real Android Surface ownership: [`SurfaceHolder.Callback.surfaceDestroyed`](https://developer.android.com/reference/android/view/SurfaceHolder.Callback#surfaceDestroyed(android.view.SurfaceHolder)) requires the rendering thread to stop using that holder's surface before the callback returns. A queued detach and an independently retained `ANativeWindow` reference are not that retirement fence. `TextureView` also needs its documented distinct destruction/release ownership. Neither is silently wired to this raw-Surface helper. The actual JNI callback and Media3 listener runtime, viewport/size reporting, app-wide player state/seek/errors and audio timing, Android standby, protected data sources, tracks/PCM/DRM, custom Media3 features and complete dual-ABI APK remain outside this slice. The local Java and Android binaries are verification outputs, not shipped files.

Verification: 13/13 real Mesa runs (8 llvmpipe, 5 softpipe) rendered the first red clip on the original and warm-rebound EGL surfaces; then on the same EGL surface the new clip emitted its sole first-frame receipt on 251 green pixels, not the preceding red frame. Native and Java generation tests reject old load acknowledgments, missing/newer surfaces, closure, queue overflow, and duplicate/stale events. A truncated stock AAR is rejected before any ARM or DEX output. SDK37/min24 real Media3 bytecode, 100 mailbox repetitions, and both strict Android ARM JNI links succeeded. Final SHA-256 receipts: ARMv7 JNI `5f52bd9b8cd3e4b3ca593d8a0aef8e5751d49b9d19cea2a6eec0f70d6c486a53`; ARM64 JNI `44a08da187361aa760f76891709c2a23bf0e6445d81a957546d8e935949e43f1`; integration DEX `2a6a0af2926046a54e6ecd7ee36bce7e45b72fd84ba731ed15a721745fd25abb`. A final shrinker configuration must keep the registered JNI names, including the Java first-frame callback.


Optional Android AudioTrack, not adopted: the same signed-source FFmpeg 8.1.4 enables JNI only on Android, and the same mpv v0.41.0 adds AudioTrack with one public-SDK patch. ARMv7 and ARM64 build; real Android output is untested. See [audio producer BOM and evidence](RECOVERY.md#optional-public-android-audiotrack-and-decoded-pcm-witness).

## Unencrypted DVD title input: optional, source-only GPL provider

The separate [DVD source drill](../scripts/dvd-optical-check/replay.sh) does not add a Gradle runtime dependency or select an optical engine. Its pinned third-party inputs are [VideoLAN libdvdread 7.0.1](https://ftp.osuosl.org/pub/videolan/libdvdread/7.0.1/) (original 90,460-byte tar, SHA-256 `2e3e04a305c15c3963aa03ae1b9a83c1d239880003fcf3dde986d3943355d407`) and [VideoLAN libdvdnav 7.0.0](https://ftp.osuosl.org/pub/videolan/libdvdnav/7.0.0/) (original 85,132-byte tar, SHA-256 `a2a18f5ad36d133c74bf9106b6445806fa253b09141a46392550394b647b221e`). These mirror bytes match the original tarball rows of the Ubuntu archive signature verified [resolute InRelease](https://archive.ubuntu.com/ubuntu/dists/resolute/InRelease) and its universe Sources index. [The verification script](../scripts/dvd-optical-check/verify-source.sh) pins the Ubuntu archive signing fingerprint and exact source version, byte length and SHA before any implementation uses the archives; altered signature input fails. This is **Ubuntu signature → source index → VideoLAN bytes**, not a separately verified VideoLAN detached signature.

| Owner | Component / change | Disposition |
|---|---|---|
| VideoLAN | libdvdread 7.0.1; local bounded-scope [patch](../scripts/dvd-optical-check/dvdread-stream-only.patch) chooses an immutable callback-only input implementation. A direct filename/device entry is rejected before filesystem access; CSS/CPXM support and dynamic discovery are absent. | Evaluated Linux x86-64 and linked Android ARMv7/ARM64, **not adopted** |
| VideoLAN | libdvdnav 7.0.0 unmodified code; public `dvdnav_open_stream2`, using the preceding library. | Same, no product enablement |
| FingMi-Xray | `TvDvdTitle`/JNI: calls the same owner's existing Media3/OkHttp source lease, reads known-length bounded ranges and selects a numbered title/chapter. Publishes only complete admitted MPEG-2 program packs. | Java API-24 DEX and Linux/JNI verified; dormant Leanback preparation seam, no loader/selection change |
| Debian test tool | FFmpeg 7.1.6 x86-64 plain MPEG-PS observer, outside the producer and without any dependency on that provider. | Local crafted-fixture decoder only; not a packaged codec or runtime |

Treat the provider and its modified recipe as GPL (upstream notices include GPL-2.0-or-later and individually LGPL-covered files; preserve both; own glue is GPL-3.0-only). The [build](../scripts/dvd-optical-check/build-dvd.sh) copies both upstream COPYING texts to local evidence, checks only the separately named dynamic DSOs, and disallows CSS/dlopen/dlsym, split FFmpeg dependencies and unexpected Android library imports. Before **any** distribution, retain complete matching corresponding sources, actual patches/recipes and required notices, and review the combined distribution under their licenses. No binary is distributed here. Unified portable FFmpeg's earlier LGPL configuration stays unchanged: in particular there is no `--enable-gpl`, no libdvdnav/read in that FFmpeg library, and no renamed or second FFmpeg in the host.

Reproducing the exact fixture: on the local Debian FFmpeg version above, encode the deterministic six-second 720×480 testsrc2 at 30000/1001, a 48 kHz mono synthetic sine changing from 523 to 997 Hz at 3.003 s, with the `ntsc-dvd` target, 4:3, a single video thread and duration 6.006 s. Use Ubuntu `dvdauthor 0.7.2-3build2` (signed index verified) with a single title/PGC mapping that VOB, en AC-3, and chapters `0,3.003`. [The fixture wrapper](../scripts/dvd-optical-check/make-dvd-fixture.py) admits only that exact five-file VIDEO_TS byte set by SHA-256; it wraps it using the same pinned PyCdlib 1.14.0 as the earlier UDF test. The marker negative only flips a scrambling indicator in the self-generated fixture; it is **not** an encrypted disc or a decoder/decryption test.

Two no-IP end-to-end host runs of signed-source libdvdread/libdvdnav with real JNI and the existing Media3 carrier yielded 2,417/1,249 complete packs for starts in chapters 1/2. Chapter 2 bytes were the exact terminal suffix of chapter 1. Authorization and ranges still belonged to the App's Call.Factory. Missing title/chapter, flagged pack, truncated data, wrong thread, pre-open/cross-thread cancellation and stale buffers were refused; each actual read lease closed. Only native STOP is EOF; a menu/still/wait or a noninitial discontinuity is not silently skipped. The separate plain MPEG-PS decoder observes MPEG-2 and both expected 523/997 Hz tones; the direct chapter-2 stream still emits an initial AC-3 decoder/duplicate-audio-DTS warning. The raw title source **does not** supply the DVD NAV-clock, clean chapter-start audio/AV continuity, menu, subtitle/angle navigation, seek contract, encrypted playback, BD-J or an Android video surface.

The final replay generated `TvDvdTitle` API-24 DEX SHA-256 `608671818305af7a0c0761d3d913fcff0bfc8d4f5798ed7614841f0cde1443cd`. Official NDK r30 built the three real libraries for both ABI targets with 16 KiB ELF LOAD alignment and no Android RUNPATH. Named output hashes below are for this one replay, not binary artifacts or a promise of identical bytes at every absolute build path.

| ABI | libdvdread | libdvdnav | DVD title JNI |
|---|---|---|---|
| ARMv7 | `6cbb179ce82114a6a2ac0dd35fb30d02020845db7733359f234afe2135ab866b` | `b61dc193068bef09a9c68cf634bc2681e28faf451898f918641582643123655b` | `c6317bdd41e3eac97782d79c91f7444e233b93c96828a8a2cb26e9ebfd32b733` |
| ARM64 | `1b6d5ed18a8a1f5f095ec79eb363419edb851c36c7361df87dbf87263d26454c` | `f86bbc22283c2d15f48273aa5185a76bb24692754e4c48008284c91ae9bd7929` | `1be5bc128b8a8c01643d0c28b3c9baedc1e7fa4b145b2b53abbdc88630c431de` |

### Same-owner DVD chapter timing and AC-3 access units (still dormant)

The raw chapter-2 MPEG-PS input had 1,198 bytes of the **previous** compressed AC-3 access unit before the first new one. A general MPEG-PS demuxer does not honor the DVD private-stream access-unit pointer as a seek boundary; handing off the entire first packet yielded an AC-3 error and repeated DTS. The [FFmpeg MPEG-PS producer](https://www.ffmpeg.org/doxygen/8.1/mpegenc_8c_source.html) writes the continuation byte count plus one; its [general MPEG-PS reader](https://github.com/FFmpeg/FFmpeg/blob/master/libavformat/mpeg.c) skips the private audio fields. The new path does not sanitize warnings or rewrite the underlying PES, compressed frames, CRC, or timestamps.

- A real `dvdnav_part_play` after reading the already-playing chapter moves the **same** DVD VM and App-owned range lease, not a newly opened image. Only a successful movement advances the chapter epoch; an impossible chapter keeps the old one active. A previous, duplicate, foreign or canceled pack cannot feed the new consumer. JNI contract `0x05930703` binds matching native NAV sequence, sector, active chapter, 90 kHz VOBU marks, and original PS bytes; the first post-move pack must carry a newly observed NAV and the requested chapter.
- [The separate AC-3 handoff](../app/src/leanback/java/com/fingmi593/tv/DvdAc3Chapter.java) uses a validated first-access pointer and original 90 kHz PTS. It assembles only complete 48 kHz AC-3 frames for one selected substream, with at most one pending frame. It discards the initial orphan and unpresentable whole-frame preroll, never fakes silence, and doesn't drain partial data. Malformed pointers, an optional MPEG PES CRC flag the slice cannot verify, and unimplemented NAV-clock discontinuities fail closed. The codec CRC bytes in emitted original frames are untouched, and the **independent software decoder** checks them.
- Actual Linux x86-64 [replay](../scripts/dvd-optical-check/replay.sh), two runs: the live same-title chapter-2 jump and directly opening chapter 2 produced identical raw video/program bytes, identical AC-3 bytes and identical timestamps. Separate software decoders reported:

| Start | First video PTS from NAV | First complete audio PTS | Real decoded MPEG-2 frames | Real signed PCM samples |
|---|---:|---:|---:|---:|
| Chapter 1 | 48003 | 50403 | 180 | 287232 |
| Chapter 2 (direct or active seek) | 318273 | 321123 | 90 | 142848 |

First audio arrives about 26.7/31.7 ms after the first video PTS, within one AC-3 frame in this fixture. The second chapter emits 93 complete AC-3 frames, starts with the expected 997 Hz tone and is byte-for-byte the matching suffix of continuous playback. The strict decoder uses `-xerror -err_detect crccheck+explode`: the good emissions have no decode/CRC error, while flipping one test payload byte is refused. The original raw MPEG-PS still reproduces the old generic-demux warning if fed straight to an audio decoder; the new typed route is the correction.

Unchanged source/provenance and GPL/LGPL boundaries: no new third-party package, CSS, or FFmpeg change. Current linked JNI SHA-256: ARMv7 `23ac38af14b35ede06c7442bf1f61377aaff21c1cc7134833523de88cb29a98a`, ARM64 `3330c4e665ce95e83b70b87b098bd6929711d68d5c003b8a407f33aa6e10cc2a`; API-24 Java DEX `112819ff0e38d67b8a3bc55b055df381e55d96e4749af75bcc2ba14f25d8b7ba`. Do not activate App routing based on this slice. It is one selected DVD AC-3 stream on a continuous title; DTS/E-AC-3/LPCM, NAV discontinuity stitching, sample-level preroll, real synchronized Android output, menu/BD-J, full media dependencies and TV package remain unverified.

## Owned clear-only HDMV image source (not an installed Blu-ray engine)

This separately linked proof uses [VideoLAN libbluray 1.4.1](https://downloads.videolan.org/pub/videolan/libbluray/1.4.1/) (468,052-byte original archive SHA-256 `76b5dc40097f28dca4ebb009c98ed51321b2927453f75cc72cf74acd09b9f449`) and unmodified [libudfread 1.2.0](https://download.videolan.org/pub/videolan/libudfread/) (SHA-256 `bb477cbd4cfbfc7787d9d05b71ee5e70430f5cfebf1297497f7e83547958050f`). [The native API](https://videolan.videolan.me/libbluray/bluray_8h.html) opens the test UDF image over `bd_open_stream`. It never receives a file path, HTTP locator, credentials, or keyfile. [The source verifier](../scripts/bluray-optical-check/verify-source.sh) verified the official Ubuntu archive key, its signed `resolute` source index and exact VideoLAN tar bytes; modified index metadata was rejected. This is Ubuntu signature → original source checksum, not a claim of independent VideoLAN detached signature verification. Libudfread keeps its previous independent source provenance.

The clear-only [provider patch](../scripts/bluray-optical-check/clear-callback-only.patch) rejects alternate device, path and file-callback entry points; only an App-owned UDF block callback can open an image. AACS/BD+ decoder implementations, dynamic loader and BD-J JVM/JNI are not built. A known encrypted-image/backup marker is refused on initial discovery, and transport packets carrying copy-control/scrambling flags or invalid sync are refused before export. A truncated transport cannot pass as a successful natural end. No transparent retry with a direct client, persistent playlist cache, encryption library or BD-J bypass is supplied. The core preserves libbluray's compliant user-operation restrictions.

| Component | Source, license and disposition |
|---|---|
| libbluray 1.4.1 | External VideoLAN, LGPL-2.1-or-later; only the patched clear callback profile, Linux tested, ARMv7/ARM64 linked, **not adopted** |
| libudfread 1.2.0 | External VideoLAN, LGPL-2.1-or-later unmodified UDF reader, matched dynamic dependency and bounded Android linker check; **not shipped** |
| `TvBlurayTitle` + JNI | FingMi-Xray, GPL-3.0-only; existing Media3/OkHttp owner + future dormant Leanback preparation seam, complete ranges and per-seek epochs; **no loader or engine activation** |
| FFmpeg 7.1.6 (Debian host) | Test-only independent H.264/AC-3 decode and real PMT verification; no dependency/flags changed in the project's unified FFmpeg |

The producer retains both LGPL license notices in local work. Before any eventual distribution review the exact combined graph and provide the matching corresponding sources, patches and required notices, with an appropriate replaceable shared-library path. The earlier separate GPL DVD provider is unchanged. No compiled artifacts, keys, user images or tracks are tracked.

[Replay](../scripts/bluray-optical-check/replay.sh) wraps the nine hash-pinned, locally authored HDMV files with PyCdlib 1.14.0. The fixture is one six-second 1920×1080/24 fps H.264 clip with two synthetic 48 kHz AC-3 tracks and chapter marks at 0 and 3.003 seconds. It is not a disc dump or downloadable video. A protected-name control supplies only a text marker, and the packet control flips only a TS header flag in that same authorized fixture. No IP sockets can open in the media replay.

Two Linux replays ran the actual JNI and real Media3/OkHttp transport. The same owned callback navigated forward to the second chapter and back; the second chapter's mark is byte 2,698,560, but the read correctly begins 576 bytes earlier so the decoder gets signal tables/PCR. Do not advertise the NAV marker as the first exported byte. Whole title (5,474,304 bytes) and chapter-2 active/fresh tails (2,776,320 bytes) match the independently witnessed transport byte-for-byte. Official playlist metadata and the independent PMT give video PID `0x1011`, English `0x1100`, and Japanese `0x1101`; the null PID is not an audio track. Host decoders observed 144/72 H.264 frames in full/seek, 284,160 samples per full audio track and 145,920 Japanese samples after seek, with the intended 440/659/997 Hz patterns. Late old epochs, wrong worker, protected marker, flagged transport, premature EOF and a canceled in-flight range failed closed, with no bytes published on a failed read. The native bridge only closes its own title on the owning worker.

Final local output hashes (receipts only):

| ABI | UDF library SHA-256 | libbluray SHA-256 | Title JNI SHA-256 |
|---|---|---|---|
| ARMv7 | `b25b7059a8ddc98fce233e1dcc9f8ff34e2453feafe7445f8104d4697dfc1e07` | `27ee35f1913b0917096140dd21a3fe8d3567eff0b2dfde48b3b528ff7d3b54e9` | `06b2132b4b730bf19ef2e63019cf9aab86dda1e12ee59f56957285f4851a88f5` |
| ARM64 | `9f30c4dd53b68e5116b777ff61d7cf8481b1db3b5538990073e2af8f1bbd1e78` | `f0cd63c34ae062180e3c89d935c10691f0ed2abf12922cd74037cf4a607fa13e` | `7b671a7dc7bc7b0b55e65873cd846de658f1865125561f3a1f348f2bd721fc02` |

Both ABI-target outputs have 16 KiB LOAD alignment for these three built libraries, no Android RUNPATH, no loader imports or `libdl` dependency. API-24 Java DEX SHA-256 `ef175b680a37346a68608ab729062670273020e303dc3ce3656b538d21d98b02`. Only a single-main-clip H.264, primary 48 kHz AC-3, no still/subpath/secondary graphics profile is admitted. Multi-clip/angle, other codecs, subtitle modes, on-disc menus, BD-J, runtime loading/decoding on physical Android, the complete production media API set and a dual-ABI TV package remain unverified. The existing player must not route to this incomplete profile.

## Protected optical admission at the existing playback entry

**No optical player activation.** The inherited [Exo optical preparation call](../app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerEngine.java) previously passed the generic direct/cached factory by headers and auth, even when the `PlaySpec` was already bound to a separate protected media factory. That is a path mismatch in the code, not a recorded live fallback. The existing [MPV disc factory](../app/src/main/java/com/fongmi/android/tv/player/mpv/MpvPlayerEngine.java) is also legacy direct. It must not receive an owned media request; the normal direct and local ISO flows stay intact.

[OpticalPlaybackAdmission](../app/src/main/java/com/fongmi/android/tv/player/media/OpticalPlaybackAdmission.java) now makes three routes explicit:

- A protected, recognized ISO is refused before assigning any media to the legacy controller, including after a protected Live pointer resolves. Evidence includes the existing `IsoDiscPreparation.isIso` call plus original URI extension and explicit ISO MIME hints. No generic playback-error callback or automatic alternate source is invoked for this policy refusal. The Leanback caller discards only its exact installed route factory. The manager repeats the refusal before setting up a new player or timeout; MPV separately rejects protected input before constructing its disc factory.
- Ordinary scoped HTTP stays on the existing scoped Exo media source. The **separate** factory argument used by the inherited optical controller is a real Media3 `DataSource` that refuses every open/read for this case; it never constructs the shared cache, direct caller, or local/default source. It cannot become an alternate path for an unrecognized optical source. This is not a claim that the unavailable controller module has been run.
- Existing unscoped image and normal routes still receive their original cached/direct factory, with no replacement of the inherited optical player. The new [TV image permit](../app/src/leanback/java/com/fingmi593/tv/TvOpticalInput.java) is dormant: the exact MediaItem scope, call/auth identity, immutable headers and original known-length seekable image request are bound together once. A changed URI, cache key, extent, decorated edition URI, duplicate transfer, invalid generation or mismatched auth fails closed. One permit can choose the existing verified UDF, DVD or Blu-ray reader once, never fall back to a second reader; an owner may revoke it, but worker-side release remains with the reader. No current playback call invokes the new permit.

[Replay](../scripts/optical-admission-check/replay.sh) compiled the actual permission, permit and all three reader types with official SDK37 and stock Media3 1.11.1. The Linux check ran twice with IP sockets denied, actual MediaItem/DataSpec/BaseDataSource, a host property fixture and a protected-call counter that stayed zero. The real legacy control opened its supplied in-memory DataSource. API-24 DEX SHA-256: `b0db26bef8d5fbbeeeeb3d5157d01cfff440f5cc403e3752b075b072e0f5eb1c`. Actual entry ordering was checked in source, not by building or loading the missing customized Media3/MPV engine. Verification deliberately did not rerun the previous DVD/HDMV native decode or open a new image. A future approved player must consume the verified DVD NAV/AC-3 and Blu-ray chapter/PID contracts without falling back to arbitrary native URL, and prove exact Android media artifact, original edition mapping, seek, close and playback before enabling either profile.

## Verified clear HDMV MPEG-TS extraction (not a player switch)

[The Leanback reader](../app/src/leanback/java/com/fingmi593/tv/BlurayM2tsDataReader.java) borrows exactly one open native title/seek generation via `TvBlurayTitle.transport()`. It uses bounded scratch, strips only each 192-byte M2TS packet's 4-byte ATS prefix, preserves all 188 TS bytes (including program tables, clocks and padding), verifies physical range continuity, and refuses wrong generation, malformed/scrambled/truncated packets and false EOF before copying that batch. Seeking a chapter still belongs to the native playlist owner and creates a fresh sequential reader; the stock test uses unknown-length `DefaultExtractorInput`, never translates an extractor byte seek back into Blu-ray sectors. A reader cannot be claimed after a raw read in the same generation, or twice, and cancellation expires even already buffered reader bytes. Any future real player must verify the same token before handing off *extractor-buffered* callbacks or decoder samples, not just before I/O.

[The replay](../scripts/bluray-ts-consumer-check/replay.sh) consumes SHA-pinned prior native forward and backward clear fixture outputs and separately opens the same self-authored ISO through the genuine owner JNI, including active forward chapter extraction, seek back, stale readers and close/cancel. The official [AndroidX Media3 1.11.1 TsExtractor](https://github.com/androidx/media/blob/1.11.1/libraries/extractor/src/main/java/androidx/media3/extractor/ts/TsExtractor.java) and its container/decoder dependencies are the stock Google Maven artifacts (digests in the replay). Java used stock Android framework classes with host-only runtime array allocation/system properties; no parser or decoder substitute. Two IP-denied runs returned:

- The stock extractor cannot sniff the original 192-byte framing. After removing ATS, the backward-to-start output checked all 28,512 packets; forward checked all 14,460. The forward window includes 3 actual packets before the logical mark. The first video PTS advances 3,003,000 µs between chapters; it is an elementary-stream timestamp, not an automatic title-clock or audio cut boundary.
- Only the actual PMT PIDs appeared: `0x1011` 1920×1080 H.264 (144/72 access units, keyframe first in each window), `0x1100` and `0x1101` stereo 48 kHz AC-3 (185/95 extractor callbacks per PID; these are not decoded/playable PCM counts). Both seek receipts give the same forward bytes and timestamps. No ghost track from `0x1fff`. This fixture's stock PMT format language is absent; libbluray metadata reports `eng`/ `jpn` by exact PID, so that metadata must supply labels rather than guessing order. The stock default AUD handling yielded the true H.264 counts; the optional detect-access-units flag also emitted extra non-picture callbacks on this fixture.
- Source and prior optical admission replay passed; API-24 DEX for adapter and native owner: `814fb2fb796454682a362a4a63cfcaa30e659bf5850f86ed75416d6e6ff9bd01`.

The reader is not invoked by an installed player path. This does not verify a MediaPeriod, paired playback state/renderer, audio-output clock, complex playlists/menus/BD-J, existing upstream player closure, or an Android device. The existing refusal and ordinary playback are unchanged by this checkpoint.

## Foreground readiness and brief default-network loss

The warm recovery ticket is not permission to act while the default network is absent, even during the existing 850 ms network stability window. The TV adapter now checks Android's active default at delivery; a queued handover supersedes the original ticket. If the last bounded attempt lands during a brief loss, a return to the same network re-arms only work that was actually still owed. The timer also records a loss it sees before Android's corresponding callback. A healthy short handover with no outstanding work does not reset anything.

Home's successful configuration callback and Live/VOD's exact `onPlaybackServiceReady` binding completion can re-arm an expired ticket for their current activity, even if network identity has not changed. Duplicate and retired activity hints do not run another recovery. Normal cold startup, short background/return, explicit Back, teardown and the screen-interactivity gate keep their existing ordering. No boot listener, keepalive, process restart, or cancellation of active media was added. A player that retains its session but no longer renders is a separate case; this checkpoint does not prove its recovery.

[Offline fixture](../scripts/standby-recovery-check/replay.sh): actual adapter and policy compile against official Android API 37; only the host test classpath supplies deterministic Android callbacks/clock as small test doubles. Two runs with IPv4/IPv6/packet sockets denied: 116 policy assertions, nine callback scenarios and 77 assertions each for simulated API 24 and 37, identical receipts. The negative controls missed recovery after late binding and could finish while offline; the intermediate patch also missed the same-network return if no loss callback was delivered. The amended source handles all three. Official API-24 DEX of the adapter: SHA-256 `5e12297aeef530aad42424b959d13896b25d577dbb91a463e5128a30552d1924`. Source hooks and manifest were checked, not full Activity bytecode, merged APK or a physical Hisense TV.

## One-shot terminal network recovery for existing TV playback

A retained playback spec is not evidence that the player is healthy. A Media3 terminal network failure can leave a still-owned item idle. The new TV-only path waits at most 12 seconds for the foreground network recovery opportunity instead of immediately resetting the exact player, only when both the Media3 terminal network classification and actual missing default network are present around an observed screen wake, ordinary Back/re-entry, or same-surface long background. It requires a prior playing callback from the same Activity owner, player, MediaItem instance, original source/route and playback attempt, and retained play intent. On return it asks that already installed direct Exo MediaSource to prepare once. It does not replace the item, reset position, set autoplay, resolve another locator, or choose a different player/source. A second failure follows the ordinary error path; an expired unchanged owner receives the original error. Manual pause/stop, different binding/source, DRM/SSL/protocol or nonnetwork errors, parse/browse/cast, alternate lines/sources with the normal fallback enabled, optical and proxy-scoped routes are not enrolled. No new boot or persistent service behavior is used.

[Offline replay](../scripts/wake-network-retry-check/replay.sh) compiled the actual one-shot guard and TV network adapter with official SDK37 and stock Media3 1.11.1. A genuine Media3 `SimpleBasePlayer` listener and its prepare/stop/intent commands ran against a controlled backend and deterministic host lifecycle. Two matched passes: 53 assertions across screen wake, Back re-entry, expiry and exclusions; no HTTP socket, real source, playback or rendering. The adapter's existing 116 policy checks plus nine timing cases for each simulated API 24 and 37 also passed. Wake retry guard API24 DEX SHA-256: `411705d44ed5e68529fd9e1aa81d98a94a4e2e4fcc401e220e3ac16a98bc9a05`. Actual service/Activity/Exo call sites were source-checked, not linked through the missing upstream player dependencies. An active network that is broken without being reported lost, stalled buffering, and real Hisense playback remain separate acceptance cases.

## TV live rule ownership is independent of the group browser

The channel's real group, not the currently browsed group, owns the manual route override and the live rule evaluation. A queued request keeps the original group captured by `LivePlayRequest`; actually changing that channel's group on reload invalidates an old playback result and evaluates a new request independently. Browsing another group neither drops protection nor applies the focused group's rules to the active channel. The built-in list, normal custom matching, default off, raw text, catch-up exception and manual priority are unchanged.

[Offline contract](../scripts/live-catalog-ownership-check/replay.sh): two matching runs of 49 assertions against actual request, admission, rule and settings-store code and projected exact Live Activity/Pipe method bodies. Original control sent one eligible fixture to the ordinary extractor after focus moved; repaired code held both eligible requests and kept the manual OFF override. The store ran AES/GCM and JSON with an in-memory fixture key and preferences; real Android Keystore, live URLs and TV playback were not tested.

## VOD scoped transport belongs to the resolved episode, not the stopped player

A manual route refresh can stop and clear the previous player before the same episode has a new scoped transport. The waiting VOD transport now owns the current resolved value through the exact `VodPlayRequest` snapshot and `Result` instance, with no newer pending request and the original TV service binding. A matching owner can commit the newly resolved scoped source after the old PlaySpec is cleared; either success or failure arriving from a superseded episode is ignored (same episode ID or URL does not substitute for the lease). The generic owner-key check for other callers is unchanged; a current failure reports the existing refusal and does not initiate a direct stream. Protected optical and unsupported local media are still denied.

[Offline replays](../scripts/vod-source-ownership-check/replay.sh) ran the current VOD request/state, actual HTTP call types and optical admission plus the exact relevant controller/Activity/Pipe method bodies projected onto a host. Two identical runs of 25 assertions, including same-episode refreshed headers, a stale error arriving after another episode is pending, a foreign binding, and a valid lease still denied by the optical gate. The former source-shaped control produced zero starts for a valid scoped refresh and incorrectly reset the pending episode on old failure. No resolver network, TV engine or full Android Activity build was exercised.

## Owned MPV HTTP partial responses must match the requested byte range

The scoped [MPV HTTP input](../app/src/leanback/java/com/fingmi593/tv/MpvOwnerHttpInput.java) checks a ranged `206` response against the actual HTTP byte offset before copying anything to the demuxer. A missing, duplicate, inconsistent, or unrepresentable `Content-Range` fails closed and retires that lease. The existing full-body `200` skip behavior is unchanged. The input still uses only the original App-owned HTTP factory.

The [socket-denied host regression](../scripts/mpv-surface-probe/MpvOwnedRangeContractTest.java) uses stock Media3 1.11.1 and OkHttp. Two runs confirmed valid finite and open-ended ranges, exact seek bytes, the original `200` behavior, and read-free rejection of stale or malformed `206` replies. This verifies the progressive input boundary, not an installed Android player, complete Media3/MPV integration, APK, or TV playback.

## Preserve the currently trusted profile during fingerprint confirmation

Saving a different legacy draft that requires a manually confirmed SHA-256 no longer replaces a trust-ready stored profile with an unusable pending one. The new link stays in the open editor with a status explaining that the original saved settings did not change. The editor still permits an explicit Save after offline validation of the supplied fingerprint configuration; it does not fetch a certificate, trust an unchecked value from the network, or claim that a node connected. An empty installation may still save a pending draft; the existing same-share pin-reset and explicit clear actions retain their original behavior. The decision and write are on the same serial settings executor and the current editor/operation still controls persistence and UI completion.

[Offline settings replay](../scripts/settings-trust-save-check/replay.sh) projects the production editor methods onto controlled Java UI/native receipt boundaries, while running the real draft/epoch policy, AES/GCM/JSON store and rollback handling against official Android SDK classes with an in-memory key. The original acceptance kept trusted ciphertext byte-for-byte, left the draft editable, and covered confirmed reset/clear, late results around dialog close/reopen, single commit and rollback. The extended damage regression passed two identical runs of 51 existing-profile and 8 fresh-profile checks. The earlier control reproduced the unwanted overwriting. The existing Go trust check is still local configuration conversion; this checkpoint does not re-run the native AAR, access a real certificate or verify node playback.

The same replay also covers a damaged record whose Android preferences contain non-string values: an invalid draft does not overwrite it, a failed write restores both prior values with their exact types, a valid save replaces it, and explicit clear removes only the profile and its encryption key. The complete owned settings/store/service sources also compile and emit API‑24 DEX with the locked Xray AAR; neither check boots the TV application or executes Android JNI.


### Reproducible offline Xray Android bridge

For a source-based dual-ABI library without local source paths in its Go build metadata, use:

```sh
# Use the official Go 1.27.5 Linux x86_64 on PATH, the verified SDK37
# and NDK 30.0.16248370, and the verified JDK 21 used for the build.
export ANDROID_HOME=<sdk-root> ANDROID_NDK_HOME=<ndk-root> JAVA_HOME=<jdk-root>
bash scripts/fingmi593-native.sh --reproducible <offline-go-file-proxy> <new-external-output-directory>
```

The proxy is an existing read-only copy of the pinned Go download cache's `cache/download` with `.info`, `.mod` and `.zip` for the binder graph (both runtime and tool modules) populated from the [Go module proxy and checksum database](https://go.dev/ref/mod#checksum-database). A cache of only unpacked host modules may not suffice. The recipe uses fresh caches and file-only proxy URLs, `native-bridge/go.sum` for third-party content, and the fixed two hashes for the project module. The `golang.org/x/mod/zip` packer uses the exact locked public v0.42.0. gomobile/gobind are built from the pinned `golang.org/x/mobile` source rather than supplied from the caller's PATH. The old local build invocation is still available; it is not the reproducibility check.

The eight locked project files are the exact bridge source and tests at [`7a27ae7`](https://github.com/rileyaaa/FingMi-Xray/commit/7a27ae70f699bfd8ffe63818cb39bf28857e739f). The copied Go file module is `v0.0.0-20261210060408-7a27ae70f699`, with content checksum `h1:8fSnxyxWTi5Q3TA9hLn+76MN1VgSc95pvmHsFP5mIRA=` and unchanged `go.mod` checksum. No absolute `replace` is used. Any deliberate source change needs the source/module/artifact pins refreshed after two independent cold builds. Supply verified tools: [Go 1.27.5](https://go.dev/dl/), [NDK r30](https://developer.android.com/ndk/downloads), and [source-built JBR 21 verification](PROJECT.md#source-built-java-21-host-toolchain-linux-x86-64). The recipe checks exact SDK37 bytes and the NDK revision; independently verify actual compiler provenance before building.

The prior private repeatable AAR `aec66ed665b3ebacbe547dae96388fe418e3965ad3f8e2d2a314b3046473f08e` is still a historical receipt, not an artifact containing the 7a27ae7 fix. Two new independent private source, local proxy and cold-cache roots with IP sockets denied produced byte-identical `bridge.aar` (`5fb718ac5965513d7c275f4d1cb8be03f7ad2483fda8b6ad46d9ac1d88d116f6`, 25,075,722 bytes) and the unchanged `bridge-sources.jar` (`c201992d81a55c1293bc6f644799ce2caf675a247ae4ff57ded19543acbce2ae`). Both target ELFs record the exact new project module, original Java/JNI interface, API 24/NDK r30, 16 KiB LOAD alignment, and the unchanged third-party graph including Xray Core v26.11.9 and libXray v1.261109.0. The normalized new SS regression passed on the exact module source with sockets denied. Stale and tampered source locks refused output. Neither build involved an APK, player/module admission, a production peer, or an Android device.

### Android API 24 static native gates

- **Xray bridge AAR.** In the locked `5fb718ac…` archive, ARMv7 (ELF32) and ARM64 (ELF64) each declare API 24 and NDK `30.0.16248370`. Their 56/62 strong Android imports, respectively, were checked against the exact official API 24 stub libraries. Each architecture has six bridge methods plus two initialization JNI exports and three 16 KiB-aligned LOAD segments. This is an AAR/ELF result, not APK ZIP alignment or Android loader execution.
- **Independent guarded media probe.** The selected seven ELF libraries per ABI have no dynamic ELF TLS or `PT_TLS`; known-source API 24 controls use emulated TLS and the API 29 controls use native ELF TLS and are rejected by the API 24 file gate. Separately, five actual ARM64 probe ELFs have an address-only weak `memfd_create` relocation. The actual weak-probe branch returns when that API 30 symbol is missing and never calls it; the separately inspected startup initializer uses the older `getauxval` path. This covers an exact independent probe cohort only, not `libplayer.so`, any hardware or the complete Android API 24 product. [Android weak API rules](https://developer.android.com/ndk/guides/using-newer-apis#guarded-api-calls) and [Bionic ELF TLS boundary](https://android.googlesource.com/platform/bionic/+/HEAD/android-changes-for-ndk-developers.md#elf-tls-available-for-api-level-29) explain the distinction. Normalized local witness: `7ce66547f77777a57b837f29473bf9801321ebd2ee4b321b8c4d4d482a9bc6f7`.

## Official AGP 9.5.3 dependency input receipt (not build readiness)

[The exact 593-only availability run](https://github.com/rileyaaa/FingMi-Xray/actions/runs/48471957048) fetched the seven listed versions directly from [Google Maven](https://developer.android.com/build/remote-repositories), checked publisher SHA-256 values, and uploaded no binary. [The receipt](../scripts/fingmi593-official-agp-receipt.tsv) records 15 files plus six absent `.module` entries (official HTTP 404; those verified POMs do not advertise Gradle metadata). `gradle-common-api` did publish a `.module`; its verified metadata also specifies the exact JAR size and SHA-256 for both variants.

From Linux with Python 3, use an existing local Maven-layout directory containing approved bytes. The checker neither contacts a server nor changes any Gradle setting:

~~~sh
python3 scripts/fingmi593-official-agp.py /path/to/local-maven-input
python3 scripts/fingmi593-official-agp.py /path/to/local-maven-input --stage /path/to/new-canary-only-directory
~~~

Exit `0` means the 15 receipt files match; `2` means incomplete; `1` means the input or receipt was refused. The optional staging command copies only these verified inputs, requires a new output directory, and writes `.fingmi593-official-agp-receipt.tsv` last. Do not add an interrupted directory without that file to any dependency cache. This is only a byte-receipt utility: no AGP plugin is applied, no version or repository semantics change, and mirrors are only byte transports, never the checksum authority.

**Local versus hosted evidence.** Nine official-byte matches let the Linux Gradle 9.7.1 / source-built JetBrains Java 21 resolver add `gradle-common-api`, `signflinger`, `zipflinger`, and `protos` without applying AGP. The cloud could not materialize the official POM/JAR pairs for `sdk-common`, `sdklib`, and `repository` at 32.5.3. [The narrowly scoped transfer](https://github.com/rileyaaa/FingMi-Xray/actions/runs/48475088832) stopped before upload. The later metadata-only runs for [sdk-common](https://github.com/rileyaaa/FingMi-Xray/actions/runs/48476333867) and [sdklib/repository](https://github.com/rileyaaa/FingMi-Xray/actions/runs/48477025376) confirmed exact official package bytes on the runner but exported none.

[The separate hosted transitive graph probe](https://github.com/rileyaaa/FingMi-Xray/actions/runs/48478851549) used its own verified Temurin 21 and Gradle 9.7.1, not a replacement for the product's JetBrains daemon criteria. It read 49 component records, 97 unresolved dependency edges, and 35 resolved artifacts with 59 file-resolution failures before failing closed; these are distinct counts, not identified missing-file names. The broker verified 100 exact HTTP 200 records; these do not equal 100 usable Gradle inputs. The probe did not apply AGP, execute any dependency JAR, compile the app or export artifacts. One independently verified local metadata blocker is the Kotlin 2.2.10 Gradle 8.13 variant JAR (SHA-256 `bd6b97bd9e563bb57db55a98eaad4306e3f0b39c8a0f9be76e476b22ad51f3b8`); its exact bytes were still not available to the local resolver and it is not identified as one of the three hosted checksum failures.

Neither a complete 15-file receipt nor a successful pre-plugin graph would establish the separate customized 593 Media3/MPV requirement. There is no full Leanback app compile, CI package, signing, device installation test, or APK from this work.

### Public-source audio extension for the custom TV build

The source-backed path is **not** the original 593 producer. The [input lock](../scripts/media-source/ffmpeg.lock)
records each upstream URL and SHA-256. [Builder](../scripts/media-source/build-ffmpeg.py) uses the signed
FFmpeg 8.1.4 source, Media3 1.11.1 Java/JNI, and Google's AndroidX annotation-jvm 1.9.1. Media3 sources
are Apache-2.0; the two one-argument Guava null checks use the Java equivalent, and the optional Checker
Framework annotation is omitted. Java and JNI method descriptors are checked in both directions, including
the native callback. The stock experimental video renderer deliberately reports unsupported in this version;
it is **not** included. The stock audio renderer, consumer keep rules and JNI are included in the Android target.

- Linux: `python3 -I -B scripts/media-source/build-ffmpeg.py host /new/host-output --fetch`.
  Needs JDK 21, a C build environment, GnuPG and ffmpeg with libx264, libx265 and libvpx-vp9 to make
  synthetic fixtures only. The dynamically linked source build itself uses **none** of these external
  encoders. It must decode all 48 test frames against the reference YUV planes, drain delayed B frames,
  verify six audio formats, AC-3 passthrough, transport-stream packets and the 16 Java codec lookups.
- Android: `python3 -I -B scripts/media-source/build-ffmpeg.py android /new/android-output --fetch`.
  Requires an existing Android SDK 37.0 rev. 2, build-tools 37.0.0 and NDK 30.0.16248370. The dedicated
  branch-marker workflow uses the runner installation and no Gradle, Maven Central, signing or publishing.
  Each target accepts `--inputs /offline/lock-tree` instead of `--fetch`; the exact same hashes apply.
- Output `fingmi593-ffmpeg-audio-open.aar` is a distinct **component**. Its ARMv7 and ARM64 unified
  `libffmpeg.so` are dynamically replaceable (LGPL-2.1-or-later, no GPL/nonfree FFmpeg options).
  The JNI and the eventual MPV producer must share one NDK C++ runtime. Do not rename it into the
  official receipt, or treat a DEX or native decode as a TV renderer test. The app gate remains unchanged.
  MPV integration, custom Media3 surfaces including motion controls, and the complete signed APK are
  separate work. Before distributing any product also supply corresponding sources, modifications,
  build recipe and notices for the actual shipped libraries.

### Open TV MPV session and shared decoder (separate source build, not official media admission)

The TV source alternative uses the [exact public inputs](../scripts/media-source/mpv.lock)
alongside the [FFmpeg and AndroidX pins](../scripts/media-source/ffmpeg.lock). Its
two AARs are a pair, not replacements for the names or receipts of FongMi's
private AARs. From the repository root, with the stated Linux, JDK 21 and
preinstalled Android toolchain and the distribution FFmpeg CLI for fixture
generation, run `python3 -I -B scripts/media-source/build-mpv.py /new/outside/checkout --fetch`.
For offline inputs use `--inputs DIR` with the FFmpeg lock tree and the MPV
lock files under `DIR/mpv`. Both outputs are private intermediate build inputs;
there is no publish or signing step. The branch-only marker Action does not
call Gradle. No old media verification gates or application selection change.

- mpv 0.41.0 (GPL-2.0-or-later), libplacebo 7.351.0 (LGPL-2.1), glad
  73db193 (MIT and generator notices), libass 0.17.5 (ISC), FriBidi 1.0.18
  (LGPL), HarfBuzz 12.3.2 (MIT-style), FreeType 2.15.0 (FTL), and the
  NDK r30 C++ runtime. The components link the exact FFmpeg 8.1.4 from the
  accompanying audio AAR. Keep license files, source trees, unmodified upstream
  archives, patches and build scripts together for any subsequent distribution.
  Meson, Ninja, Jinja, MarkupSafe, the DejaVu test font and the optional Linux
  Vulkan headers are build/test inputs, not shipped. The Linux-only producer uses
  `--host-only` explicitly and cannot create a binding receipt or any Android output.
- The new source session registers the current Java VM, checks a Surface, binds
  Android/EGL and AudioTrack, and hands off a single initialized player to
  `MpvOwnedBridge`. Only that worker can close it. The output reference survives
  cancellation and native termination. No command accepts an external URL.
  The open-session AAR includes only the session class, not another copy of the
  App bridge. The separate session mode requires the extended decoder profile,
  all four native capabilities, scriptless builds and the full native cohort.
- Host proof: two real EDL segments (57,600 PCM samples in order), 15 Libass
  active frames, MPEG-4 control plus embedded ASS and external ASS/SRT before,
  during and after captions. The real Java bridge with generated JNI headers
  opened 12 native handles and checked six pairs for independent retirement,
  wrong-worker rejection, idempotent close and release of JNI global references.
  Host mode exercises lifetimes, not Android display or AudioTrack.
- This is **not** a Media3 MPV Player facade, an activation of the TV player, or
  proof of the proprietary motion renderer, APK, installation or real-device
  playback. The Android producer separately checks header/export equality,
  seven library dependencies for each ABI, the shared decoder bytes and DEX.

### TV 593 local range handoff into the open session

- A playback worker may now borrow bounded regular-file ranges from an
  **already opened** local channel. The caller retains the descriptor through
  the native join. Absolute reads never change a sibling's cursor or close
  another asset. No path string, URL resolver or extra network route was added.
- `scripts/media-source/test-session.sh` now also passes two slices of one
  synthetic packed file to the App's real `MpvOwnedBridge.Edl` and JNI.
  The no-INET host run checked request/playlist readiness, audio and terminal
  events, clipped 600 ms per segment, and decoded 57,599 mono PCM samples at
  48 kHz, 437 Hz then 877 Hz. It rejects duplicate submission, malformed
  ranges, closed handles, cancelled and retired owners, and truncated data.
  The host-only PCM sink isn't compiled on Android. The descriptor path is
  available to the owner, not yet selected by an Android UI.

### Open session clock and TV playback commands (source variant only)

- The real App bridge now gates pause, absolute seek and readback on one
  player, command receipt, playlist entry and live media owner. Native code
  independently compares the playing entry, including after each operation.
  The open session can start paused. A queued seek is not completion: wait
  for `PLAYBACK_RESTART` and re-read the position. There is no raw command
  string or public native handle. The ordinary owner ABI remains unchanged.
- Host test: a 3000 ms five-part item starts at 0 ms paused, rejects invalid
  positions and a second player's ticket, seeks into part 2 at 750 ms while
  paused, resumes, and invalidates the ticket at EOF. 107,999 mono PCM samples
  at 48 kHz yielded 880/437/880/440 Hz in order. This longer input avoids
  exhausting the untimed 65,536-sample PCM buffer before testing pause.
- Real host JNI headers and symbols agreed on all 19 names; a separate
  build without the open session exports none of the three extra controls.
  Android packaging now checks the same 19-method contract. Neither this
  host replay nor a component AAR qualifies the complete TV application.

### Open text bridge and the first paired Android build

- [Paired build 49191186507](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49191186507)
  verified the **earlier** `93bd301` ARMv7/ARM64 16-method interface and both
  seven-library closures. The MPV session AAR SHA-256 was
  `2412fa4ced2a662e99c4e7331fbf816110391dc605e42d8a08fcdecad33f80bb`;
  the paired audio AAR was
  `9a577515aa91c8044e319be1681237146eb763073dfa207158e17a0129dd523f`.
  Only use the pair from the same build. This does not attest a later revision.
- The open producer now compiles three independent compatibility types under
  `open-media/src/main/java` to `fingmi593-text.jar`, separate from both
  native AARs. It checks for conflicts with stock Media3 and D8 references.
  The original TV `SubtitleOffsetUtil` was compiled unchanged. Against actual
  host MPV, 37/-115 ms became 80/-72 ms after a linked +43 ms shift, survived
  the cross-part seek with the two visibility values intact, then reset to
  zero. An unrelated player, retired item and invalid offsets were refused.
- Snapshot cues keep microseconds. The [WebVTT](https://www.w3.org/TR/webvtt1/)
  plain-text writer encodes literal markup and skips blank payload lines so
  the rest of a multi-line caption is not mistaken for another cue. FFprobe
  read all three control timings including 100 hours and a sub-ms cue.
  These control values and export tests do not attest OCR, machine translation
  or a replacement of the complete transcript/session APIs.

#### External subtitle input for the open TV components

- The replacement loader consumes the already selected MediaItem's
  DataSource.Factory. It never chooses its own remote/local source and must
  close every attempted open. The production SubtitleFileContent caller
  remains responsible for URI scheme selection and cancellation tracking.
- The public [AndroidX 1.11.1 extractor](https://dl.google.com/dl/android/maven2/androidx/media3/media3-extractor/1.11.1/media3-extractor-1.11.1.aar)
  (Apache 2.0, SHA-256 in scripts/media-source/ffmpeg.lock) supplies
  SubtitleParser. Collect native cue times instead of flattening overlapping
  intervals through the legacy subtitle timeline. Explicit image markers do
  not mean that an image was transcribed. Preserve partial / unsupported /
  truncated states, including unknown end times.
- Linux host checks against the pinned Media3 DataReader cover 7-byte reads,
  unknown length, short/excess data, cancellation during read and publication,
  overlapping cues, mixed image/text and the 8 MiB and 20,000 cue bounds.
  The Android SDK build additionally compiles both loader APIs and verifies
  their DEX descriptors. It reads a preinstalled build tool's Guava classpath
  for the ImmutableList signature, logs the jar hash, and never ships that
  jar. The App's runtime dependency remains separate.
- Source component only. Parsing on Android, display on a Surface, transcript
  navigation and TV playback still need integration. No official media input
  receipt, signature or APK is produced by this verification.

#### Background session event owner for progressive input and EDL

- MpvPlaybackWorker owns one selected item and one Surface until terminal
  native join. A consumer requests release without joining on the main
  thread; borrowed assets stay alive until awaitRelease succeeds off the UI.
  Read the lifetime from the exact prepared source, not a new predicate.
  Do not install a second MPV event consumer or reuse a worker for a new item.
- Use the requested initial play state. A one-second input in the Linux PCM
  sink could finish demux before the first clock, and forcing pause first
  yielded zero samples. Direct playback now produced all 48,000 samples with
  identical bytes. No ready clock is synthesized. Only a matching accepted
  playlist entry, file load, playback restart and actual clean EOF with play
  requested are treated as normal completion. A paused tiny input that ends
  without a usable clock fails rather than reporting successful playback.
- Host JNI: duplicate submission left the first long item playable; a failed
  demux did not look like completion. Immediate close and owner loss retired
  the worker. A 501-command burst ended at the final 750 ms target with
  -41/+27 ms subtitles. Output: 107,999 samples, 880/437/880/440 Hz. Six
  further runs passed. The Android producer now checks 20 exported methods
  against both generated headers. This extends the open build components;
  the full Media3 Player, Android output and TV App are not asserted here.

#### Media3 control handoff for an owned open item

- The separate [AndroidX SimpleBasePlayer](https://developer.android.com/reference/androidx/media3/common/SimpleBasePlayer)
  implementation in scripts/media-source/MpvItemPlayer.java holds one App
  MediaItem, selected progressive source or prepared EDL, and a fixed,
  caller-owned Surface. It never opens the MediaItem URI. This is not the
  entire custom MpvPlayer and does not replace the TV engine selector.
- The application looper observes immutable states. Play/pause, valid seeks
  and paired subtitle offsets use monotonic sequence receipts, not a
  successful JNI enqueue as a playback result. The worker publishes a
  completed seek only after a real seek/restart and refreshed clock. A
  release does not join on the UI thread. Retain the Surface and borrowed
  assets until output release; cancel pending commands on retirement.
- In the Linux JNI run and three further bursts, no seek/offset receipt was
  confirmed initially. After one subtitle change and 501 queued seeks,
  receipt 502 matched 750 ms and the expected audio sequence before EOF.
  This tests the worker. The Android producer compiles the actual item
  player against the pinned Media3 classes and checks API 24 DEX. It does
  not attest Android looper/listener or on-device presentation behavior.
- Previous [component run 49193437905](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49193437905)
  at fe88c52 verified the subtitle loader, 19 native exports per ABI and 7
  libraries per ABI. Do not reuse that result for this 20-method revision.

### Open item speed and pitch

- The single-item MPV session now carries Media3 speed and pitch through the
  same owner, queue and live-entry guards as seek. Rate and pitch are read back
  before acknowledging; an expired ticket cannot change another item. The
  command envelope follows TV `SpeedSetting` (0.1–5.0x); this does not implement
  skip-silence or connect the full upstream engine selector.
- `scripts/media-source/test-session.sh` on the local Linux build exercised all
  eight presets, the slider minimum, restore to normal, and two independent 2x
  passes on four seconds of 48 kHz PCM. Across the initial and three repeated
  worker runs each pass decoded 96,000 samples. Three analysis windows measured
  437 Hz at 1x pitch and 877 Hz at 2x pitch. Native Android expects 21 methods
  after this revision; this host test is not an Android playback or APK result.

### Embedded tracks on the open MPV worker

- MPV playlist-bound reads use the existing bounded catalog parser (48 rows,
  96 bytes per UTF-8 field). The old fixture wire v1 stays primary-only. V2
  preserves primary and secondary selection separately, clipping neither text
  nor IDs. Unsupported external, cover-art or oversized catalogs are not a
  reason to stop the original working stream. The worker refreshes live metadata
  on native changes. Only the current snapshot can request listed track IDs;
  the worker also checks the bytes before applying them and reads back the
  resulting flags. A request sequence means processed, not proof of a switch.
- Linux `test-session.sh` checks a newly generated four-second Matroska asset
  with two PCM tracks and two ASS tracks. Select audio 2, choose both subtitles,
  swap, turn off, reject the stale list, seek, resume, and require real EOF.
  Seven local worker runs each produced 192,000 samples and four 877 Hz windows
  from the second track. The 23-method Android closure is a separate gate.
  These are embedded selections, not external subtitle loading, Android Surface
  playback, passthrough, or end-to-end app acceptance.

### AndroidX item track controls

- The single-item adapter maps readback to Media3 groups, keeps `Format.id`
  stable for `TrackUtil.describeFormat` but namespaces each group's ID per
  item, and accepts only overrides from that item's current catalog. Audio,
  primary/secondary subtitles, text-off and promotion now have a readback
  path via the open `SubtitleSelectionState`. This is not automatic language
  selection, script support, or a complete `MpvPlayer`.
- Local preflight parsed both Java sources and checked 25 AndroidX names in
  1.11.1; the worker suite repeated its real two-voice PCM, two ASS tracks,
  seek, speed and pitch checks. The paired Android job additionally enforces
  the track API and 23 native methods in the resulting DEX/ABIs. For the
  previous revision without speed or track selection, [49194776798](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49194776798)
  built the prior 20-method adapter (API 24), not this revision.

`PlayerManager.setPrimaryTrack` and `TrackUtil.findRestorationOverride`
distinguish removing only the main text track from disabling the entire text
type. The first open-item mapping conflated those operations. The corrected
worker promotes the still-active secondary to main on a main-only deselection,
while disabling text switches both off. Four local session runs verified the
actual ASS selection flags before and after swap, promotion, restoration and
full mute; audio 2 still decoded 192,000 samples after seeking. Android UI
and the full app remain separate tests.

Open TV profile: use the saved format signature first, then normalized language
and title, resolving ties only at the original per-type position. Do not choose
an arbitrary row after a reorder. Queue only outstanding preferences belonging
to the same player and item, allow an explicit user change to cancel either
role, and wait for primary selection before restoring the second subtitle.
The standalone test-session script exercises 1,514 matching/queue checks,
including moved tracks and ambiguous labels. The same selector resolved the
second voice from the MIDI-free dual PCM/ASS fixture; the Linux JNI output was
byte-identical to the earlier explicit audio-2 selection. Player/Media3 glue
still needs the paired Android compile; these are not Room/TV persistence tests.

#### Open MPV timeline / source handoff

Use the TV concatenation grammar and its original ConcatenatingUrl parser,
not a native URL string. The open MpvEdl builder preserves already-encoded
parameters and Unicode. The app must bind one fresh unopened input per
occurrence before handing anything to the worker. Partial, oversize, expired
and mixed-owner inputs cannot be submitted as one group. Native receives
only lease tokens. In test-session.sh, the TV parser round-tripped 527
segments (sizes 2–32), and the worker played a five-part group after 501
seeks, producing 107,999 samples in four expected frequency windows from the
last seek at 750 ms. This exercises real local input, not HTTP, HLS or TV UI.
[Action 49196311918](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49196311918)
on f21fe86 verified the preceding track adapter, both Android ABIs, all 23
JNI bindings per ABI, seven linked libraries each and DEX with minimum 24.
The new timeline and saved-selection changes postdate that Android build.

#### Open PCM input for TV audio translation

TimedPcmBuffer owns a per-capture, time-indexed, bounded copy of the playback
PCM. It preserves the audio processor's read position and fails visibly on
capacity exhaustion rather than losing old samples. Pcm16MonoConverter
downmixes linear PCM, uses bounded windowed-sinc resampling for rate changes
and emits signed 16-bit little-endian samples, preserving fractional clock
phase across chunk boundaries. The host test feeds the selected second
voice decoded by actual Linux MPV through the app's AudioSubtitlePcmInput,
queue and encoder: 187 packets, 192,000 source samples to 64,000 mono samples
at 16 kHz, 880 Hz in four windows. Also checked stale captures, duplicate end,
overflow, 11 sample representations, 16 rate pairs, byte-identical packet
splits and rejection of a 12 kHz alias. No microphone, online transcription,
Android sink or live translation service was exercised.

The open CapturingAudioProcessor fits ExoPlayerSession's custom processor
slot: it wraps the existing effect, timestamps consumed input from the
Media3 [StreamMetadata](https://developer.android.com/reference/androidx/media3/common/audio/AudioProcessor.StreamMetadata)
period and offset, and preserves normal output whether the effect is active
or not. The playback subscription revokes outstanding tickets on capture
and output changes. A single accepted drain closes input without erasing its
queued tail. The host decoded-speech test now passes all samples through
the actual subscription and app capture owner; it also rejects a stale
writer, competing client and a repeated drain. The processor compiles
against the pinned Media3 classes; the actual Android AudioSink and active
Android effect chain still require a device/runtime check.

#### MPV session → speech subscription

The open player now binds its current Media3 period to the existing patched
MPV playback tap. Only one reader owns a session; the playback worker drains
the small native ring into the consumer's timestamped queue. Track changes,
seeks, output changes, subscriber replacement and retirement invalidate old
receipts. No microphone or additional media connection is opened. A live
subscription observes future decoded frames, not an already-buffered prefix.

The clocked Linux pass in `scripts/media-source/test-session.sh` caught MPV
emptying track-list before natural END_FILE, which previously erased the
remaining stream. The fix keeps only the native-sealed, same-entry, same-period
subscription until the worker also confirms a successful END_FILE. In the
four-second synthetic MKV the first audio measured 440.6 Hz. Pausing,
changing to audio 2, seeking to 1.2 s and replacing the subscriber gave a
fresh 879.9–880.2 Hz stream through the final 3.939 s packet with one drain,
including in four repeat runs under JNI checking. These are decoded packets,
not a recording of rendered speakers. Linux uses a paced null audio device;
Android still configures AudioTrack. Not a TV/ART, translation-service or full
application result.

#### Exo TV equalizer and PCM preview

The open Exo path implements the controller used by ExoPlayerEffect. One
renderer-local PCM processor follows the TV's ten band centers, preamp with
positive-band compensation, boost, center, balance and audio layout choices.
Stable volume uses linked peak compression; loudness balances a running
programme RMS, not an EBU R128 measurement. EQ, channel coefficients and
dynamics are independent implementations, not a parity claim. Stereo and
mono folds keep the negotiated frame layout (5.1/7.1 send the fold to their
front pair); reverse leaves center and LFE in place. Processor reset/format
flush forgets old filter history; effects-off reuses the renderer slot.

`scripts/media-source/test-session.sh` compiles the real AudioEffectBands
and checks ten TV centers, +600 mB at 1 kHz (1.99529 measured amplitude
ratio), preamp recovery, unchanged neutral PCM, 1 vs 257 frame blocks,
float/PCM16 clipping and linked dynamics. The test measures the DSP, not
the Android output device, MPV filters or effect preview screens.

#### TV MPV decoder selection

The TV player stores the decoder **name**. In the open MPV item profile, AUTO
selects mpv's safe copy-back list, HARDWARE requests MediaCodec copy-back and
FFMPEG uses software. All retain software fallback for supported codecs.
See [mpv 0.41.0 options](https://github.com/mpv-player/mpv/blob/v0.41.0/DOCS/man/options.rst)
and [the Android media NDK](https://developer.android.com/ndk/reference/group/media).
Each JNI preparation checks the requested option on the initialized MPV before
taking ownership. Exo's separate SOFTWARE setting is not an MPV option.
The same H.264 input yielded 659 red reference pixels and zero white
subtitle pixels at 0.48 s for all three requests in the Linux fallback pass.

For the Android TV pair only, FFmpeg's signed source must also provide
seven MediaCodec wrappers (H.264/HEVC/VP8/VP9/AV1/MPEG-2/MPEG-4).
The producer verifies their symbols, imports and paired configuration on
both ABIs. AV1 here is a hardware candidate, not a bundled software decoder.
This is not proof of support on any specific TV or a test of decoder changes
during playback. Device playback and the complete application remain separate.

### TV transcript ownership on the open profile
`scripts/media-source/test-session.sh` now executes `TranscriptCheck`. Parser history
is explicitly PARTIAL, not an entire-file translation source. It shares a 20,000-row,
2 Mi-character budget per source; a replay of the same cue does not charge twice.
Equal starts on separate layers remain distinct. A preload with the same title, URI
or item ID cannot claim another source's history. Whole-file requests use the App's
own selected loader and original MIME, not Media3's decoded-cues MIME. Two slots,
explicit retry after error, and invalidation on retirement/replacement prevent a
late completion from publishing to the next item. Ten repeat JVM runs at 64 MiB
passed alongside the host worker/PCM regressions. The Android-facing parser, source
binding and Player callbacks still require the SDK build. No assertion of full
container timestamps, dynamic addition or complete APK behavior.

### Owned speech / seek
Runner #49199967089 reached the second track's monotonic timestamp assertion
after building both MediaCodec wrappers. Its prior message did not include the
individual offending timestamps; the exact ordering was not reproduced on the
host. The old handoff accepted pre-roll, overlapping replay and non-increasing
starts. New subscriptions retain the explicit launch/seek floor through unpause
and clip a crossing buffer by complete interleaved samples only. A synthetic
2048-frame 48 kHz crossing keeps sample 256 at 1,200,000 us. The real dual-MKV
test now requires 1,200,000 rather than 1,199,000 us and prints exact packet
data on failure. The complete local worker test and 12 additional 2048-frame
runs passed; next paired Android CI still required.

### Open TV | Media3 FFmpeg clear SDR video
The existing signed-source FFmpeg build now supplies a software video decoder and
an Android Surface renderer in the open extension. The player keeps demux, HTTP
ownership, timeline and track selection. No DRM, HDR, or motion claims for this
path. On Linux, real Media3 buffers and libffmpeg produced 160/160 exact YUV420
and timestamp matches (H.264, HEVC, VP9, plus both Annex B variants; 16 frames
twice with a mid-GOP reset per variant). The separate 7x5 RGBA test covers padded
rows. See scripts/media-source/video/host.sh. Android ABI, Surface output, device
timing and final player wiring are separate acceptance gates.

### Open TV | FFmpeg motion on the video path
Per-playback TvMotion controls a native minterpolate (motion compensated) graph.
PTS are rebased at first frame, reset on seek and bounded across discontinuities;
the look-ahead sample never extends playback duration. The lower-resolution path
resizes before interpolation. Source cadence at/above the target bypasses MCI.
On host a 25 Hz Annex B H.264 clip at a 12-hour offset produced 37 frames @60
(33 absent from all source frames), 73 @120 capped to 72x48, and 16 exact frames
after disabling. The host test uses the real CPU decoder, not device scheduling;
UI command routing and real-time frame budget remain distinct.

### Open TV | Exo decoder selection and motion controller
Audio/video use separate AUTO, hardware, software and FFmpeg preferences.
A specific platform lane is eligible only when it matches the selected mode;
the normal lane stays as fallback. Only clear, supported formats can prefer
FFmpeg. Playback and preload selection share a single invalidation owner.
The output policy prefers DV or a base layer through real Media3 candidates;
there is no promise of Dolby support on a particular TV. Requested frame
retention uses platform detached/placeholder codec continuity, not a replica
of private SurfaceControl rendering. The host passes 256 routing cases and
rollback checks plus the real decoder graph. Runtime UI changes and final
Android integration require separate verification. Nothing here replaces
the matching-original receipt or enables distribution.

### Open TV | preload and dual subtitle selections
SecondaryTextTrackSelector wraps the standard adaptive decision and only
overrides an eligible saved audio track of its current preload or applies
the additional text renderer. Preload owners are marker-scoped; replacement
during lookup invalidates the result. Active captions are read from the
activated selection, not merely the requested override. Main-only promotion
does not emit duplicate secondary text. Offline policy checks: 240 caption
cases and four concurrent preload edits/replacements/retirements. The
Android wrappers are compiled by the next paired producer; not a TV test.

### Open TV | 593 libass rendering and selectable font inputs
- Previous paired component build [49203537824](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49203537824) on bd5360c passed the API 24 DEX, both ARM targets, FFmpeg video JNI 7/7 each and MPV 26/26 each. No APK, player launch or signing.
- Alternative source renderer only: use the existing pinned [libass 0.17.5](https://github.com/libass/libass/tree/0.17.5) build and license in the MPV cohort. Register the selected TTF/TTC file without native fontconfig or cache-directory-wide font imports. Decode absolute collection offsets and write escaped, deduplicated config atomically. A face index is retained in settings; same-family style selection remains libass's decision.
- Offline `scripts/media-source/ass/host.sh` with the locked DejaVu fixture and host shared library, JNI checks enabled and sockets denied: 32 bitmap checks, 1,579 non-transparent pixels on the reference frame, red and alpha 191 premultiplied, external/embedded ±37/115 ms edges, scaling, vertical position, backwards seek, replacement failure, independent close. Five host JNI method names matched; negative checks rejected seven missing exports/imports. The Android build will independently verify both ABI caption libraries. This is the drawing layer, not yet the Android cue-to-view binding.

### Open TV | Media3 subtitle timestamps across seek and duplicate blocks
- AndroidX 1.11.1 gives the SSA parser sample-relative times and adds the sample/subsample offset in SubtitleTranscodingTrackOutput.outputSample. The Matroska observer only associates an event with the final PTS emitted synchronously by that exact parser and format. It does not derive an absolute time from the Dialogue prefix. The ordinary AndroidX parser and source transcript continue to receive the same data. A conflicting read order or exceeded per-track budget returns to the stock cue layer instead of combining mismatched events.
- Same host/JNI test as above: 40 frames, including an event at 12 hours + 37 ms, pre/post boundaries, seek replay, delayed second event and conflicting-order fallback. This verifies the chunk-to-renderer path with supplied metadata, not an Android container extraction or TV screen. The producer marker asks for actual cross-compilation and paired D8 validation.

### Open TV | caption clocks, view attachment and translation observers
- The output owns its primary and secondary ASS planes independently, retaining stock text for translation, style override, OCR and fallback. Double buffering is avoided: the decoder cannot reuse a direct buffer until the view has finished with it. A pending frame is superseded on item/selection/size change or detach. Per-lane delays apply independently. No media extraction or disk reads occur on the view thread.
- Pinned [AndroidX UI 1.11.1](https://dl.google.com/dl/android/maven2/androidx/media3/media3-ui/1.11.1/media3-ui-1.11.1.aar) from Google; SHA-256 matched its published digest. Offline lock tree 19/19, real Java decoder JNI descriptors 9/9, callback 1/1. Host libass tests: +37/-115 ms produced secondary only, both, primary only, neither; 153 queued seek requests coalesced, zero stale frames after detach/close. Observer tests swapped lanes and revoked old media. This is not Android UI execution. The renderer factory and App handoff still need the open build variant; official receipt and signing are separate.

### Open TV | bind the public render factory to actual 593 player and preload owners

Producer 49205350151 on 4f6928d passed: API 24 D8, dual ARM open session JNI 26/26 per ABI, linked audio/video/libass and the host media checks. This measured the open libraries, not an APK. The next source stage is isolated from exact-stock gates: tv-source.py mirrors 408 app/src/main/java units outside the repository, changes only the renderer owner, preload/player output policies and subtitle delays, retains all 405 remaining units byte-for-byte. JDK 21 parse 408/408; six ambiguous/missing-anchor negatives rejected. OpenTvRenderers connects both captions, clock, output policy and the existing audio tap; one factory instance is shared by playback and the corresponding preload manager. Parsing app sources does not establish type linkage or a complete Android build. Other upstream-only source APIs, resource linking, device playback and release signing remain separate.

### Open TV | VOD end-trim and preloaded next ownership

The two missing types referenced by ExoPlayerEngine now use public Media3 WrappingMediaSource, ForwardingTimeline and ClippingMediaPeriod. Only a finite seekable one-period VOD without ads owns clipping. Live, multi-window, dynamic, placeholder and unknown-duration playback keep VodPlaybackController's manual fallback. A detached handler cannot publish into a new preparation. One marked preload reservation at a time preserves edited resume points before arrival and will never clear the playing or another unmarked item. Host JDK 21 + pinned Google 1.11.1 ClippingMediaPeriod: 442/442 comparisons (period offsets, EOS ±1 µs, reset, overflow, discontinuity-safe default), 85/85 slot tests (supersession, late arrival, one-shot receipt, resume changes). The child MediaPeriod is a synthetic bounded-buffer fixture. These are not Android looper, playlist transition or full App acceptance.

### Open TV | attach manual and translated subtitles without fork-only ExoPlayer methods

The alternate engine uses official Media3 subtitle configurations and matched, supported track IDs. A seekable VOD sidecar reloads the current source at the content position, preserves its trim duration and leaves the independently reserved next episode in the list. This can rebuffer; it is not seamless dynamic insertion. Non-seekable/manual concatenated items keep the existing media-item fallback. Serialize translation callbacks, reject ambiguous sidecar IDs, suppress superseded manual selections and return abandoned translation leases. JDK 21: publication lifecycle 42/42 including callback re-entry, ambiguous IDs, cancellation and capacity. Staged Java syntax 408/408; unchanged files 405/405 and fail-closed mutations 6/6. No Android track callback or playback claim. Public 1.11.1 DefaultMediaSourceFactory carries SubtitleConfiguration.id to Format.id; the App factory itself still requires other extractor and resolver integrations.

### Open TV | bounded disk look-ahead through the real public Media3 cache

Producer 49206641884 (a76a140) passed API 24 D8 with the actual OpenTvRenderers and LibassPlaybackSession adapters, 40 host ASS frames, independent +37/-115 ms and 153 seek changes, and linked caption JNI 5/5 per ARM ABI. The staged App source syntax check there is not a type-checked Android App. This next batch adds disk prefetch using [Google PreCacheHelper](https://github.com/androidx/media/blob/8c6678b657ede1e7883fc164ef73ed483c7796c3/libraries/exoplayer/src/main/java/androidx/media3/exoplayer/source/preload/PreCacheHelper.java), the App's existing cache and admitted direct data source only. Requests honor playback priority, 20–120 s window and 1–10 workers, deactivate on replacement, retain shared content on release(false) and pause 30 s on a failed request. No reuse of the direct manager for a scoped playback lease. Offline stock PriorityTaskManager + window policy 156/156 (content tail, in-flight overlap, suppression under playback, seeking, reset, error backoff). Host parser 408/408 and anchor negatives 6/6. Does not establish Android cache writes or network behaviour. This producer batch includes the preceding trim, preload and sidecar adapters; no Maven, APK, signing, tag or release.

### Open TV | first complete production Java input compile

[Producer #49207820792](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49207820792) passed both ARM targets with API24 D8, MPV JNI 26/26 each and 442 clipping, 85 preload slot, 156 cache window and 42 caption publication checks. Its session AAR digest was 04118c86e3df12248cecf24aaf64b80efe472ae4de88864adbbde476a6bf7db7. This is a component result only.

The following gate runs after the producer: compile both real AAPT2 resource layers, check the actual same-run AAR cohort and type-check all 408 staged main + 122 Leanback + 55 CatVod + 11 TV extension Java units together, using all 16 official AndroidX Media3 1.11.1 modules pinned by ffmpeg.lock and app-media.lock, the repository hook and TV bus AARs, and the installed SDK. Ten additional Google artifacts have been matched to Google SHA-256 sidecars locally; the host diagnostic consumed all 596 units and rejected missing Android framework classes as expected. No synthetic resources, bindings or classes are substituted. No AGP, annotation processing, Xray AAR or other App dependencies in this direct diagnostic: expect real compile errors, kept as blocking failures. Their counts describe this classpath, not a count of App bugs. Not assemble, APK, signing, device evidence or equivalence to the private originals.

### Public TV playback | untyped HTTP media and child ownership

Open-source variant only. Extensionless HTTP(S) uses the exact existing bound input factory in a Media3 Loader and examines Content-Type or up to 2 KiB of the response for HLS, DASH or SmoothStreaming. An identical first GET can borrow the existing response and replay the prefix; range/custom headers, custom bodies and mismatched cache keys must use the original owner again. Never create an independent client. Declared and known file formats avoid the sniff; failed inspection returns to the normal source's error path. Preserve the original item for preload keys and keep unknown-length TV channels live. Public sidecar additions rebuild the complete item/transcript rather than invoking private mutation callbacks. The nonpublic extractor options and ISO/MPV APIs remain unresolved.

Host: 97/97 checks with actual Media3 DataReader and byte-exact replay under eight fragment widths (including early HTML rejection, split UTF-8 BOM and split XML), 408 main source syntax checks, four guarded rewrites, 404 unchanged, 8/8 negative rewrite controls. Whole-source host diagnostic 38 → 37 unresolved Media3 import names on the **host** classpath, which lacks the SDK and does not include nested types in this count. Android source lifecycle, the one-response handoff and transport are not hardware-tested. The next native batch must exercise the actual API 37 type/D8 checks before acceptance.

### Open 593 | playback handoff and remote audio commands

Replace two private Media3 imports for the public build. Track choices keep unsupported rows in the original numbering, prefer unique exact IDs, and refuse ambiguous IDs. Forward/backward and explicit lists include an optional disabled state; reset and disable modify only the selected type. On engine rebuild, volume is captured only when readable, other control values and both subtitle offsets survive separately from player-local tracks. Delayed player commands are consumed once and detached on an item change, error or terminal state. The existing public subtitle owner decides offset support.

Host: 58 ordered-track tests, 2,048 control-availability permutations, PlayerTransferState compiled against the real Media3 common JAR. Source conversion parsed 408 main units (403 unaltered, 5 changed, 10/10 changed-anchor checks). Public Android player callbacks and a packaged engine switch are not established by the host tests.

### Open 593 | all TV picture profiles and first real App diagnostic

[Diagnostic #49208839018](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49208839018) built the paired ARM libraries and 107 + 230 resource entries. The real javac invocation submitted 596 App source files against 16 Media3 modules. It **failed** with 35 unresolved Media3 imports. Other missing classes include generated R, ViewBinding, Room, JUPnP, OkHttp and Gson on the direct non-Gradle classpath. 7,499 errors are cascading diagnostics, not a defect count. Exit 4 means attribution aborted; the local JDK 21 diagnostic reproduced Attr.visitYield while typing DLNAAvTransportImpl with no TransportState dependency. We now log the actual number of attribution starts and the last class. Moving that source to the end does not imply every class was attributed because javac can load it transitively; no file or exit status is dropped.

Public variant: replace private Exo picture controls with one GLES 2.0 pass over the ten values calculated by the existing VideoEffectProfile. The processor rejects protected or tunneled output up front; no change to key handling, authentication, DRM or permission checks. Media3 1.11.1 effect has moved from the App-only lock to the earlier public compile lock without changing its hash. It is a compile input, not bundled into either AAR. Run TvEffectsCheck to export the same shader and values; use LIBGL_ALWAYS_SOFTWARE=1 MESA_SHADER_CACHE_DISABLE=true python3 -I -B scripts/media-source/tv-effects.py <export-directory> on a Mesa surfaceless host. Local llvmpipe LLVM 19.1.7 rendered all 14 profiles as distinct frames; neutral within one channel step, alpha exact, warm vs cool correct, 4 invalid gamma controls rejected. 408 main sources parsed (402 unchanged), all 12 changed-anchor cases refused. This proves shader behavior on synthetic input, not Android GPU setup, FFmpeg direct-window effects, HDR fidelity, or a packaged App.

### Open TV | absolute channel time and relative catch-up stream time

The App and MediaSession share a rolling, seekable live timeline. Preserve original channel identity and the requested timestamp through a late resolution or an engine restart; do not add the stream position to the moving lower edge. Clamp short buffers, expired requests, negative offsets and overflow. Inactive channels and ad playback keep the original state. Host: both new classes compiled against the actual AndroidX Media3 1.11.1 common API and 4,018 window operations passed, including 1,000 independent window movements. No request to a live catch-up provider, session transport or TV claim.

### Open 593 | keep Google's PlayerTransferState intact

The paired build at b13d1d2 rejected a duplicate in common.jar before the app phase. The official 1.11.1 class already owns this name; its API is not the fork's PlaybackSettings. Use a TV-specific carrier and only redirect the public-source-set binding. Keep the binary overlap check hard and list offending names. Host checks: all 76 open Java owners disjoint from 19 locked/checked class inputs, including Google's original PlayerTransferState; new owner compiled against common.jar, 2,048 delayed command cases; 408 staged units parsed, six targeted files, 402 byte-preserved, 12 negative anchor cases. This changes neither the original TV source set nor Google jars. The full type-check and actual packaging remain separate gates.

### Open 593 | tie speech extraction to the playback playlist

Add the public-source HlsPlaybackTimeline owner used by PlayerManager and PrefetchedAudioSubtitleTranslation. Keep the supplied media connection factory; only accept finite clear VOD here, pass non-HLS inputs to the existing factory, and invalidate previously read window prefixes on changes in segment identity, timing, ranges, map, origin, sequence or discontinuity. A secondary loader must not silently follow a rolling playlist. Promote the already pinned Google media3-exoplayer-hls 1.11.1 coordinate into the adapter compile path, without a second download. The direct host gate checked 2,724 changed, shifted, truncated, appended and disjoint timeline cases and re-verified all 16 pinned Google Media3 inputs. The host does not have android.net.Uri; Android linkage is for the next grouped SDK run. This is not a playback or APK result.

### Open 593 | speech windows through Media3 Transformer

Use the selected audio override, the playback-owned MediaSource.Factory, item-relative microsecond clipping, no sidecar tracks or video, and the existing continuous PCM16 mono converter. Speech scans tee into the TV detector with Google's analyzer/no-write muxer; successful AAC exports belong to one job until close, failure or cancellation. Protected and ad-bearing inputs are not exported. Existing locked Google Transformer and Muxer 1.11.1 inputs move to the adapter compile set. Host: 11,440 bounds checks including clipped sources, fractional-ms origins, invalid and overflowing ranges; compiled the real BaseAudioProcessor subclass and re-verified 81 owner names against 19 jars. Calling the Android AudioFormat constructor on this plain JVM requires unavailable Guava/Android classes, so no Transformer callback, codec, transcription or on-device claim. The next combined Android gate will type-check the adapter itself.

### Open 593 | playback-owned Matroska cues

[Android check of e380169](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49211085568) got past the original duplicate: both ARM decoder/session libraries, API24 D8 (26 session JNI entries per ABI), 2,048 transfer cases, picture presets and 4,018 catch-up cases passed. AAPT2 compiled 107 + 230 resources, not a link. All 596 production files reached the direct javac invocation, with 29 unresolved Media3 imports (35 before); attribution began for 476 types before a missing JUPnP dependency in DLNAAvTransportImpl provoked a JDK internal error. No Gradle or APK success.

For HTTP Matroska speech clips, expose Media3's own seek maps only to another request with the same item URI, strong ETag and matching duration. Reject ambiguous response validators, stale ownership and estimated maps. Without that proof retain the stock cue read: the public build can perform an earlier cue request than the original deferred implementation. Host: 6,153 checks against the real SeekMap API; 408 staged sources parsed, seven guarded rewrites, 401 unchanged, 16 negative anchor cases; 83 open owners disjoint from 19 inputs. The grouped HLS/Transformer/MKV run is separate from real playback.

### Open 593 | chapter navigation in an owned MPV item

Read libmpv 0.41 chapter-list after the actual render ticket and before retirement; keep native UTF-8, reject old menu rows and seek through the existing worker. Count, title and total bytes bounded to 4096/16384/1MiB. Linux real two-audio/two-subtitle Matroska: 3 UTF-8 chapters including emoji; two independent players, stale rows refused, 1,250 / 3,000 ms and 100 ms return with selection following the clock. Fast PCM file output drained the last second of a paused seek (END_FILE at 3 s three times); the same scenario passed three times with libmpv paced audio, now the permanent navigation test. Original fast file tests remain unchanged for samples, 501 seeks, tracks and 16-kHz output. ARM linkage for the new 27th JNI operation and TV UI wiring are separate gates, not yet proven by the host.

### Open 593 | TV selection for MPV chapters and Exo metadata

The strict public-source stage now routes PlayerManager's chapter command and dialog through the native owner or the public Media3 Chapter entries on selected tracks. Reset on new player/item; reject stale row tokens, non-seekable media and unavailable commands. Clip boundaries remain half open, output times are relative to the clip, including a visible chapter spanning the leading edge. A failed replacement anchor still stops staging. New host catalogue gate 12,015 checks; the powered MPV Matroska chapter route, EDL, 501 seeks, 16 kHz stream and subtitle tests passed in the same run. 408 main TV source files parsed; only the existing seven owners changed at staging. This host has no Android SDK or compile-only Guava; Android Player/Tracks and 27-symbol ARM JNI acceptance belong to the next grouped producer, not this Java catalogue test.

### Open 593 | Leanback seek bar ownership

Restore the seek-only control referenced by Live, VOD and Cast. Use the real DefaultTimeBar and Media3 IDs, application duration override, command-aware seeks, bounded display and a visible scrubbing owner. Binding a new source, losing seek permission and cancellation retire a pending gesture. When Player is null, PlaybackActivity drives its own Web progress and seek completion. The three device layouts and three locked AAR resource declarations matched; 5,378 host seek-window checks passed. Android view inflation and remote interaction are distinct from this host gate.

### Open 593 | discover the player actually packaged in this build

The bundled media variant was still selecting MPV by asking whether an external module APK was installed. The staged engine picker, stored preference and playback checks now depend on the linked session library itself. The external module's independent installer, health and signer checks are unchanged. Reject a mismatched libmpv client API in JNI_OnLoad before accepting the FFmpeg VM registration. Linux host under -Xcheck:jni: 512 missing and 512 real successful load pairs across eight threads per process, then two-source PCM and chapters, 501 commands, 16 kHz and timestamp capture passed; 408 staged source files parsed, 397 unchanged, 24 missing/duplicate anchors rejected. Android run 49212342414 on the preceding media batch built both ARM pairs, verified 26/26 JNI per ABI and 337 resource flats; the full 596-unit Java diagnostic remained red with 26 unavailable Media3 imports and JDK attribution stopped on the incomplete DLNA classpath. This is not a complete player APK.

### Open 593 | subtitle and Danmaku font-directory lookup

Both selectors reference the same app-side MpvConfigFile. Read its global sub-fonts-dir option under the TV MPV directory without executing a user configuration, named profiles, scripts or includes. Honor the default section, UTF-8 BOM and length-prefixed, quoted and unquoted paths, including the MPV config-root notation. Missing/non-directory input falls back to the managed font picker. Java host 15/15; five fixed paths and section transitions matched options/sub-fonts-dir from the real 0.41 scriptless libmpv in five independent players without opening media. This proves selector lookup, not renderer output on TV.

### Open 593 | finish attribution behind DLNA

Lock the application compiler's ten JUPnP, SLF4J, Gson, OkHttp, Okio and Kotlin inputs independently of the playback graph. This is a compile-only classpath, not embedded APK content. Integrity, coordinate and duplicate-definition checks apply. Offline validation of the staged sources and 35 rejection/acceptance observations: JDK 21 no longer aborts at the DLNA enum switch (476 types to 596/596 checked); it returns ordinary compile errors instead of an internal assertion. This improves compiler coverage, not APK readiness. Online mode is a single pass with no redirects, no retry after 429/Retry-After and no alternate mirror. The grouped gate also covers the new TV controls, native chapters, embedded player detection and font-path selection.

### Open 593 | selected local Matroska subtitle track for translation

Restore the public-source reader used by SubtitleTranslation and BitmapSubtitleOcr. Match the scoped Matroska TrackNumber and MIME rather than stream ordinal, reject non-local sources and unsupported samples, preserve cue timing with bounded sizes. Google raw ASS samples carry relative time columns plus ReadOrder: write actual layer, absolute dialogue times, Unicode and styling. Hold a duration-less bitmap display only to the next set, clear or container end. The first host run rejected a valid packet (there are seven trailing fields after Layer); corrected and passed 16 checks. The real synthetic dual.mkv subtitle packet, with the public extractor's documented sample prefix, produced a playable ASS file with identical ffprobe start 0.280000 s and duration 0.380000 s. Same run: true MPV playback, native capture and clock tests passed. The container and OCR entry points await Android compilation; Android extraction, optical recognition and translation service were not exercised by this host test.

### Open 593 | player-clock TV comment overlay

The open candidate now owns a PlayerView overlay with seek-aware scroll/reverse/fixed lanes, live posts, font/opacity/style/color/density controls and transcript rows on the same offset clock. Its staged PlaybackActivity retains the existing per-playback OkHttp client and picked-file policy; no direct fallback for a scoped remote request. XML and comment-array JSON are bounded; positioned comments use their initial position and text, not advanced motion scripts. No executable comment format is evaluated.
Host session: 93,437 parser/clock/lane checks, including 4,000 two-direction collision trials, stable Unicode timestamps and expiry; 408 main-source parser units, 396 unchanged, 26/26 changed-or-duplicated owner rejections. This does not exercise Android Canvas, HTTP playback or device UI. Exact SDK compilation is part of the paired producer run; no APK or upstream parity claim.

### Open 593 | generated TV bindings in the App attribution gate

The previous Android run at 2728d8a verified 27/27 JNI entries for each ABI and completed javac attribution for all 596 sources with a normal failure (22 distinct unavailable media import names, no DLNA compiler crash). The next gate uses the official locked generators to parse and emit leanback/ViewBinding and compile-time R sources. Compiler jars never enter the App classpath; none of these diagnostic R values are APK inputs and no release gate has changed.
Offline replay covered 132 layouts, 106 binding imports, five R owners and byte-identical output on repeat, plus missing/tampered/backoff rejection. 596 real Java sources + 137 generated = 733 checked, no missing R/binding packages. Genuine media errors remain. This is a diagnostic run, not a successful App build.

### Open 593 | own the actual playback surface on Live, Cast and VOD

Those three Leanback layouts request surface_type=none; a stock PlayerView will not create a video surface for them. The open source set now binds one SurfaceView or TextureView below the shutter, rebinds to the active player, isolates the debug readout, and applies the TV's scale/aspect commands only to the video. Resetting the ratio leaves extra scaling intact; the documented 10,000x limit remains. The wallpaper texture is unchanged.
Session regression: 22,245 host checks over 4,096 ownership, replacement and availability transitions plus aspect/scale boundaries. 408 staged sources parsed, 395 untouched, 30/30 mutated/duplicated owner expressions rejected after strengthening the render-call guard. This does not prove Android display output, actual surface timing or playback.

### Open 593 | native MPV SDR options on the current item

Converted the six TV brightness/contrast/saturation/gamma/hue/sharpen values using the pinned mpv 0.41.0 video/csputils.c scale, read and wrote the six named properties on the adopted handle, checked the readback, queued changes on the existing playback worker and preserved them across coalesced seeks. Unrelated and expired render tickets cannot write the session. Android export guards now require the additional typed method.
Offline Linux libmpv with an actual media timeline and a 750 ms seek read back approximately [-20, 80, -50, -33.3333, -100, 0.8], then reset all six to neutral. The worker separately applied Vivid and reset after 501 seek requests. The host generated 28 JNI declarations. No claim about Android rendering pixels or HDR, or about the eventual App facade being complete.

### Open TV 593 | caption controls on the stock UI source

Run 49215933323 compiled both ABIs, 27/27 session JNI and 337 XML resources;
the DLNA and binding closure admitted 733 Java units, 18 missing Media3 imports
and 3842 diagnostics. The App did NOT pass. It requires non-stock caption controls.

Produce a separate UI AAR from AndroidX Media3 UI 1.11.1's Apache-2.0
[sources](https://dl.google.com/dl/android/maven2/androidx/media3/media3-ui/1.11.1/media3-ui-1.11.1-sources.jar)
(SHA-256 2abea5e2d78f123206a552d99fffd93a54a5c923d78c42416cc5d1d69193c901)
and the immutable Google binary/resource and license pins in ffmpeg.lock. Rebuild
the four Java owners with retained notices, seven class identities and one new
per-plane metrics helper. No official APK inputs. Use the derivative instead of
the stock JAR in the separate App diagnostic; neither combine them nor change
the original-release receipt. For offline checks include ui-sources.jar in --extras.

Canvas text and bitmap geometry move together; scale preserves unset text sizes;
only bitmap RGB gets brightness. Zero outline skips the hairline path. Live
translation appends/removes its own layer in the same TV content frame. TV settings
and all XML remain unchanged. New defaults (2dp) are based on the public painter,
not a claim about proprietary dimensions. Host checks: 4606 metrics assertions,
34 changed/missing TV binding negatives, four generated source syntax checks,
three invalid class-set rejections. Full host session/MPV, dual cues, seek, track
and PCM checks passed. Android compilation of this change and display on TV pending.

### Open TV 593 | subtitle positions and colors on the native MPV lease

The TV stores primary offsets down to -100% and secondary positions up to
200%; the pinned mpv v0.41.0 rejected positions above 150. Build a local
source variant with an explicit 0..200 range and a 0.5..2 bitmap-brightness
option in the bitmap decoder. Preserve alpha before palette premultiplication.
The patch travels in the same license/source receipt as the other mpv changes.

The App's generated source resolves system colors with SubtitleSetting.
Feed 16 fixed fields through the session ticket, not a command line or
user-selected option names. The worker coalesces updates with seeks and
doesn't report the style as applied before successful readback. Use the
selected family's directory, not a guessed numeric face lookup. MPV has one
back color (shadow vs box) and family-based selection, so raised/depressed
system edges, mixed box/shadow colors and collection-face fidelity still need
visual comparison. The separate TV Player facade and actual TV pixels are
not certified here.

Offline: rebuild pinned libmpv with --host-only and all session switches,
run test-session.sh with that input. The real API returned primary 192.5,
secondary 13, scale 1.75, bitmap 1.6, ARGB colors, UTF-8 family, 33.12px
reference size and 29px margin after a 750ms EDL seek, reset successfully,
and rejected retired or unrelated tickets. Secondary 200 and a 2x bitmap
preset also confirmed on the worker. Tested 917504 decoded palette entries,
67 host classes, 29 native declarations and 38 staged-owner negatives.
Android link, presentation and the complete App remain separate gates.

### Open TV 593 | lock the App's Android library compile graph

The producer SDK Guava API and selected Android App Guava must not be mixed.
Apply the separate App classpath once, selecting one Android annotation and
Kotlin runtime from verified candidates; preserve the producer inputs on disk.
See scripts/media-source/app-androidx.lock for all 78 binaries, Maven origins,
versions, owner aliases, POM digests and license IDs. This is the Java/API
classpath only; it does not imply Android resource linking, annotation processing
or the complete transitive runtime graph. Missing or changed graphs fail closed.

Offline integration: 11110 classes loaded, javac probes for the real
AndroidX/Room/Leanback/Glide APIs passed; bad pins, missing, duplicate,
older API shadow, stray Guava and Central backoff rejected. All 733 units
attributed against real libraries without the Android platform/producer;
Fragment, Lifecycle, Leanback, Room, AppCompat, Glide, event bus and NanoHTTPD
package errors gone. That host-only run is deliberately not an SDK success.
The next batched SDK diagnostic also covers the caption UI, MPV 29 JNI
declarations, surface and video controls. No release, signing or APK.

### Open TV: isolated EventBus processor for the App build gate

* The 3.3.1 EventBus API already in the AndroidX classpath now drives the Apache-2.0 upstream index generator. The processor and java-common are individually version/hash pinned with Maven Central coordinates and POM digests in `scripts/media-source/tv-event-index.py`. Neither tool is an App payload.
* A separate index generation step precedes full Java diagnostics; a failed index cannot make the gate green or prevent type-checking the remaining App. On the host without SDK the generator returns 1 (no full index); 733/733 source units still entered javac attribution. On a focused run the unprocessed test failed at EventIndex as expected, the processor with locked inputs generated the index, and the real ServerEvent + StateEvent reached the subscriber. Missing Android/App inputs and the full on-device dispatch remain unproven.

### Open MPV: per-item Android output requests reach native preparation

* The player item and its EDL counterpart pass immutable MPV output settings through the playback worker. `nativePrepare` now chooses EGL gpu/gpu-next, binds only the supplied UTF-8 shader cache directory (otherwise no disk shader cache), requests the five IEC61937 families when enabled, routes DV metadata preferences through gpu-next or `vf=format=dolbyvision=no`, and requires exact post-initialization readback. Missing capture ownership fails preparation instead of publishing an unusable lease. The original DEX check for the DV policy remains, along with a new output class check.
* Host open-owner compile and JNI suite with pinned libmpv 0.41.0 / FFmpeg 8.1.4: 24/24 combinations of preferences and 7 invalid-input rejections, non-BMP path, 3 decoder modes, EDL seek output 107999 samples, 501 coalesced seeks, 192000 selected audio samples, 16 caption controls after seek; 29 JNI exports. No Android window, HDR sink or physical passthrough tested. The build still lacks Vulkan: an explicit fallback flag records that request, not a claim of support. App-facing facade/config integration and the full APK remain separate gates.

### Open TV: replace private Exo output, timing and effect calls

* Bind each playback (not disk preload) audio sink to its own TV clock. Keep the encoded packet times, speech tap and audio data unmodified. Resolve effect and skip-silence capability from the real 1.11.1 `AudioTrackConfig` (PCM/output rate, tunnel, offload), matching delayed release notifications by configuration rather than reference identity. Renderer sizing uses the actual backend while the navigation Player retains controls. Changing the primary text delay preserves the secondary offset. MPV-specific audio delay requires its own clock and is not inferred from Exo support.
* Host proof: real Google ExoPlayer jar 1.11.1, 120064 clock and release-order checks over every ms from -10000 to +10000, including C.TIME_UNSET and the sink sentinel, + 408 App units parsed, 393 untouched, 38 existing and 22 audio binding rejection checks. Full host session and speech/PCM suite passed. No Android AudioTrack, physical sync or full App pass claimed. Diagnostic symbol summarization now reports missing variable names (e.g. BuildConfig), not the containing class's package prefix; replayed against the previous compiler log.

### Open 593 | Same-job project inputs and single-output MPV handoff

* The full-source compiler now checks the source-locked Go bridge from the same runner (not the published app), real AGP 9.5.3 leanback debug BuildConfig, and four catalog-pinned library archives. Generator-only tools stay off the runtime classpath. Versions, source revisions, licenses and artifact/POM digests are in scripts/media-source/app-project.lock. Offline test-tv-project.py: debug + release, 485 library classes, 22 imports, 7 refusals. Bridge positive and final index require the same-job Android check.
* MpvPlaybackSlot defers binding until a prior native output retires, keeps one translation capture, and only opens the latest queued input. PlaybackWorkerCheck against the paced libmpv host sink: progressive → two-segment EDL → same-output progressive; 150 superseded selections, four actual binds. Verified stale controls, stop before preparation, borrowed-channel ownership, close and terminal rejection. The unpaced WAV file sink raced past the short paused EDL, so this test uses the existing paced clock like chapter selection. The fast EOF/audio waveform checks remain unchanged.
* This is owner-level output turnover, not complete PlayerView integration, APK, device playback or a signing claim. The full App attribution step must still report all remaining compile gaps.

### Open 593 | Media3 player owner and output lifecycle

* MpvTvSession attaches the replaceable item to a persistent single-item SimpleBasePlayer. Surface, holder, SurfaceView and TextureView targets are owner-checked; the TV selection keeps a stable media/period identity when the output changes. Delayed cleanup retains owned wrappers until the previous MPV output retires. Track groups remain occurrence-local; matching audio MIME and text languages can be restored without transferring stale track IDs.
* Direct inputs use the App-selected DataSource.Factory. MpvReadWindow prevents a late abort from interrupting the next read on a reused callback thread. The existing scoped/direct admission rule is not changed. No user URI is sent to MPV.
* test-session.sh: 60 blocked reads (overlap, retirement, callback reuse and pre-interruption), real progressive/EDL turnover and PCM/overlay matrix passed. The local Media3 1.11.1 + Guava attribution still lacks Android platform types. The SDK build, public MpvPlayer facade, live protocol parity, full app and real device remain separate gates.

### Open 593 | TV MPV construction and output changes

* MpvPlayer and MpvPlayerConfig now instantiate the persistent Media3 owner using its actual output profile, decoder, captions and data factory. Audio passthrough, GPU-next and DV-policy changes retain a pending receipt until the replacement reports ready and restore the previous profile on failure. Explicit Vulkan selection is rejected, not reported as native support, on this EGL-only build. Protected media remains with the App's existing Exo path.
* The MPV transport remains App-owned, rather than installing the App proxy URL and a second CA file into a networkless native player. No verification policy is changed. The projection now also rejects changed ownership declarations (four negative cases). This is not a claim that every transport, mode or preference is implemented.
* test-session.sh: 3,205 configuration assertions including immutability, output copies, optional user cache windows, layout and invalid inputs; real host EDL/retune, audio and cancellation checks passed. Ran the App source generator and parser against these changes. Android SDK and full App tests are still pending for this revision. External subtitles, native script/motion options, optical navigation and native playback remain unfinished; no APK or signature yet.

### Open 593 | MPV end trim and caption visibility

* Apply the TV ending window to the current decoded, non-paused seekable playback clock; distinguish the resulting trimmed phase from an actual end of file. Preserve the full duration for UI editing and carry independent primary/secondary caption visibility into the active stream without resetting its delays.
* Host test-session.sh against the pinned public libmpv: actual paced render and 600 ms trim, four visibility combinations retained +37/−115 ms. The slot/reader/config tests still cover 150 superseded tunes, 60 blocked reads and 3,205 policy snapshots. This is worker clock behavior, not a frame-accurate cut, a device test or an APK result.

### Open 593 | bounded clear UDF title reader

* Source cohort [disc.lock](../scripts/media-source/disc.lock): VideoLAN [libudfread 1.2.0](https://download.videolan.org/pub/videolan/libudfread/libudfread-1.2.0.tar.xz) unmodified, LGPL-2.1-or-later, independent shared object with COPYING; pycdlib 1.14.0 is test authoring only. [DiscVolume.cpp](../scripts/media-source/DiscVolume.cpp) reuses the isolated block ABI; no native locator, mount, disc execution or decryption. Export and Android closure checks are mandatory. Do not distribute without the corresponding source and notices.
* Independently authored UDF 2.60 image: select an unencrypted BDMV stream or a DVD VOB title set (including a physical split); project complete TS packets or validated program sectors, then serve arbitrary byte seeks. Source labels are clip/title identities, not VM-authored menu names. The default picks the longest byte extent, not a playlist heuristic.
* Host compile_owner + build_disc: 84 classes, pinned Linux JNI 6/6, 6/6 selections against real FFmpeg test video, 3,000 random byte reads, complete ordered streams and five absent/flagged input rejections. This is the media reader stage; not authored VM navigation, branching playlist logic, BD-J, encrypted playback, Android integration or an APK result.

### Open 593 | one optical occurrence for Exo and MPV

* Retain the App's legacy direct/read-only cache boundary and original request URI; editions travel only in the view URI. The progressive adapter presents the selected clear title, not the whole image. Ownership is rechecked after random reads and again at UI delivery. A new media occurrence retires the old menu, and stale UI identities cannot select another disc's title.
* Bind both players to the same title-picker semantics, normal Back, directional keys, and pointer through the TV output. The menu represents clear UDF title sets/clips; the authored interactive VM, BD-J, branching playlists and actual Android playback are not proved by this path. The scoped/DRM admission guards remain intact.
* Host evidence: 88 JVM classes, 4,515 owner/menu checks, real UDF full-track and 3,000 seek assertions, all App main Java syntax and 46 changed-handoff rejection checks. The grouped Android job must separately establish AAR/DEX and actual App type diagnostics.

### Open 593 | seal same-run sources for an offline unsigned TV build

* Keep all original AndroidX manifests and resources, add the container edge required by the stock Media3 graph, and bind product source blobs, staged Java, Media3 and bridge inputs before and after the complete Java and EventBus checks. Only their success can produce the receipt. tv-overlay.py recreates the input set from stock resources and rejects generated diagnostics. tv-assemble.py has no online fallback or signing path; it requires an independently pinned Maven tree and matching SDK/JDK, NDK and Gradle.
* test-tv-assemble.py host preflight: 997 tracked product files; 408 main Java, 17 rewrites; 17 official Media3 AARs (3,212 classes); Gradle 9.7.1 offline resolved 15 roots to 16 non-UI modules including container. 28 bad input cases rejected. Only 12 Maven files were exercised; not proof of a full AGP build or APK.
* Module-screen BD-J tests now go through RuntimeModule's existing signer, ABI, digest and nested archive validation, check revision and installed path through the end of validation, and do not claim an interactive Java VM is ready. test-tv-bdj.py exercised the real ZIP/ELF methods with synthetic nested archives, both ABIs, 12 cases and 8 source guards. No claim of an installed package or interactive disc program execution.

### Open 593 | preserve the existing ad-filter preference on TV playback

* Snapshot Setting.isAdblock() into copied MediaMetadata, never request headers/URI/auth. A direct or sniffed clear HLS VOD can filter explicit complete CUE-OUT/CUE-IN segment groups using the same DataSource owner, subtitle parser, loader policy and protected-session provider. Unknown tags, clear text decoding failures, unfinished/oversized playlists, and playlists with no content left retain their original bytes. Live TV, external sidecars, stream-key edits, ads/DRM configuration and clipping keep the existing delegate. This scoped reconstruction is not a claim of filter parity with the closed player.
* TvCueCheck (JVM): 84/84 across boundary splits, line endings, discontinuities, mixed metadata, wrong/partial pairs and >1 MiB exact pass-through. Main-source syntax 408/408, 18 projected owners, 48 modified/duplicate anchor rejects. Linux lacks Bundle/Uri; the next grouped Android job must compile this binding.
* Prior grouped Android run 49224566542 at 47edae1: MPV AAR SHA-256 1a99147a4076a01b6ef61acc74d4c918daa727dd855932fa0222a6bebc4ba5bf, both ARM DEX24 + 29 MPV and 6 disc JNI exports each verified; actual Java diagnostics 161 to 66 on 735 inputs, not a successful App build or APK.

### Open 593 | scoped MPV runtime audio and motion controls

The TV player now routes integer-only EQ, channel mix, center, balance, dynamics, limiter and 0/60/120 Hz blend requests through the current playback ticket and worker, not a caller-supplied filter string or URL. Output change, pass-through and direct DV policy remain separate. Completion uses a readback of the active filter chain. A configured interpolation target is not a measured display rate. The pinned TV-only FFmpeg profile explicitly builds its dependency filters. The Android object export contract now requires 30 MPV JNI entries per ABI.

Host evidence: pinned FFmpeg 8.1.4 + MPV 0.41.0, 24 x 2,048 PCM frames through real filter graphs, three clears, two direct DV controls, runtime MPV AF and VF get/set readback for 60/120/reset, stale owner and invalid controls refused. Filter replacement can itself fire PLAYBACK_RESTART: require the matching SEEK and 750 ms decoded target within the original deadline, not the first restart. Two successive host runs passed the real EDL, filter, 501-seek, timed ending, dual embedded ASS and PCM checks. No Android ABI build or TV output measurement at this commit.

### Open 593 | MPV owned subtitle selection and transcript transport

The playback worker can now attach normalized plain text from a complete App subtitle document with the native sub-add auto policy. Only the Java WebVTT writer's UTF-8 document travels to the in-memory demuxer; no user URI, command string, file path or script. The v2 catalog accepts only those in-memory WebVTT tracks with an owned tag, not arbitrary external streams. Single-use tokens, count, character, aggregate byte limits and the current render ticket are enforced. Each text sample checks the current primary/secondary MPV selection and time interval on both sides of the read; sampled lines are not a full-file transcript. Matroska source numbers are read from the actual demuxer instead of deriving them from one-based sid. Packaging requires 33 owned JNI entries per ABI.

Offline test-session.sh with the pinned host libraries and networking disabled: two embedded ASS tracks (sid 1/2, TrackNumber 3/4), two audio tracks, added Traditional Chinese + emoji in-memory VTT without disturbing the selected ASS, then selected it as secondary, sought to 400 ms and observed both distinct decoded lines. Swapped it to primary and sought to 2400 ms to check expiry. Rejected stale selections, incomplete documents and reused tokens; no source number leaked onto the sidecar. Existing worker and PCM checks passed. This proves the native/worker layer, not Android UI integration, bitmap OCR or TV playback.

### Open 593 | TV integration of the owned subtitle pipeline

The adapter now wires the App's existing scoped subtitle loader, MediaItem files, dynamic/translated additions, manual and automatic secondary selection with configured exclusion, primary selection after native acknowledgment, and media-scoped text observation to MPV. Original IDs and labels remain available for translation matching. Background file work is bounded, and only a confirmed current catalog can select the App document. Text for embedded tracks remains a partial played history unless a verified local Matroska source supplies whole content. Timed local MKV PGS/DVB frames come from the existing parser, not screen captures; off-file bitmap OCR, embedded styling equivalence and real TV playback are not claimed. Unsupported input never replaces an existing selection.

Preflight: host compile-owner produced the 33-method JNI header set, app-source projection parsed 408 units with 48 stale-anchor negatives, and the prior network-disabled dual-caption native run passed. This consolidated request checks TV controls, document handling, BD-J module availability and VOD cue boundaries against the pinned Android SDK, ARMv7/ARM64 producer and complete app-source diagnostic. It is not a signing, APK or release request.

### Open TV routing and platform session policies
* The open-source app image now decides both engine ownership and preloading from the same MIME, extension and HTTP probe policy. Progressive files remain eligible for MPV; playlists and ambiguous HTTP endpoints go to the owner's Media3 loader, not the closed CmgConfiguration helper. This is not a reproduction of proprietary CMG access.
* Honor explicit DRM and load-error policies on delegated sources. Only explicit local ClearKey JSON responses use the stock Media3 local callback with Android FrameworkMediaDrm. Unsupported envelopes fail closed, with no software key extraction, no remote redirect and no claim of custom MP4 key compatibility or device license testing.
* Host JDK 21: TvMediaPolicyCheck 507 assertions across three locales; TvCueCheck 84. The 408-file TV projection parses, changes exactly 19 owners and rejects 56/56 missing or duplicated contracts. Android integration is pending a grouped runner.

### Open TV | pinned Gradle variant graph before assembly
* Run scripts/media-source/test-tv-maven.py and tv-maven.py on the audited local seed only. Projected against real Gradle 9.7.1 without loading AGP or executing downloaded plugins. This gate does not substitute a classpath-only check for an APK build.
* First 679 locked artifacts, SHA256SUMS d4b7590b2f3c2e2a1c256d529333ab06ead1b203d85cf5de73212749303cead2; 25 fail-closed controls including missing metadata and backoff. Offline replay matched 6aa007b303aa51d408e943aa46a67ce4f20d1588ab7818e879200316abee872c. AAPT2 and desugar graphs resolved. 44/10/15/35 unresolved edges in AGP/processors/Leanback compile/runtime, including RTMP and Sardine exact direct inputs and NanoJSON transitively. Gate intentionally reports BLOCKED; no use as a complete Maven mirror or APK input yet.

### Open TV | local MPV control compatibility and callback handoff
* Run 49229220460 (7bd2253): both ARM API24 session bindings 33/33 with 7-library closure, six disc JNI per ABI, native bridge 44/44. The compiler checked 735/735 units but rejected 21 sites (down from 66). The public owner/session changes at 3bac837 and this batch address those exact sites. APK and Android behavior remain separate gates.
* MPV itself remains scriptless. Preserve the existing TV import, user enablement, generations, button/status UI and reload paths. Only local files under the selected ID or explicit command buttons enter a bounded static parser. Accepted literals: pause/cycle, relative or absolute seek, speed/add, named local button actions, and file-loaded callbacks. No Lua interpreter, shell, file/network commands or arbitrary native commands. Unknown Lua, runtime expressions, OS/IO and unsupported actions are errors, **not** general MPV scripting parity. No TV boot receiver.
* Public Media3 Consumer to Java Consumer handoffs are bound method references. Stock 1.11.1 has no paused notification; only its completion and error callbacks are used, with existing ownership checks when handing off a preload. Reproduced the old signature and override errors against the real public JARs; completion and both null/Unicode callbacks now delivered.
* Host test-session.sh: 179 control assertions plus real MPV sidecars, filters, retune, track recovery and audio capture. 408 App sources parsed, 21 projections, 387 unchanged, 72 stale anchor controls. Android callback delivery, TV rendering, live playback and arbitrary third-party scripts are not claimed.

### Open TV | resolve Android variants, AGP and annotation processors
* Verified 834 data-only Maven artifacts and 37 refusal cases. The offline Gradle 9.7.1 replay inventory digest is 670c81c82b24d6be528b542fcd19ad8e02a363f914d5c7329b6ca9e2a67ac641 and report 07593a9071c4fa4be21771b2892a98b4bc993f1920297c09469a260e0d3cced6. Both matched a separate same-commit projection exactly.
* Real variant selection now takes graphics-shapes-android 1.0.1, not a desktop artifact. Unresolved dependency edges (AGP, processors, Leanback compile, Leanback runtime): 44/10/15/35 → 0/0/2/3. RTMP, Sardine and NanoJSON remain separate inputs, NewPipe metadata needs proof. No private APK bits, signing or actual AGP invocation; assembly is still blocked.

### Open TV | source-built RTMP, independent of the unavailable JitPack artifact
* [LibRtmp-Client-for-Android v3.2.0.m2](https://github.com/mcxinyu/LibRtmp-Client-for-Android/tree/f0f713a1c88f72f62f177d035c38cc88a27be8c5) at f0f713a1c88f72f62f177d035c38cc88a27be8c5. Original Apache-2.0 project with embedded librtmp 2.3 (LGPL-2.1-or-later; see COPYING and file headers). The app-rtmp.lock manifest pins 29 SHA-256 and Git blob IDs. No third-party build/publishing script runs. A derived AAR must retain its distinct com.fingmi593.source:rtmp-client:3.2.0.m2-f0f713a identity, licenses and matching rebuild source archive; do not represent it as a JitPack release.
* Keep the upstream CMake list and its plain RTMP profile; no new network transport, TLS modification or RTMPS claim. Include string.h for modern compilers and retain both upstream JNI bodies and the generated prototype check. Only 16 declared exports are public, not a historic extra seek symbol. Host test maps Android logging to stderr; no such edits for NDK.
* scripts/media-source/test-tv-rtmp.py SEED JDK_INCLUDE passed 35 refusal controls. Two clean host builds matched byte-for-byte: classes 0caf170d6a04e2cc7849f4ce679e8035350a9854d300f982fb6fe2a7b695b946, x86_64 Linux JNI 820714423886e8e85af671396a2df002c651f4affd5441958f593205250ae291. Actual JVM loading, 100 idle/close cycles and four FLV header combinations passed. No socket, streaming, ARM or APK result from this test. The NDK command is python3 -I -B scripts/media-source/tv-rtmp.py NEW_OUTPUT --fetch --android-home "$ANDROID_HOME".

### Open TV | recover NewPipe's exact NanoJSON in an isolated source build
* Reproduce scripts/media-source/test-tv-nanojson.py --m2 M2 --seed SOURCE using the checked-in nanojson-source.lock ([TeamNewPipe/nanojson e9d656d](https://github.com/TeamNewPipe/nanojson/tree/e9d656ddb49a412a5a0a5d5ef20ca7ef09549996), Apache-2.0). The 14 licensed implementation sources, not an upstream build script or binary, produce a 19-class Java 8 JAR. Preserve the origin, copyright and license in the derived artifact; com.fingmi593.source:nanojson:e9d656d-rebuilt is not the original JitPack coordinate.
* Matched NewPipeExtractor v0.26.5's SHA-pinned POM and JAR. Independent offline reconstruction passed: 110 consuming classes, 9 referenced types, 58 descriptors, 10 negative controls and a repeatable 4b747ddf803af158185d40330169e8aaf5fd5eeaf3dbd01ec5127d5f33e16304 on this Java 21 host. This proves a source candidate and static linkage only, not a runtime stream or APK.

### Open TV | primary extractor metadata complete; app source builders not wired yet
* Added the [published NewPipeExtractor v0.26.5 Gradle module](https://jitpack.io/com/github/TeamNewPipe/NewPipeExtractor/v0.26.5/NewPipeExtractor-v0.26.5.module), SHA-256 229ee44415608906b6f3485b5b38bb2f98300a53e2217980b24fa93db8292d9c. Its sources and javadoc have the same URL as the implementation but two different sizes and hashes. The verifier rejects changed descriptors, never registers them as implementation aliases, and requires the 802094-byte JAR in apiElements/runtimeElements. The rest of the module alias checks still apply.
* Gradle 9.7.1 reproducible offline projection + 44 rejection cases pass (scripts/media-source/test-tv-maven.py). 835 files, SHA256SUMS 84baedad35b5308d4dfa5c95de46d4e508835bbebaecd1c8ccda63d403056685, report 0597f71bdffe2dbedbc8193c88e297ec48556c5dad0bc5a81c4acd6e2e4d2b16. No advertised module missing now. Probe still deliberately exits nonzero: original JitPack inputs RTMP + Sardine missing in compile and runtime, plus NanoJSON in runtime only. This does not change the official build or stand in for AGP.

### Open TV | Sardine rebuilt from the corresponding public tag
* The [JitPack build metadata](https://jitpack.io/api/builds/com.github.thegrizzlylabs/sardine-android/0.9) maps the original request to [Sardine v0.9](https://github.com/thegrizzlylabs/sardine-android/tree/d0af7ae8e7ee0654a763c4c6f638a5e98b1782e9) d0af7ae8, Apache-2.0. It is a commit mapping only, not proof of the JitPack binary. Keep the derived identity com.fingmi593.source:sardine-android:0.9-d0af7ae-rebuilt, original manifest and rules, license, notice, source archive, declared dependency requests and exclusions.
* The official [JBRSDK 21.0.11 b1163.125](https://github.com/JetBrains/JetBrainsRuntime/releases/tag/jbr-release-21.0.11b1163.125) met the unchanged JetBrains 21 daemon criteria; provider SHA-512 690fbea6224aeb57478f98ad56671fdbb6e927b3513555e78088f276552c554fe672705e9c6da4a65ed8279846f42e0756bae539d8282bee01f78d2fd68f846a. On that SDK, Gradle 9.7.1 loaded Android Gradle Plugin 9.5.3 and configured the separate TV overlay offline (:help, 38 s); no application build in this host check. The 835-file classpath and scripts/media-source/test-tv-sardine.py verified all 90 Java files, 97 compiled classes, actual CatVod NetTrace and synthetic caller across the OkHttp 5.5.1 Android / SimpleXML 2.7.1 boundary, 10/10 rejections. The host-only API 24 fixture is never an input to an AAR; the source producer requires real SDK 37.0. NanoJSON repeated 2/2 and matched its previous digest.
* Separate [Actions 49231740271](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49231740271) at 84c14d7: first real same-job open media + Xray + 735-unit Java attribution with zero errors and real EventBus index; diagnostic report 27144a4d06bbe36d7d15a739b0dc4fb97bfb8b8ed6b029c3975076e112d4439a, temporary unsigned-input receipt 1ae04135c1cd5a3e5a6123817804ea4c0987f531962ae3ec1b1925626e2e41f1. Not an APK, resource link, signature, or playback result.

### 593 TV | audio delay and stale phone receipts

- Comparison only: [FongMi/Release 5.9.3](https://github.com/FongMi/Release/releases/tag/5.9.3), official Leanback arm64-v8a asset 839512359 SHA-256 `c273df292f4724b3bbc713cd908b9da27c13758589fe84d43336ca9d2e02346f`, armeabi-v7a 839512358 `45168e0a605475ce97ec846f661e999a2039f6967b58a8be175cdf41edb3fbb5`. Three DEX files and resources.arsc compare byte-for-byte across the two upstream APKs. Targeted playback property inspection identified millisecond audio delay converted to seconds on both initial setup and live edits. No official binaries or decompiled code are part of this change.
- In the open build the [audio panel](../app/src/main/java/com/fongmi/android/tv/ui/dialog/AudioSettingPanel.java) called the manager but the MPV owner lacked the offset interface. Bind the existing slider and resets to the current worker, preserve the requested delay on surface turnover, coalesce repeated steps and confirm by reading MPV back. Neither PCM capture timestamps nor subtitle offsets implement this delay. The [host test](../scripts/media-source/test-session.sh) exercised actual libmpv ±10 s, fractional +37/−115 ms, bounds, rejected foreign ticket, seek, reset, combined commands and retirement. Host JNI 34/34; Android and physical lip sync require separate checks.
- Old phone forms posting unsupported TV actions previously got a false 200. Now send explicit 409 with no secret or additional phone transfer route. Actual dispatch replay 6/6, unrelated search preserved. See [phone limits](RECOVERY.md). The 408-file TV source projection parsed; 72 altered-source controls rejected. No APK, signing, device or release involved.

### 593 TV | gain on player changes, TV branding and resume without a service

- The same official Leanback 5.9.3 playback setup also sets MPV volume. The open TV [handoff](../open-media/src/main/java/androidx/media3/common/TvPlayerTransferState.java) could read a muted Exo player but MPV advertised neither get nor set, so the destination could start at unity. Expose both Media3 gain commands, retain the unmute level, start the new output paused, and restore software gain on the same worker **before** play. Do not adjust system volume. Host MPV property readback: 0/100/33.7%, coalesced mute and seek at 35%, rejected retired and foreign owners. This is not an acoustic measurement, HDMI passthrough or physical start test.
- [TV network recovery](../app/src/leanback/java/com/fingmi593/tv/TvNetworkRecovery.java) tolerates a missing/throwing connectivity lookup on resume. Bounded retries belong only to the current foreground owner. Sleep, pause, replacement, or denied access stop retries. A late cold-start sample alone does not force a refresh. Host API 24/37 fixture: 164/164 including 20 new manager cases; screen lifecycle and no-boot source gate passed. Physical standby remains device acceptance.
- Restore the previous fork's exact **FongMi-Xray** launcher label in only the three Leanback resource sets (5.6.3 project requirement, 5.9.0 migration labels); no package/permission change. The manifest-to-label source check passed 3/3. Actual generator replay: 132/132 bindings, 106 imports, 137 Java outputs, 35/35 host JNI exports. ARM and whole-TV javac results are separate from host results. No APK assembly or release.

### 593 TV | MPV repeat, navigation and late network callbacks

* VideoActivity’s repeat-one and DLNA/Media3 repeat requests used to stop at the command gate. The local player now announces repeat for its single item, passes the mode to its owner and reads back libmpv's loop state for seekable, timed inputs. Natural file loops reset capture and caption clocks; the trimmed window loops before the native end. A live stream of unknown duration is not repeatedly opened.
* Expose remote Back/Forward seek and default-position commands only for seekable media. Convert a forward request exactly at the end to the last valid millisecond, without weakening native bounds. After natural/trimmed end, an explicit replay on the current owned occurrence opens a fresh lease; a retired item cannot reopen.
* Reproduction: scripts/media-source/test-session.sh, real host libmpv 0.41.0, synthetic timed media. Both loops restarted at 0 then disabled to ENDED / TRIMMED; default/forward/back and explicit 250 ms replay passed, stale worker rejected. All 36 JNI names matched the generated headers and host exports, including the new repeat call. This is not Android playback or a packaged application.
* If Android exposes the network service but callback registration fails transiently, the original bounded foreground-only retries now also cover registration. Ignore obsolete callbacks; do not retry after access denial or ambiguous detach. The 7 s Wi-Fi return can outlast the 5.05 s sample window. API 24/37 host fixtures: new monitor cases 4/20 → 20/20, standby 184/184 and network refresh 192/192, TV launch/boot source guards pass. The root guide now describes this branch’s TV scope and legacy web acknowledgement limits.

### 593 TV | retained local Core is not a retained playback item

* Based on the stable TV requirement (563 PROJECT §61) and the earlier 590 service contract. For successive automatically eligible Live selections only, retain one local Core if the same Activity, feed object, registered interactive foreground, observed default network, stored profile and physical owner still match. A changed save revokes the prior media epoch after the successful commit, not on a confirmed rollback. Manual/nonmatching, VOD, changed feed, changed network, pause, display suspension, stale ownership and unknown state do not qualify for this handoff.
* Close the outgoing gate and cancel old requests before requesting a receipt. Every replacement gets a new logical ticket, dispatcher, connection pool, scoped interceptor and callbacks. Bound pointer/MPV/optical inputs capture their own gate, not a later mutable field. One new bind is allowed if the owned probe fails or times out and the new selection is still current. No direct fallback, endpoint selection, certificate or account change.
* While owned, the private Service checks only its two allocated loopback listeners every 2 seconds. Three consecutive missed samples retire the physical owner. Owner replacement explicitly notifies the old client; a late stop cannot stop the new owner. This checks local listener availability, not end-to-end connectivity or an authoritative Go engine state.
* Reproduce: python3 -I scripts/vod-source-ownership-check/check-live-transport.py DIR_WITH_LOCKED_HTTP_JARS. With internet sockets disabled, the pre-change host control flow rebound 17 times on 17 selections and never observed a dead listener. Now: 1 physical start, 16 fresh client handoffs; 164 assertions / 22 scenarios including failure, late/cancelled/reset delivery and supersession. Real OkHttp 5.5.1 interceptors, projected Java lifecycle, synthetic Binder, socket and native operations. Additional passes: profile retirement 43/43; Live source 108, pending 80, pointer 21, manual 72; four v1 profiles × five JVM phases; standby API 24/37 fixtures 186/186 including a fresh visit scenario and network refresh 192/192. No device, Binder IPC, APK, signing or release validation.

### 593 TV | explicit connection timing is independent of saving and playback

* Restore the user-initiated timing action separately from offline preview and Save. Test a single normalized TV draft with its trust, UDP and fragment options. Reject a damaged profile, a pending fingerprint reset or missing trust before any connection. Only a resumed, focused editor may start a request. A late key posted after Activity pause failed the initial host replay; the new check rejects it and accepts a fresh manual press after resume.
* Run the existing validated Bridge in the editor process, not the private playback Service. It allocates a temporary local session, refuses a busy owner, and retires only its own instance. Contact only the named HTTPS 204 reference on explicit selection; no redirect, retry or certificate exception. Report request time only (10 s cap, not native setup). Pause or dismissal cancels the Call; a pending startup observes cancellation when it returns. No profile write or playback assertion.
* Host evidence: 20/20 measurement dispatch cases, 48/48 editor ownership, 50/50 clipboard and 4 profiles × 5 JVM processes. The http gate uses pinned OkHttp 5.5.1, Okio 3.18.1 and Kotlin 2.1.21. The two-JVM cancellation and silent timeout tests actually use local sockets only, with no forwarding. Nine further results use an isolated synthetic response interceptor, covering redirects, an unexpected status, a missing handshake, and cleanup on failure. No external network, live account, Android timing, real simultaneous JNI transport, APK or signing result.

### 593 TV | do not overwrite a just-edited MPV subtitle offset

* The offset panel writes a pair and immediately queries both values for display and the next edit. Reading only the previous MPV snapshot could lose the first edit: starting at +37/−115 ms, set primary to +100, then secondary to −200 before the worker polls. The original panel showed +37/−115 twice and MPV ultimately received +37/−200. The item now reads the latest accepted pair until its receipt is confirmed, only for a live READY/SEEKING worker. The native snapshot and completion checks are unchanged.
* Offline A/B: projected panel, session and item method bodies over a real host worker and initially paused libmpv 0.41.0 with synthetic dual subtitles. The immediate displays and final independent/linked native offsets were correct in 1/5 before and 5/5 after. The permanent PlaybackWorkerCheck in scripts/media-source/test-session.sh also asserts ordered pending edits, rejected out-of-range updates, unchanged pre-commit native state, confirmed +100/−200 and restored +37/−115. The full local session suite passed; this change was made after the earlier ARM module batch and has not been exercised on Android.

### 593 TV | preflight the app classpath before the two native targets

* Run 49313156219 passed the ARM modules and editor DEX, but an HTTP 404 in the ten-file DLNA input loop prevented the App Java check. The old traceback did not specify which JAR. Never infer that javac passed from a successful module.
* In the existing read-only media job, fetch its 122 extra App compiler inputs once before building either ABI. Keep the existing sources and per-input hashes. A failure identifies the filename and stops before compilation, with no alternate origin, retry or partial directory. Pass only this job's disposable directory to the existing `tv-compile.py --extras` consumer, which checks the files again. This does not build an APK.
* Offline: `python3 -IB scripts/media-source/test-tv-preflight.py <flat-input-directories...>` replays all 122 pinned inputs with a fake opener and rejects HTTP 404/429, a redirect, Retry-After, a backoff flag, a wrong payload and a post-stage edit. The standby-independent editor replay `python3 -IB scripts/settings-clear-restart-check/check-live-rules.py` also checks that cancelled edits, confirmed rollbacks and rewriting an identical profile leave an active playback owner alone; only a committed change revokes it once. These are host tests, not Android playback.

### 593 TV | preserve command-level audio delay in the sound panel

* A delay such as −37 ms or −115 ms can be accepted by the audio engine without landing on the 100 ms remote-control grid. Leanback used to render the thumb position instead of the accepted delay. Show the exact value on the label and thumb until the first key edit. Keep the same grid and reset behavior; do not change audio on entry or apply this presentation change to other flavors.
* The offline session check runs the production offset panel methods, SliderUtil and TvAudioOutput with widget-event substitutes. Across two locales, two flavor conditions and 17 delays, 24 of 272 display checks failed before and none afterward, including moving back to the initial grid point. The native host session and 120,064 sink/clock checks pass separately. This is not direct Android rendering or TV audio evidence.

### 593 TV | reject subtitle timing outside the playback limit

* Exo's TV button command used to forward an out-of-range subtitle delay to libass and throw. Check the final value for set, add and cycle before writing; keep the current secondary time. MPV now checks the same ±300 s pair on entry to both its session and worker. A rejected value cannot replace the last valid pair during surface handoff, and a released session ignores late changes. The ±10 s audio range is unchanged.
* The session host regression projects the real command/parser and libass setter, and the MPV session/worker methods with simulated lifecycle and dispatch. Against 8dd7313, accepted results matched in 18/28 command and 8/28 MPV checks. Both reached 28/28 after the guard. This does not test Android widgets or native decoding.

### 593 TV | seek test ownership through an untimed PCM drain

* The host test could demand an additional clock from a queued PLAYBACK_RESTART **after** it had already verified 750 ms, applied the offsets and resumed. One of 12 controls failed. A delayed-consumer trace showed 9 of 12 runs received a queued restart with a current ticket but no clock before a valid matching EOF. No failure in the playback worker itself was demonstrated.
* Use the same request-bound event reader as the production worker, including native entry/reason/error checks. Keep both paused clock checks and the original deadline. After resume, require ownership on any extra restart and require exact EOF before asserting all expired-ticket refusals. Normal 12/12 and delayed 12/12 emitted 107,999 PCM samples apiece, with 880/437/880/440 Hz in sequence. In 3/3 negative controls an explicit newer stop made the original request's next poll fail. This is a host test correction only.

### 593 TV | retain a pending seek across output replacement

* A surface, decoder or output change could reopen a seekable title at its old position before MPV confirmed a new seek. Keep only the last accepted target for the same active worker until confirmation. Do not change the render clock, settle the original seek receipt early, reopen a retired worker or transfer a position to a different title. The usual target checks still apply at handoff.
* Offline A/B on a synthetic four-second clip using the session's detach method with an item facade, real slot/worker and two successive Linux libmpv decodes: 2/5 before, 5/5 after. The last of two pending jumps now reopens at 1700 ms rather than 250; default and trimmed end return 0 and 1599 ms. A confirmed jump remained at 1300 and a non-saving detach left the original 250 unchanged. PlaybackWorkerCheck exercises the real second output, rejected follow-up, default, end clamp and retired owner. The full session suite passed, as did compiling the player adapter and its dependencies against host-only API 24 symbols. No physical Surface or TV result.

### 593 TV | late Wi-Fi after two kinds of foreground failure

* When connectivity service lookup and callback registration both fail transiently, counting them against one retry budget could leave a resumed TV without a monitor after the last ordinary sample. Start the separate bounded registration budget **once**, when the manager is first obtained. Permission denial, uncertain detach, backgrounding and display suspension still stop retries. No background keepalive or boot start.
* API 24/37 framework fixtures: 90 seconds behind another Activity, two missing service lookups, two failed registrations, Wi-Fi at 7 seconds. Both old runs missed the return; both new runs refresh exactly once at 7.35 seconds. New cases 6/12 to 12/12; combined 198/198. An independent matrix of zero to three lookup/registration failures, Wi-Fi at 7 or 11.5 seconds and both API contracts passed 64/64. Network-retirement tests 192/192. These are simulated framework events, not actual Hisense standby.
* Prior [non-APK CI at f4ae58b](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49316743478/job/151748725979) verified all 122 compiler inputs without retries, 736/736 Java inputs (zero diagnostics), EventBus generation, DEX API 24 on each ARM target, MPV JNI 36/36 each, disc JNI 6/6 and 44/44 host Go imports. Audio AAR SHA-256 c708e1d37b932bc8fb07d062f59daf7ea4db336e56ceadd23978383e30d4a563; MPV AAR 12c5b6e8fb10b914034b29107265cd50bb0363ced54d1f03c3aff297c434bdde. That run predates the latest TV edits. No APK production, signing or Android playback was attempted in this batch.

### 593 TV | first foreground without a screen receiver

* A late power sample and unavailable screen receiver together could leave the resumed screen unable to renew, even when a current network or binding callback arrived later. A live foreground attachment can now use the existing bounded power checks on its own. No fabricated screen-on, retry of receiver registration, new permission, background task or boot listener. No retained Live transport without an attached receiver.
* Host API 24/37: original receiver cases 8/20, repaired 20/20, complete standby suite 218/218. Independent Home/Live/VOD × ten cases × two initial power faults × two API contracts: 120/120. Validated Back/long absence, cold startup, owner/network callbacks at seven seconds, no wake while asleep and no callbacks after teardown. Network refresh 192/192, three launcher labels and no startup receiver in tracked manifests. No Android, APK or hardware claim.

### 593 TV | network handoff before the first interactive display

* At first launch a Home or Live configuration request may fail before the power service confirms the foreground. A real offline → online or Wi-Fi → Ethernet transition was then lost as if it were the first network sample. Distinguish an observed replacement from initial connectivity, preserving only the newest epoch and the normal power, readiness and ownership checks. A duplicate callback alone does not schedule a refresh.
* API 24/37 host tests with the real configuration submission and callback methods, inert HTTP failures and a virtual queue: change at 100 ms, power confirmed at 200 ms. Home and Live each went from 2/6 to 6/6; their complete suites passed 56/56 and 64/64. Added policy checks for two early changes, Video and Home's separate recovery. Full host gate passed, including 134 policy checks and 218/218 on the separate standby fixture; optional external nine-file receipt not run.

### 593 TV | replace output during a native repeat

* Between a natural MPV loop seek and its decoded restart, replacing the output used the old end position. Remember the rewind in the immutable playback snapshot for handoff only. A newer user seek wins; do not change the displayed clock, the track list or an unconfirmed receipt. Actual playback restart clears the marker.
* Projected event, command and detach methods 18/24 → 24/24. An isolated producer barrier after the real Linux libmpv loop seek held the handoff window open: second output decoded at 3609 ms before the fix, 0 ms afterward. An explicit 2234 ms jump survived on both sides. The full synthetic native session passed, including a natural loop, a trimmed ending, loop-off to EOF, queued seeks, audio and timed text. Host only; not an Android Surface or device test. Neither fix started an Actions run or generated an APK.

### 593 TV | late Live configuration and list results after a network change

* A playback-service binding could be ready while the first remote Live configuration or the separate HTTP list named by it was still loading. A Wi-Fi replacement then consumed the only foreground refresh before the UI received the transport failure. Wait for the same initial request to settle, including an empty failure result. Its completion signals readiness only; no wake or extra retry is created. Keep the binding, active playback, user selection, address and generation checks. TLS, parse failures, local files and plugins still receive no automatic retries.
* Host projections against c6e40b0: the first-load cases in `check-home-reload.py` went from 22/30 to 30/30. `check-live-publication.py` covers both arrival orders, edits, old task results and a failed second fetch (40/52 → 52/52). An independent check wired those Live screen, ViewModel and task-delivery methods to the production foreground adapter on one JVM with simulated Android API 24/37 and a virtual clock. With results after 400 ms or 7 s, 48/68 → 68/68. These are inert transport outcomes, not real HTTP, Android execution or TV playback.

### 593 TV | use the displayed provider, not a new list or an equal name

* A provider panel left open across a reload could select an old row or apply a long press to every row in the **new** list. Check the displayed dialog, configuration generation, list, holder and exact provider before dispatch. A stale long press stays consumed. Hidden settings actions don't run in the playback chooser. Scroll, highlight and explicit reload use provider identity: choosing a different source with the same label must not clear its groups. Saved provider keys and database semantics are unchanged; this does not migrate name-keyed settings.
* Host: the two Leanback classes and actual selection methods on fake Android widgets/DAO went from 6/85 to 85/85. Five extra playback-chooser checks brought the final suite to 90/90. The Activity input/selection matrix went from 466/478 to 478/478. Separately type-checked both classes, their real parent and widgets and the two generated ViewBinding sources against RecyclerView 1.4.0, Fragment 1.9.1, ViewBinding 9.5.3, Material 1.14.0 and host-only API 24 symbols, with model/resource utility declarations. No Android rendering or disk writes tested.

### 593 TV | replay the same programme across minute/second formatting changes

* A JSON guide may use either 10:00 or 10:00:00 for the same instant. Compare the parsed start, end and title; keep the first row, in stable time order. Equivalent replacements retain the highlighted airing and replay position. A different title or a one-second difference remains a new airing. The unparsed-row fallback and raw equality contract are unchanged.
* Replay and guide checks 375/411 → 411/411. The real Epg, EpgData and Formatters classes with Gson 2.15.0 passed 2,048/2,048 assertions (1,664 before), including overnight rows, four time zones, 16 spelling pairs and recovery after malformed siblings. JSON only, with inert Android, XML dispatch and conversion boundaries. No live source, APK or device.

### 593 TV | protect the active guide and skip empty replay requests

* A background guide refresh used the same LC group name and index after a station or list changed. Capture the provider, group, station and configuration generation before scheduling. Check those identities before XML/JSON work, UI delivery and the next 30 s timer. Do not lazy-load a replacement list. Lock only the channel's schedule reads, not I/O. This does not claim that an already-started transfer was aborted.
* The generated Favorites row can also share a name with a provider group. Prefer the visible provider used to publish that LC identifier, while preserving an existing keep-only identifier when there is no matching provider. In the JVM browse harness, queued work, replacement after XML, a posted result and a pending timer went from 4/42 to 42/42. With empty/populated Favorites, hidden groups and legacy controls, 54/66 → 66/66. Existing favorites checks: 234 assertions plus 32 origin checks.
* Like XMLTV, JSON schedules must not turn an empty interval into a zero-duration catch-up request. Reject it after the overnight correction; one-second rows, explicit 24:00 and genuine day rollover remain valid. Leanback replay 423/435 → 435/435; independent locked Gson 2.15.0 checks over four zones and three dates 2,264/2,408 → 2,408/2,408 (includes the prior 2,048 clock checks). Guide calls and views were simulated. No live stream, APK or TV.

### 593 TV | reject an obsolete browse result before installing playback

* A channel chosen by group/index can be replaced during source resolution or before delivery to PlaybackService. Carry a process-local owner check in the existing selection tag. Confirm catalog and original channel identity plus the live request's selected line and address on resolution and at handoff, before canceling navigation or changing player state. Do not add identifiers to media extras. A display-only label edit or a change to a different line must not cancel the selected programme.
* Host replay of the resolution, selection and service delivery methods with a synthetic resolver/player: 5/18 → 18/18 for catalog swaps, generations, tag and ID checks, explicit reselection and VOD resume. With actual LivePlayRequest and the Channel index/address methods, 20/26 → 26/26 for in-place line changes and preservation controls. Follow-up guide 66/66; live input 478/478; source commit 108/108; pending owners 80/80. These checks do not run the Android service or transport.
### 593 TV | keep repeated provider groups distinct through media browsing

* TXT and JSON may repeat a visible group name. A second identically named folder previously sent its callers the first folder's channels, even from a search result or favorite. Use a browse-only key for the later groups; retain literal titles and legacy first-provider IDs, reserve all literal labels (including embedded separators), and leave the synthetic Favorites row out of provider enumeration. Use that same key for lookup, guide ownership and previous/next.
* Existing TV bookmarks still contain the original group, station and optional line. Prefer the matching source, preserve embedded @@@ in it, and require a unique exact source match for unnamed rows. Do not rewrite the bookmark or the active line to find the neighboring station.
* [Browser handoff regression](../scripts/live-catalog-ownership-check/check-browse-selection.py): 36/88 → 88/88 for repeated groups, including literal suffix collisions, hidden groups, source disambiguation and changes to other groups. Existing selection 26/26 and guide 66/66. In a separate JVM check, actual TXT parsing, group/channel policy and bookmark methods fed Media3 1.11.1 and Guava 33.8.0-android through search, favorites and playback handoff: 40/200 → 200/200 per host API flag (24 and 37). In-memory Android boundaries, synthetic sources and player; no device or APK.

### 593 TV | preserve M3U station identity from import to selection

* On 1cf9c64 the title parser accepted quoted values, but a second set of whole-line patterns could miss a group or channel number, or read a lookalike attribute inside a description or title. Two groups carrying the same station name could then collapse into one, losing the original selection and saved line.
* Collect the exact group-title, tvg-id, tvg-name, tvg-logo and tvg-chno keys during the existing EXTINF scan, before the title separator. Keep single or double quoting, escaped and doubled quotes, commas and whitespace around the equals sign. A backup line that omits a field retains its value; an explicit empty field still clears it. Playback headers, catch-up settings and selection policy are unchanged.
* [M3U import and favorites](../scripts/live-catalog-ownership-check/check-favorite-lines.py): 51/420 → 420/420 host assertions, including numbered selection, EPG identity, same-name source isolation, merged favorites and bookmark restore. In a separate offline comparison with the actual 563 (1b90f57) and 590 (bec0bf4) selection classes, 300 catalog aliases and two controls across two groups and four quoting styles gave the same results for each reference: ownership 604/2,416 → 2,416/2,416 and selection 12,684/14,496 → 14,496/14,496. Catch-up stayed excluded in all 14,496 cases. Synthetic JVM inputs and in-memory Android boundaries, not network playback or APK tests.

### 593 TV | bind M3U playback fields and guides to actual attributes

* The station fix in 79f33ed left catch-up templates, the User-Agent and the guide list on separate whole-line patterns. These could take playback fields from a title, a quoted description or a similarly named property. Read them with the same quoted-field scanner, reserving plain guide URLs for the EXTM3U header. Preserve an explicitly configured guide, station-before-header catch-up priority, VLC User-Agent overrides and unquoted comma-separated guide lists with queries.
* [Playback-field replay](../scripts/live-catalog-ownership-check/check-favorite-lines.py) now uses the real Catchup implementation, with a synthetic time window. 44/174 → 174/174, alongside the 420/420 station identity checks. A separate offline JVM projection of Channel.live, getHeaders, hasCatchup, Live.getEpgXml and getEpgApi also checked append mode, replacement and an existing query: 36/288 → 288/288 combined results. No URLs fetched, no player, Android runtime or package check in these cases.

### 593 TV | distinguish a provider named Favorites from the generated row

* When the TV restores a saved station, try real groups in their existing order before the aggregate row. A real station and its Favorites copy may share the exact line but not its headers or guide. A line found only in Favorites still beats a name-only match. For unnamed stations, reject genuinely ambiguous provider matches, not a copy of the same row in Favorites.
* [Bookmark owner replay](../scripts/live-catalog-ownership-check/check-favorite-lines.py) covers three localized or punctuated names, colliding/non-colliding groups and eight restore paths through parse, save, reopen, findKeepPosition, LiveActivity.setPosition and getHeaders: 33/48 → 48/48 on the host. Line labels and embedded @@@ remain supported. No persisted format change. If the label, station and line are identical, a legacy bookmark cannot encode which view was active; prefer the provider.
* That check covered bookmark choice, not metadata after source reordering. See the follow-up below.

### 593 TV | retain the correct source when Favorites merges same-name stations

* In 2e4dc92 a saved line could resolve to the correct URL but use the first source's User-Agent, guide, channel number and replay template after a catalog reorder. Only a merged Favorites row now keeps a transient line-to-source mapping. Choose the matching metadata on line changes, preserve guide days per source and apply late XML titles/logos even to the inactive sources. Regular groups, saved bookmark format and the original source rows are unchanged.
* Take the merged row's selected playback data together before resolving a live or replay address. No channel lock is held while resolving an address or fetching guide data. [Favorites replay](../scripts/live-catalog-ownership-check/check-favorite-lines.py): reorder 84/96 → 96/96, backup lines 16/24 → 24/24, late XML 7/30 → 30/30, change during live/replay resolution 16/32 → 32/32. The last two negative controls omit just the late-guide and playback snapshot changes respectively.
* Separate two-thread checks: switching during XML bind 0/32 → 32/32. Compiled the complete Channel, Group, Catchup, HeaderAdapter, Formatters, LiveSourceAdmission and LiveApi classes against Gson 2.15.0 and Guava 33.8.0-android with Android, source I/O and result boundaries replaced in memory. With three providers and two lines each, switching during deferred resolution went from 0/96 with the playback snapshot disabled to 96/96. Both runs rejected all 96 retired requests and kept the derived mapping out of serialized JSON. Synthetic station markers only; no real accounts, streams, APK or device.
### 593 TV | replace a live import without retaining an incomplete list

* Cancelling a running TXT or M3U import used to consume the interrupt and publish a nonempty prefix. A later selection of the same provider skipped parsing and could miss the bookmarked station or keep the wrong guide. Build pending groups and guide metadata separately, keep the source playback settings and publish only completed rows. Do not substitute a partial import for existing groups. No format, login or player change.
* [Catalog replay](../scripts/live-catalog-ownership-check/check-favorite-lines.py) at 2445415 versus this change: interruption before parsing, at each of three groups and at each finalization step, with and without a configured guide. Intact original state 0/28 → 28/28; complete bookmark/Keep re-entry 6/28 → 28/28. A separate two-worker JVM replay with the actual ViewModelTaskRunner and pinned Guava 33.8.0-android replaced the task while it was parsing. Callback selection was already correct (72/72), but correct rows, selected line, guide, logo and headers improved from 6/72 to 72/72. Recovered selections also matched 563/590 and current opt-in decisions 144/144 for built-in, custom and unrelated stations; current catch-up remained excluded. In-memory executor adapter, application method projections and synthetic data only; no HTTP, Room or device claim.

* Also compiled the complete LiveParser, Live, LiveApi, Group and Channel on the host with Gson 2.15.0 and Guava 33.8.0-android. Interrupted during each group/station conversion, then retried the same feed with new items. Cancellation without partial state and successful reopen each went from 0/24 to 24/24 per format (JSON, TXT, M3U); synthetic content loader, translation hooks and Android/storage substitutes only.
* [Live artwork](../scripts/live-catalog-ownership-check/check-live-artwork.py): a merged favorite can change logos without changing its Channel instance. Refresh the selected artwork on a line change or late XML logo, and ignore a retired request's completion. Normal channel changes stayed 132/132. Line/guide handoffs 44/248 → 248/248; a separate replay with actual group/line/guide binding methods 0/96 → 96/96.

### 593 TV | retire the previous poster, description and search terms on title changes

* [VOD detail](../scripts/vod-source-ownership-check/check-detail-delivery.py): on source replacement drop the old poster request, synopsis and clickable text before delay, failure or a sparse result. Same-source incremental fields remain reusable. Host detail presentation 12/48 → 48/48; existing handoff, deadline, Keep and retirement suites remained green. JVM projections with Android and image-loading substitutes, not a playback, APK or device test.
* A new Intent for another selection now clears the previous search row and invalidates queued clicks. A manual or automatic provider fallback for the current title keeps the terms. Blank titles no longer create buttons and a title consisting of opening parentheses no longer fails during splitting. The same offline check exercised the Intent, current button and queued callbacks (0/16 → 16/16) plus valid, empty or incomplete names (6/11 → 11/11).
* Also compiled the full PartAdapter and PartUtil against RecyclerView 1.4.0 and the generated AdapterPartBinding with a resource-size substitute. Compiled the VOD and live artwork callback bodies against actual CustomTarget, Glide 5.0.10 and Media3 UI with projected binding fields and a no-I/O image loader. These are host-only type checks using an API 24 framework jar; no Android execution.

### 593 TV | episode controls and external-player returns

* [VOD handoff](../scripts/vod-source-ownership-check/check-detail-delivery.py): a replacement title or provider retires the old source flags, qualities, episodes and ordering controls immediately. Delayed clicks must belong to the current list generation and adapter position, even when a replacement uses the same two labels. Leaving fullscreen restores only an attached, shown target from the current source, otherwise the video. Unchanged Intents retain valid controls. Host projections of the Activity, adapters, controller and History: ordering 8/44 → 44/44, focus 1/16 → 16/16. All four mutations (missing generation check, position check, row clear or focus reset) were caught.
* [External player](../scripts/live-catalog-ownership-check/check-live-input.py): a user return with no usable timestamp no longer rewinds playback. Accept nonnegative Integer and Long positions, including an explicit zero; completion is independent of position. Replay starting at 60 seconds: 603/610 → 610/610, including late returns and lost playback ownership.
* Offline JVM tests use UI, task and playback doubles. The complete ArrayAdapter and PlaybackIntent compiled against an API 24 host framework jar, RecyclerView 1.4.0 and generated AdapterArrayBinding with app helper signatures. The non-APK CI at 1f6ddf1 checks 4e15c35 and predates these changes; no device or APK result is implied.

### 593 TV | recycled episode buttons and form receipts

* [Episode direction](../scripts/vod-source-ownership-check/check-detail-delivery.py): the active row now keeps the localized arrow returned by the TV controller instead of changing only a visible label. Scrolling away and back used to show the previous direction. Rebind and repeat-tap checks moved from 0/16 to 16/16; stale owner and position checks still apply.
* [Form handling](../scripts/settings-trust-save-check/check-phone-ack.py): a failed POST read stops before dispatch. A missing or unknown POST action returns 400, not an acknowledgement. The two unsupported phone imports still return 409; no new transport or import handler. Offline JVM cases: refusal 6/14 → 14/14, failed reads without dispatch 0/9 → 9/9, known actions 9/9 and GET unchanged.
* These checks exercise Java paths with local substitutes, not Android TV or a deployed server. The preceding [non-APK job](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49362657954) stopped on HTTP 429 for org.jupnp 3.0.6 before SDK compilation. Local hash replay is not a green build for this revision.

### 593 TV | late playback sources and compiler input backoff

* [Episode handoff](../scripts/vod-source-ownership-check/check-detail-delivery.py): after choosing reverse order, switching to a newly delivered provider used to show descending page labels but ascending episodes. New sources now start in the saved sort direction; the active episode and playback direction are preserved. Late-source checks moved from 16/32 to 32/32. The local cross-check with full Flag and Episode classes moved from 64/128 to 128/128 (UI and storage substitutes).
* [Compiler preflight](../scripts/media-source/test-tv-preflight.py) now identifies a server delay as bounded seconds or a validated GMT date, or explicitly marks it unspecified/unrecognized instead of printing an arbitrary header. No retry; no change to the origins or pins. Offline replay: 122 locked files, 11 stop cases including 429, 503, 200 with Retry-After and an altered staged file. The earlier 429 log did not capture the delay; this cannot reconstruct it or certify that the limit has expired.
* Host and source checks do not replace the SDK 37, dual-ABI and Go runner checks or a TV device test. No APK or release was requested.

### 593 TV | live channel changes just after wake

* [Live visit](../scripts/standby-recovery-check/StandbyContract.java): the default network can keep its ID while DNS, gateway, interface or available address families change. Before keeping a live transport, check the known link shape and confirm that the sampled interface is still the default. A missing or failed sample cannot authorize reuse. The read does not consume a pending change notification. Cosmetic address rotation or DNS reordering alone does not force a restart.
* Offline handoff probes used the real recovery adapter, projected service/pipe methods and OkHttp, with Android, socket and native substitutes. After a seven-second offline wake, retuning before or during the handoff moved from 12/36 to 36/36 on API 24/37 fixtures. A separate probe with a still-connected former default and a denied-access control moved from 10/20 to 20/20. The standby suite passed 545/545 across API 24, 25, 32, 33 and 37 fixtures. These are host results, not an SDK 37 build, APK or TV test.

### 593 TV | phone drafts: two gates before a settings write

* [PhoneDraft](../tv-extension/src/main/java/com/fingmi593/policy/PhoneDraft.java) accepts one pending value for an active editor. The review describes only what will change. TV confirmation allows the pending input to fill the draft, never to persist it; Save remains a separate TV operation. As in the earlier form, both live-rule fields must arrive together. A deliberate blank clears that field on confirmation; the built-in checkbox remains independent.
* [Host replay](../scripts/settings-clear-restart-check/check-phone-draft.py) covers eight profiles in seven fresh JVMs each. It checks review without confirmation, cancelling an edit, closing during Save, rollback, successful Save and reopening against an initial fixture. The policy and store are real; editor methods are projected, with Android and JNI substitutes.
* [TvPhoneInput](../app/src/leanback/java/com/fongmi/android/tv/ui/dialog/TvPhoneInput.java) owns the foreground QR dialog, network snapshot and elapsed-time deadline. Only a requested form can be opened, not a background phone endpoint. Losing the screen, foreground, editor or network cancels it. Pending permission or a QR dialog also blocks queued parent-editor actions. The host's old phone actions still reject submissions.
* [PhoneTransfer](../app/src/leanback/java/com/fongmi/android/tv/ui/dialog/PhoneTransfer.java) uses the pinned NanoHTTPD on that private IPv4 interface only. The browser strips the random single-use ticket from the fragment and sends it in a header; the input goes only in the request body. The form is self-contained, returns no current values, requests no storage, and disables editing during submit. A ready page is not proof of delivery. The same-subnet, same-origin form is for trusted LANs only; HTTP is **not encrypted** and does not authenticate devices. No TLS policy changes.
* `bash scripts/fingmi593-tv-check.sh host` checks the draft lifecycle and legacy form rejection. On a Linux host with libseccomp, run `bash scripts/fingmi593-tv-check.sh phone /path/to/nanohttpd-2.3.1.jar` using the exact JAR in [the lock](../scripts/media-source/app-androidx.lock). [PhoneTransferWitness](../scripts/settings-trust-save-check/PhoneTransferWitness.java) runs the receiver with a simulated listener and request objects, while IP sockets are disabled. An additional offline trial ran the rendered JS through substitute browser controls and the real NanoHTTPD parser in memory (10 cases, 380 assertions). Not an APK, Safari, handset, Android Keystore, TV or LAN test.

### 593 TV | single-run emulator acceptance (not a release)

* An explicit change to [.ac/fingmi593-tv-test](../.ac/fingmi593-tv-test) on the clean 593 branch selects the [Android test job](../.github/workflows/fingmi593-tv-test.yml). The ordinary open-media job still stops before APK assembly. No release, tag, artifact upload, production key or external media account is involved.
* [tv-test-apk.py](../scripts/media-source/tv-test-apk.py) uses Gradle 9.7.1, JBRSDK 21.0.11 b1163.125, the locked 835-file mirror and Media3 1.11.1 metadata. The Android SDK, Build Tools and NDK must already match this runner. RTMP (f0f713a), Sardine (d0af7ae) and NanoJSON (e9d656d) keep distinct local identities. Only this temporary test overlay substitutes them. The canonical repositories, shipping Gradle setup and original JitPack coordinates are unchanged.
* Before any test signing, the same job must finish the two native builds and TV Java receipt. Check both unsigned Leanback debug APKs, including the generated Room and EventBus code, phone UI classes, complete native inventory, alignment, package, ABI and boot policy. Sign with a single ephemeral test key; recheck its v2 signature and unchanged payload. Record both hashes from `TV_TEST_SIGNED`. Never use a test build for an update or install over an existing user profile.
* [AVD batch](../scripts/media-source/tv-emulator-test.py): one disposable Android 11 Google APIs x86_64 emulator with the official translation bridge, loopback-only test networking and synthetic media. New SDK license terms or missing KVM are blockers, not consent or passes. Only advertised ARM ABIs can count as installed. The manual runtime-module install permission is intentional; Leanback must omit the upstream updater and boot receiver. Results for installation, foreground, settings, draft persistence and playback are separate; log failures and untested coverage rather than treating compile success as playback. No real phone, external subscription, physical TV standby, remote D-pad or long-run playback certification.
* [First assembly trial](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49434339229) reached the Android resource merger, ARM inputs and Java source receipts, not an APK: CatVod independently requested six older modules plus legacy support annotations. In the test overlay only, resolve the App’s compile/runtime graphs first, align CatVod to those selections and the same exclusions, then require the final App runtime graph to be unchanged. The Gradle 9.7.1 synthetic metadata fixture reduced unresolved requests from seven to zero in each configuration; real Android assembly and installation are separate checks.
