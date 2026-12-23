# 593 TV 測試清單與紀錄

[回開發紀錄](DEVELOPMENT.md)

**2026-12-20 更新｜測試基準 `43b49e4`，後續結果逐列註明版本｜只涵蓋 Leanback TV。** 這不是發版驗收。先看 [客製功能與已知問題](#tv-priority)，再看 [全功能巡檢](#tv-sweep)、[分層測試證據](#tv-evidence) 與 [逐輪紀錄](#tv-history)。563／590 是需求對照，測試對象都是 593。另見 [Freestyle Android 11 模擬器交接與避坑](FREESTYLE-ANDROID11.md)。

**目前正式清單：32 通過／6 未達標／31 待驗，共 69 列。** 各列保留實測版本與環境；不把局部子項或歷史主機測試算進整機通過，也不是最新版整表同一 APK 的驗收。

**優先待解**：Android 11 的 ARM 轉譯環境中，兩個 ABI 都能進首頁、播放合成影片，但有效設定的離線檢查和全新安裝後的儲存都曾令程序重啟。原生 x86_64 的獨立測試不能證明 ARM 已修好；實體電視、真實片源和海信待機仍未驗收。

- ✅ 僅代表該列所寫的版本、環境及操作通過。❌ 已執行但未達標，包含中斷、證據不足及已確認的功能差異，原因分列。⬜ 尚未執行該項驗收。**未測不等於失敗，程式已改也不等於通過。**
- **候選**：未加觀測事件的 593 測試 APK，非上游原版或正式發行包。**轉譯雙 ABI**：Android 11／API 30、x86_64 模擬器轉譯 ARM64 和 ARMv7。**觀測版**：相同來源另加事件標記。**獨立測試**：只編入指定元件，不是整個 App。**主機**：JVM、Go 或桌面原生測試，非 Android。
- 「最近證據」保留最後一次實際跑過的版本；**不是全表都在最新版重測**。待測列寫的是通過條件。每輪只更新有新證據的列；同一項、同一層重測成功，才把 ❌ 改為 ✅，原失敗留在逐輪紀錄。只記去識別的結果，不附私人輸入或原始日誌。

<a id="tv-priority"></a>

## 優先：563／590 客製功能與已知回歸

| 編號 | 狀態 | 驗收項目 | 最近證據／通過條件 |
|---|:---:|---|---|
| X01 | ✅ | 設定入口與錯誤輸入 | `0cff502` 候選、轉譯雙 ABI：方向鍵進入設定及 Xray；無效草稿拒絕，取消未寫入。 |
| X02 | ❌ | 有效草稿只做離線檢查（B03） | `#50099635359` Android 11 轉譯雙 ABI 仍會重啟；`#50109015948` 進一步確認類載入完成，但原生 VERSION／CHECK／TRUST 呼叫都在返回前崩潰。尚未修復，不能只歸因保存或環境。 |
| X03 | ❌ | 全新安裝後儲存最小設定（D09） | `#50099635359` 全新安裝、轉譯雙 ABI：保存仍令程序重啟。原生首次呼叫問題仍待定位修復，不能算已持久化。 |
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
| X14 | ⬜ | 關閉背景播放後釋放，返回只恢復原項目 | 直接點播關閉背景的停位、同集同時間、快速返回及正常 Back 釋放在 `#50172858927` 兩 ABI 通過；開啟背景的桌面續播、回原進度及正常退出在 `#50178674442` 兩 ABI 通過。`#50228380794` 最新 ARM64 廣測 ON 再通過；OFF 實際停位成功，回原頁後未證位置前進。`#50234817076` 仍驗到 OFF 暫停持位；返回後時間戳記與位置出現不相稱的更新（`BG_OFF_RETURN_POSITION_JUMPED`），不能算續播穩定。`#50245689577` 無 App 診斷投影的正常測試包再驗直接 OFF 7/7：同集同位置返回、快速返回、正常離開及釋放；未改產品，之前不穩定仍保留。代理工作執行緒、監聽器釋放仍未驗，不以直接播放替代。 |
| X15 | ⬜ | 連續切台、切換服務與退出 | 候選整合驗證：可重用時不重啟，來源改變時淘汰舊請求；退出後無殘留及晚到重啟。獨立測試見 I03–I05。 |
| X16 | ⬜ | 原生 ARM 與真實播放 | ARM64、ARMv7 各重測 X02／X03，再核對直連與指定代理的真實直播、點播、切台與停止。不得以轉譯結果代替。 |
| X17 | ⬜ | 海信電視待機後網路晚到 | 實體遙控喚醒、同一 Wi-Fi 重連、網路延遲恢復；首頁、節目表、直播及點播不強退即恢復。 |

<a id="tv-sweep"></a>

## 全功能巡檢：上游與整合功能也要跑一輪

### 安裝、首頁、片庫與設定

| 編號 | 狀態 | 驗收項目 | 最近證據／通過條件 |
|---|:---:|---|---|
| A01 | ✅ | 雙 ABI 測試包組裝及安裝 | `0cff502` 測試組裝成功；`43b49e4` 候選轉譯雙 ABI 安裝、雜湊與版本核對通過。非正式簽章或升級驗證。 |
| A02 | ✅ | 冷啟動與焦點 | `0cff502` 候選、轉譯雙 ABI：啟動 8 秒後首頁仍在前景、取得焦點；`43b49e4` 再驗首頁。 |
| A03 | ⬜ | 暖啟動、背景、程序重建及升級 | `#50172858927` 直接點播關閉背景時，兩 ABI 回到同一活動和原集原進度，亦驗過一次快速返回；程序重建、升級後遷移、首頁其他選取位置仍未測，不以全新安裝代替升級。 [#50767059414](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50767059414)（`a5eef802`，2026-12-21 09:24:56 UTC）首頁程序重建 **0/3**：Android 11 API 30、ARM64 轉譯，試簽與實裝 593（`b46bfdda…569b`）吻合；最早停在送 Home 鍵前的首頁擁有權查驗 `A03_OWNED_HOME_UNWITNESSED`，沒有證據分辨視窗、保存資料結構或播放工作階段的哪個前置未證。因此未背景化、未回收舊程序、未驗從系統總覽返回，不判 App 故障；真升級、Android 9 與海信仍未驗。清理完成，只上傳 [517 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50767059414/artifacts/17423932068)，沒有 APK 或畫面。 [#50774299649](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50774299649)（`27082115`，2026-12-21 10:07:36 UTC）程序與工作重建子項 **2/3**：Android 11 API 30 ARM64 轉譯；當輪試簽與實裝 593（`dad9efc8…a79f`）吻合。使用 Android 11 正確的預設顯示器焦點讀取，只改測具。用普通 Home 鍵去背景，10:07:12 UTC 核對原工作之首頁已停止、系統有非空保存狀態；10:07:13 UTC 用標準 Android 方式回收已停止的本輪自有程序，核對舊 PID 不在但原工作與保存狀態都留存。再送一次一般總覽鍵，未取得合法總覽視窗及已聚焦自家卡片的證據（`A03_OVERVIEW_UNWITNESSED`），未送確認鍵，故未驗回開新程序，不能當 App 故障或升級回歸。清理完成；唯一 [563 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50774299649/artifacts/17427517232)，無 APK 或畫面。Android 9、海信及真升級未驗。 [`3e300c45`／#50805409377](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50805409377)（2026-12-21 13:11:11 UTC）獨立「所有應用程式」復原子項 **0／1**。Android 11 API 30 ARM64 轉譯已真開機，當輪試簽和實裝 SHA（`ac3247f8…abc6`）吻合。實機最早在第一個 Home 鍵前停於 `A03_LAUNCHER_INITIAL_OWNER`；系統 launcher／Apps handler、當前 Home 工作及 PID、無播放的前置未能分因。未送 Home 鍵、未回收程序、未開 Apps，沒有按卡或驗新 PID。前置的 fake 裝置結果不計入，舊 Overview 2／3 不變，不判產品有故障。工作區清理後，唯一 [519 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50805409377/artifacts/17441365022) 已下載，核對 ZIP、單一 538 B JSON、同 run／attempt／commit／實裝 SHA 及 0 個證據。沒有 APK 或圖片上傳。 [`656c6d6a`／#50888048282](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50888048282) 因執行標記格式錯誤在選取測項時停止，**未跑** Android，沒有 APK 或收據。格式修正後的獨立 [`0478883a`／#50888273378](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50888273378)（2026-12-21 20:23:24 UTC）為 **0／1**：Android 11 API30 ARM64 轉譯真開機並實裝同輪試簽 `5d05c7a4…85d7`。同 App 的首頁、PID 與無播放前置過後，不能核定系統「所有應用程式」按鍵的啟動目標（`A03_LAUNCHER_APPS_KEY_TARGET_UNWITNESSED`）；未送 Home 或 Apps、未回收 App 程序、未做重新開啟，不能據此判產品故障。清理完成，[唯一 520 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50888273378/artifacts/17477645707) ZIP SHA-256 `070324a89fe6d8999e7f9500626aaca953a0468c4bdb92ce12d1c99ac274ee34`、單一 538 B v81 JSON、run／attempt／提交／實裝 SHA 與 0 個階段已核。Android 9、海信、真升級仍未驗；正式總表不變。 [`6a3ea6a9`／#50910706097](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50910706097)（2026-12-21 22:21:47 UTC）Android 11 API 30 ARM64 轉譯真開機，已核裝本輪 stock APK `db30dcc8…94d8`。該映像的正常應用程式啟動器查詢明確找不到 ALL_APPS 目標（`A03_LAUNCHER_APPS_KEY_TARGET_APPS_NOT_RESOLVED`）；未發 HOME、未回收背景程序、未送 ALL_APPS 或改用直接啟動，從抽屜按 App 圖示重進子項仍 **0/1**。這是此映像的入口未可驗，不代表 TV App 重進故障，也不是 Android 9 或海信測試。[519 B 唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50910706097/artifacts/17486326726)（538 B JSON，已核 run、提交、實裝與日誌一致），試簽已清，未上傳 APK 或畫面。 ✅ [#50987255331](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50987255331)（`7f926b4f`，2026-12-22 06:22:53 UTC）公開 Launcher 入口重建同任務 **3／3**：正常 Home 背景保留狀態，回收已停止程序後，從 App 公開入口返回同任務、新 PID、首頁重新聚焦且無殘留播放。Android 11 ARM64 轉譯；不等同 Apps／Overview 圖示操作或舊版升級。詳見下方獨立記錄。 |
| A04 | ⬜ | 首頁導覽與遙控 | 測首頁分頁、收藏、歷史、滾動後焦點、返回鍵、長按、數字鍵、全螢幕與彈窗焦點恢復。 `e4a7f27c` [#50562226532](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50562226532) 真 Android 11 ARM64 轉譯，正式子項 **0／4**：已真播兩段合成片（完整新媒體、各自標題與位置前進、普通返回後兩次確認 MediaSession／播放服務釋放），且同一首頁讀到兩張新歷史；一次 Down 後沒有觀測到測具要求的歷史卡焦點（`A04_HOME_HIST_CARD_FOCUS`）。因此未送長按 OK，沒有做成取消刪除或返回頂列，不能判作歷史功能故障。只輸出小型合成收據，未上傳 APK。 `3a216e3b` [#50566385996](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50566385996) 同一子案 **0／4**：Android 11 ARM64 轉譯已裝入本輪試簽 593（`28cd836a…987d`），兩片已按原正常路徑播放與退出。由固定拒絕碼 `A04_HOME_HIST_LAYOUT_UNWITNESSED` 的判句可定位：畫面讀到兩張指定歷史卡、頂列已收，已移焦到歷史卡；尚未核對移焦前後的版面，沒有送長按 OK，取消與回頂未測，不能判為產品故障。試簽工作目錄清除，僅上傳 520 B 合成回執。 `8d26d018` [#50598021895](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50598021895) Android 11 ARM64 轉譯，試簽 593（`f61dbfe8…b545`）已驗裝；兩支合成影片完整收到、各自實播，普通返回後驗播放釋放。之後首頁同窗／讀取守門未證（`A04_HOME_WINDOW_CHANGED`），歷史操作 **0／4**；原因可能是讀取或所有者不符，未有實際視窗座標，不能說一定換窗或功能故障。長按、取消與回頂均未獲證（四階段在完整收尾後才發布）；試簽工作區清除，只保留 518 B 合成工件。 `64b665c3` [#50602262283](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50602262283) Android 11 ARM64 轉譯。 試簽 593（d3c4e2f7…e737）雜湊核裝。 普通進入兩支合成點播，兩支均以新完整資料、同集時鐘與退出釋放建立首頁資料。 首頁 **0／4**（A04_HOME_LONG_OK_NOT_ACKNOWLEDGED）。 實際送出普通方向下，已越過同窗歷史卡的焦點門檻；長按助手未回有效確認，仍不能確定長鍵有沒有送出或進入編輯。取消與回頂未驗。 不據此判定產品故障。 試簽工作區清除成功。 只有一份 519 B 合成工件，未上傳 APK。  `c484524e` [#50646132427](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50646132427) Android 11 ARM64 轉譯；原 Guava 由 checkout 命中、122 項前置全過，試簽及實裝 `19cad573…35a8` 一致。兩支合成片實播、釋放及首頁移焦均證；一次 OK 按下已送出，持有期間無法確認同一視窗、卡片或焦點，已取消釋放（`HOLD_OWNER_NOT_WITNESSED`）。沒有證據表明進入刪除模式，也未證取消後歷史保留或返回頂列，正式子項仍 **0／4**，不判作產品故障。測試包及暫存清除；唯一 518 B 合成工件，沒有上傳 APK。 `ed656ce9` [#50654266148](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50654266148) ✅ Android 11 ARM64 轉譯歷史卡子項 **4／4**：兩支合成影片實播並正常退出釋放；按 Down 聚焦真歷史卡，長按 OK 普通進入可見刪除模式；Back 取消後兩張卡仍在，再 Back 確認返回頂列。實際回報 `EDITING_AND_RELEASE`，沒有動用取消釋放後備讀取。試簽與實裝 SHA 一致（`9cfa8eaa…1fed`），清除本輪暫存，唯一 [606 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50654266148/artifacts/17377079755)，未上傳 APK。其他首頁導覽／數字鍵／彈窗焦點未含，不升 A04 整列。 [`cd5e9d98`／#50815664591](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50815664591)（2026-12-21 14:07:57 UTC）單筆合成歷史移除與冷啟留存 **未執行 Android**。固定依賴、TV 全原始碼型別檢查及雙 ABI 未簽 APK 組裝已過；一次性試簽前的歷史遙控助手報 `A04_HELD_HELPER_BUILD_UNAVAILABLE`，Android 準備和正式測項均略過。以同提交精確助手檔在主機可重現首個 `A04_HELD_SOURCE_TREE`：舊鎖和現行 `WholeProof` 不同，於編譯前停止。不判歷史刪除、冷啟或 App 故障；舊長按取消 4／4 保留。清除組裝工作區，只上傳 [460 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50815664591/artifacts/17445746428)，已核 ZIP、單一 429 B JSON、run/attempt/commit 和 `NOT_RUN`；沒有 APK 或圖像。正式總表維持 32／6／31。 [`75179164`／#50819428655](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50819428655)（2026-12-21 14:38:08 UTC）單筆合成歷史／冷啟子項 **0／2**。刷新精確助手封裝鎖後，Hosted 真通過原封裝與一次性試簽阻塞；Android 11 API 30 ARM64 轉譯已開機，當輪試簽及實裝 593（`3771c9fd…dba0`）吻合。兩支合成影片各自正常播放並釋放；正常遙控長按進入編輯模式並回 `EDITING_AND_RELEASE`。下一個正式證據前只收到 `A04_BATCH_PROOF_REFUSED`；實際短按有沒有送達、是否只移除目標卡、保留另一張及冷啟讀回皆未證，不能判產品漏刪或保存有故障。清除組裝／試簽工作區；唯一 [524 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50819428655/artifacts/17446459190) 已驗 ZIP 雜湊、單一 542 B JSON、同次 run／attempt／commit、實裝 SHA 與 0 個正式證據，沒有 APK 或圖像。舊取消編輯 4／4 維持，正式總表不變。 [`ece0f6c3`／#51009476595](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51009476595)（2026-12-22 08:43:28 UTC）真 Android 11 API30 ARM64 轉譯；同次試簽與實裝 593 `60e8821e…397f`。兩支合成片實播與釋放，普通短按 OK 後確定只移除聚焦的合成歷史卡，另一張在退出編輯後仍留在原程序。尚未讀到新程序／冷啟存留；v83 僅於完整旅程後發布正式證據，因此 [524 B 唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51009476595/artifacts/17527667039) 仍是 **0／2**（已核 ZIP、單一 542 B JSON `3a8e3004…eaae`、同次及實裝 SHA），不改 32／6／31（69）。試簽清除，無 APK 或畫面上傳。精確本機對照另證：舊測具將 `pidof` 正常退出 1 且無輸出誤當指令失敗；只修測具並保留相異新 PID 和冷啟讀回門檻。上輪固定錯碼未記下實際退出碼，不把差異當成已證 Android 根因。 ✅ [`884f9e22`／#51015135708](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51015135708)（2026-12-22 09:12:48 UTC，job `157500922616`，attempt 1）Android 11 API30 x86_64/KVM ARM64 轉譯**單筆歷史刪除與冷啟 2／2**：試簽與實裝 593 `b4a515d1b77794ba0f9bdd2d6a77f4f0cbf22973f18b5ed603f0aa20685a4246` 一致。由正常遙控短按 OK 只刪選中的合成歷史卡；退出編輯後另一張仍在。確認原程序退出，由 App 普通入口啟動不同 PID，讀回同一首頁只留原另一張；沒有清除資料。正常清理試簽目錄，唯一 [571 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51015135708/artifacts/17530257663) ZIP SHA-256 `849214c992abc1a1f03f4636bb65fe3005ff366fc01aa912e9d7f34568de42aa`，單一 666 B v83 JSON SHA-256 `df6270a524ff2df0e836e2efb736fae949e668c04cd4f3c2ef8e3a18d58753d6`；已核 run、attempt、提交、同 APK 與兩項 Android 日誌。沒有 APK、影像、聲音或真來源上傳；不重算長按取消、不將 A04 其他項列通過，Android 9／海信均未驗。 |
| A05 | ⬜ | 個人設定檔與站點配置 | 新增、編輯、切換、刪除、備份還原；舊帳本、舊頁面或延遲回覆不可污染新設定檔。 `#50304419295` 停在來源欄的空白判定，未開始站點保存、備份／還原。 `#50309333948` 已上機重跑，與彈幕共用遙控測具回報 `STORAGE_FOCUS_CYCLE`；尚未證實權限處理、寫入或備份。 `#50317050345` 再上機已進到來源編輯，兩次讀回沒有一致證據，未驗保存或備份。 `#50321890239` 已從檔案選擇回到同一來源、取消不改值；兩站冷啟、備份及還原尚未驗到。 `#50328427947` 已走到第一站冷開後的驗證；沒同時看到新站回應和首頁卡片，不算冷開或備份／還原通過。 `#50334459638` 第一站新程序確有新的首頁 HTTP 完整回應；沒有驗到首頁卡片，後續站點、備份、還原未開始。 `#50342167985` 3/5：兩個合成站點各用新程序冷啟並核到新站點與內容；成功建立並核對備份。285 秒測試窗用完，正常／損壞備份的還原未驗；系統授權已正常撤銷。 ✅ `#50350139634` 合成備份子項 5/5：兩站冷啟、有效備份建立與核對、正常還原後冷啟到原站、損壞備份不改已恢復結果；正常授權已撤銷。新增、編輯與刪除站點的其他組合仍未全測。 [`7d21d16b`／#50839595596](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50839595596)（2026-12-21 16:14:44 UTC）單筆來源歷史刪除及冷啟讀回子項 **0／3**。Android 11 API 30 ARM64 轉譯實際開機，試簽與實裝 593（`bafc44e1…5be3`）吻合；從已核首頁設定卡送一次普通 OK，未通過 `A05_STOCK_SETTINGS`。同提交測具沿用搜尋視窗白名單，只接受 Home／Search／Collect／Video，不能辨認 SettingActivity；即使設定已開，這輪也過不了首個關卡，不能判產品故障。未輸入三個來源、未送刪除或冷啟操作。原備份還原 5／5 不變。清理本輪工作區後僅上傳 [518 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50839595596/artifacts/17456540773)；已驗 ZIP 雜湊、單一 536 B JSON、run／attempt／commit／實裝 SHA 與 0 個正式證據；無 APK 或畫面。 ✅ [`d882d0c3`／#50844742269](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50844742269)（2026-12-21 16:40:23 UTC）單筆來源歷史移除與冷啟子項 **3／3**。Android 11 API 30 ARM64 轉譯；同輪一次性試簽與實裝 593（`1ef18905…faa0`）一致。修正 A05 測具專屬的 Home／SettingActivity 擁有權辨認，不改 App。普通遙控依序新增及切換三個合成點播來源，逐站核對完整新配置／目錄與首頁標題；在正常歷史視窗只刪非使用中的 B，保留 C 與原使用中的 A，換新 PID 後仍從原 A 取得新的完整目錄，重開歷史只有 C，正常返回並清理。唯一 [564 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50844742269/artifacts/17457907208) 已核 ZIP、單一 670 B JSON、run／attempt／commit／實裝 SHA 與三個實際標記；無 APK 或圖像。原合成備份還原 5／5 維持；仍未驗既有來源就地編輯、其他延遲回覆組合、Android 9 或海信，未將整列改成通過。 [`c33d1e28`／#50857663141](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50857663141)（2026-12-21 17:41:45 UTC，job `156970785418`，attempt 1）另驗既有點播來源就地編輯後的冷啟保留，**1／3**：Android 11 API 30／KVM x86_64 ARM64 轉譯已真開機，核同輪 593 一次性試簽及裝機 SHA-256 `84d7eee85085d16471317238df04a693d38dde74270ecb271ced20402d8b7b8b`。按正常 TV 設定保存合成來源 A 並取得目錄；長按後的 Edit 對話框未獲合格測具回傳（`A05_EDIT_OWNED_HOLD_NOT_PROVEN`），沒有提交變更來源，未跑同 PID 錯誤或冷啟讀回。不能據此判產品修改失效。唯一產品改動僅 Leanback 的 `ConfigDialog` 保留未確認取回之前的既存來源，本機精確 JVM 19／19、SQLite 3／3，不充 Android。試包／本輪簽章暫存已清；[唯一 542 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50857663141/artifacts/17464016575) ZIP SHA-256 `1b5609bee041bbe17075e90f6e7e4671c6133a1026db4252d7bb758c3e15216b`，內 589 B 單一 v87 JSON 已核 run／attempt／提交／apk／日誌及 `INCOMPLETE`。無 APK、圖像或私有輸入上傳；此前刪除與備份結果不變，總表仍為 32／6／31（69）。 [`62fb58e5`／#50928833902](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50928833902)（2026-12-21 23:49:09 UTC）一般編輯已存在的點播來源 **未執行**：Hosted 在鎖定編譯依賴前置遇官方 Maven 的 `jakarta.activation-api-1.2.1.jar` HTTP 429，未提供 Retry-After，按守門停止。沒有組包、裝入 APK 或開啟 Android；冷視窗、錯誤提示與重啟保留原來源不計為實測，既有 Android 1／3 不變。清理與[唯一 459 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50928833902/artifacts/17490849462)已驗：單一 427 B v87 JSON，`RUNNER_READY／NOT_RUN／PRIOR_STEP_FAILED`，同 run、attempt、提交、零裝機與零階段；沒有 APK、畫面或聲音。正式分母不變。 [`efea16b8`／#50931208795](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50931208795)（2026-12-22 00:21:11 UTC）普通修改已存在點播來源子案 **1／3**：從 Eclipse 原版存檔取到與兩鎖逐位元相同的 Jakarta 1.2.1，兩個 Hosted 編譯入口均命中；Android 11 API30 ARM64 轉譯真開機，已驗裝同輪 `309745a4…6112`。原來源 A 的儲存已證；修改入口取得長按前的可操作視窗或焦點未證（`A05_EDIT_HELD_PRECHECK_UNWITNESSED`），exact 程式在長按 Down 之前停止。未進入修改表單，錯誤提示及冷啟動保留 A 皆未驗，不判產品故障或實體電視相容。清理完成，唯一 [548 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50931208795/artifacts/17495450531) 含 589 B v87 JSON，已核對同 run、attempt、提交、實裝 SHA、真步驟；沒有 APK／聲音／畫面。整列分數不變。 [#51132832537](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51132832537) 真 Android 11 **1／3**：原合成來源 A 保存成功，長按之前的 VOD 設定列／來源文字識別未證，沒有送長按。錯誤提示及冷啟回到 A 未驗；兩種延遲來源寫入修正已有本機 JVM、SQLite 與 localhost 正反對照，和這項裝置證據分開。 [#51140491142](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51140491142) 完成度仍 **1／3**；新增真實取證：通過來源列門檻、單次長按 Down 和取消式 Up 得系統注入回覆，但未證合格的同來源編輯視窗，未提交錯誤來源或驗到冷重開，不能判 App 無法編輯。 ✅ [`3b7ea733`／#51174337474](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51174337474)（2026-12-22 21:44:24 UTC，job `158052096694`，attempt 1）既有點播來源就地編輯回滾 **3／3**。Android 11 API 30／KVM x86_64 ARM64 轉譯；同輪試簽及實裝 593 `274214350ff19db57fd70595a7f6bae24ec8a8c13e9b83d1058ce5dd15f6ab98` 一致。正常備妥來源 A；由正常遙控的編輯表單明確提交無效合成來源，確認本次錯誤回應及同 App／PID 的錯誤提示入列（不宣稱畫面像素）；普通返回後冷啟不同 PID，重新完整取得原來源 A，而非錯誤來源。清除同輪測試包及試簽暫存，唯一 [568 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51174337474/artifacts/17598590772) ZIP SHA-256 `0541302a977b1813ec0a691456fc03490022120e8673416f0841b1ce52e1f99f`，660 B v87 JSON SHA-256 `1dd027b2b9df61e574e980cac481624680224934fcd4def6f4462d4616d60f02`，已核實行、實裝與三個階段。沒有上傳 APK、畫面或來源，不宣稱其他備份／權限、Android 9 或海信實機；正式總表 32／6／31 不變。 同址且不同類型的正常 Depot 歷史已補 TV-only 清理範圍：點播只清點播父列，直播、桌布保留。原／新真 SQLite及現有 16 JVM 時序／14 SQLite 項／10 真 localhost 點播情境驗過，非 Android 備份／還原證據。此前正常來源編輯 3／3 不重測、不重計。 [`b95f3749`／#51234272903](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51234272903)（2026-12-23 03:26:13 UTC；job `158254886399`，attempt 1）**合法來源就地改成 B、暖啟及冷啟子案 1／3**。Android 11 API 30／x86_64 KVM＋ARM64 轉譯；03:24:44 真開機，03:24:54 本輪試簽與實裝 593 SHA-256 `fa5f65fb3c1be15d3edb082b3135c744bf6cf05bad30d90cde4cc7944055018b` 相符。03:25:59 原合成來源 A 經普通遙控設定與新完整目錄保存通過。已執行既有長按測具的放鍵後守門，但讀不到合法、同擁有者的編輯視窗（`A05_EDIT_HELD_EDIT_POST_RELEASE_WINDOW_UNWITNESSED`），**沒有輸入或提交 B**，B 的暖啟、冷啟皆未執行；不能判合法來源保存失敗。既有無效編輯回滾 3／3、刪除及備份實測保留，這輪未改產品與試簽准入。清理、回執及上傳成功；唯一 [536 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51234272903/artifacts/17620964856) ZIP SHA-256 `1d1fca3a4b5a68f7b3333caa94879e323e14d67baf6246dc5f38dccb1bfc7d3c`、單一 589 B v109 JSON `c0e5e10e6bb3302c1588ab1c68fbf32502cd84a146e29261da4ddf32a5db01b8` 核實同輪／實裝 SHA 與一個階段，`ANDROID_READY／INCOMPLETE／INCOMPLETE_BATCH`。無 APK、畫面或真來源上傳；正式總表不變，未驗 Android 9 或海信。 |
| A06 | ⬜ | 一般與進階設定 | 語言、版面、顯示名稱、輸出內容、解碼、預載效果、彈幕、網路和快取；驗重啟後保存及重設。 `#50422689623` 無痕與卡片大小子項 0／4：普通遙控焦點前進未證，不是持久化故障。`42238fa9` [#50429429134](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50429429134) Android 11 ARM64 子項 4／4：普通遙控讀到乾淨預設，變更後同程序重開及冷啟都保留兩項設定；還原後再次冷啟，兩項都維持原值。其餘一般與進階設定仍待逐項驗收。 [#50745913227](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50745913227)（`8036d44a`）真 Android 11 ARM64 轉譯，清快取子項 **0/3**：已由正常直播入口完整取得合成節目表、核對節目列及播放位置前進，並正常退出；重進設定後停在遙控測具 `A06_CACHE_FOCUS_NOT_ADJACENT`，沒有按清除，後續保留來源並重新取節目表未驗。現有實機結果不能判清快取故障。試簽暫存清除，唯一 [521 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50745913227/artifacts/17415553653)。 ✅ [#50749744822](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50749744822)（`340a5304`）**清快取子項 3/3**：Android 11 ARM64 轉譯，核對同輪試簽與實裝 593（`49b5faf8…913e`）。正常直播先讀到合成舊節目表並實播、正常返回；設定原顯示非零快取，按一次普通遙控清除後讀到空，重開設定仍是同一來源。再次進同一台，收到新的完整節目表、看到新節目列、播放位置前進；普通 Back 後兩次確認播放工作階段及服務已釋放。只改測具對照真 TV 橫排焦點，不改 App 或依賴。暫存與試簽清除，唯一 [561 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50749744822/artifacts/17417455628)，沒有上傳 APK 或畫面；不代表整列其他設定、Android 9 或海信皆通過。 [`1a34bf3f`／#50954318016](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50954318016)（2026-12-22 02:54:06 UTC）**普通 User-Agent 編輯 4／4**：Android 11 API30 ARM64 轉譯真開機，同次試簽與實裝 593（`6e9599cf…8f4c`）。普通 TV 設定先輸入自製值並按取消，重開證實未寫入；再明確保存並回讀；正常回首頁後確認舊 PID 退出、從 Launcher 冷啟新 PID，讀到原值；最後清除並重開欄位確認為空。只驗普通設定，不涉及手機／QR 輸入、Android 媒體請求的 User-Agent 標頭、Android 9 或海信。已清理試簽暫存；[唯一 547 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50954318016/artifacts/17503419998) 的 ZIP SHA-256 `579a9dcaf7cb0ac38b0e84754ae32d7352ee0946bd89758ee0660f7629a02d01`、單一 628 B v94 JSON、run／attempt／提交／實裝 SHA 及四階段均已核。既有 v43 無痕／卡片大小與清快取不重算；A06 整列未齊，正式總表 32／6／31（69）不變。 ✅ [`30b57473`／#50963475196](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50963475196)（2026-12-22 03:52:35 UTC，job `157331345652`，attempt 1）User-Agent 的**實際媒體請求 3／3**：Android 11 API 30 ARM64 轉譯真開機，同次一次性試簽與實裝 SHA-256 `7a720bd5d17b024beae9053b014f86d83e6ebf9cb792bf065d0851e1fa30b91c`。在 TV 設定確認合成值後，普通 VIEW 的本機合成影片 HTTP 請求收到此值；第二支影片的指定值優先且不改設定；明確清除設定後第三支影片送出 App 預設值。三段各以完整新回應、同窗同工作階段兩筆播放位置、普通 Back 及兩次無 MediaSession／PlaybackService 認定；原回讀子案 4／4 不重計。清理完成；唯一 [545 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50963475196/artifacts/17508048836)，ZIP SHA-256 `8e2f264a177b0985fd5a4c633e69cc647c699e9ba46731e3a30ca31511e50360`、單一 629 B v95 JSON SHA-256 `604cc35aa3e7710edf96c63d9d341fe27007241c60ac3be7f15d0068ff14e274` 已核對同次、裝機與三個實際標記。沒有 APK、影像、音訊或真實來源上傳；不代表代理、跨裝置、真實片源、實際聲畫或 Android 9／海信皆通過，整列分數不變。 [`15f3025f`／#50979872408](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50979872408) 實際無痕觀看歷史 **3／3**，有兩次真正冷啟動；與設定切換本身、User-Agent、清快取子項分開，不升整列。 [#50999825092](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50999825092)（`b277a65b`）普通設定的自訂桌布子項 **0／3**：真 Android 11 ARM64 轉譯已驗裝；首個一般確認後的保存時鐘／擁有者複合證據未成立，未以完整 HTTP 或動畫畫面證實保存，後續錯檔保留原動畫／有效新圖未驗。不是已證產品修復失敗，整列分數不變。 [#51003249748](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51003249748)（`e27dfe50`）換用可分因的確認判據後，真 Android 11 **仍 0／3**，但已越過正常確認、同次首張合成 GIF 的完整 HTTP 回應及普通 Back 返回自家首頁；停在畫面擷取時間門檻，仍沒有原動畫成對畫面，也未試錯檔或合法換圖。不是已見畫面故障，不增加整列。 [#51145819637](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51145819637) 兩張相同合成卡片的尺寸實際變化子項 **0／4**：開機、實裝、正常新增合成來源和新目錄回應均跨過；第一組取證停在 `A06_LAYOUT_DISPLAY_CONTEXT`，未提交尺寸變更或做冷啟驗證，不能判產品尺寸功能壞。 [`0c2c12a7`／#51152040810](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51152040810)（2026-12-22 20:06:16 UTC，job `157974832442`，attempt 1）同兩張合成卡片的真實尺寸子項 **0／4**。Android 11 API 30／KVM x86_64 ARM64 轉譯真開機，同輪一次性試簽與實裝 `7d2970a62b94826518daaacbc1ea4d30556ca461c4c0d782077b6621265b4047` 相符。真合成來源回應已成立；改用正常唯讀 WindowManager 後讀到原 Home 視窗與 PID，`wm` 和 WindowManager 的面板基底、密度一致，但當前邏輯畫幅沒有滿足測具的座標守門（`A06_LAYOUT_WMS_INCOMPATIBLE_COORDINATES`）。日誌未保留具體座標，不能確定是哪個尺寸、方向或畫幅配對被拒，不能據此判產品卡片異常。尚未完成第一組卡片幾何、未提交尺寸變更或執行冷啟復原。試簽區已清理；只上傳 [532 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51152040810/artifacts/17587223936) ZIP SHA-256 `cfe2f2e298c05eb153c26d077d46e7198c060257fd21e8a24ee735eb9f18bbc3`，單一 543 B v102 JSON SHA-256 `baf00f1f549466ff528bfcecca27dc5532e80c9c337c7f337152b5d4142b041d` 核對執行身分與零階段；未上傳 APK 或畫面。之前設定值持久化的證據保留，本子項不重算，正式總表 32／6／31 不變。 [`59490e39`／#51161641717](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51161641717)（2026-12-22 20:48:40 UTC，job `158008185302`，attempt 1）同兩張合成卡片實際尺寸 **0／4**。Android 11 API 30／KVM x86_64 ARM64 轉譯實開，該輪專用測試面板的計畫及系統實際讀回均是 `1080×1920／320 dpi`（面板原生軸），在裝機前核對；同輪一次性試簽與實裝 `d627b0d4ef79c4268e6e3b62481397dc25457efe8f647a90fcbb877d12d4140e` 相符。初次幾何取樣已跨過前輪的座標守門，以及同 Home 視窗、來源及取樣前後相同顯示的查驗；但不能在所讀畫面各識別一個指定的合成卡片標籤（`A06_CARD_LABEL`），未證初始卡片尺寸、未變更設定或冷啟還原，不判產品卡片功能故障。試簽區已清，唯一 [530 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51161641717/artifacts/17590759363) ZIP SHA-256 `19b7387ac869e95b8d6deb74612dad8b72cdd2996b548bf5e654ce1ff77437dd`、單一 543 B v102 JSON SHA-256 `88bc4070e9a1831931cd47a3e94cac6823776ee74746329b9568ed64d9604ce9`、執行身分、裝機 SHA 與 0 階段皆已核。無 APK 或畫面，原設定值保存已過子項及正式 32／6／31 表不變。 ✅ [`0806daba`／#51168395910](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51168395910)（2026-12-22 21:17:41 UTC，job `158031621795`，attempt 1）同兩張卡片實際尺寸 **1／4**。本輪只為合成 Type-1 清單供應兩張有效圖片；本機照正式 Java 分支確認，空圖片的舊清單會補查詳情並收到空回覆，新清單保有兩張卡。Android 11 API 30／KVM x86_64 ARM64 轉譯；實際面板 `1080×1920／320 dpi`（原生軸）、試簽與安裝 `17585070b5daed8e0f941db27296213583264ada40025bb5d7d04e908856eec2` 已核。21:16:50 已驗兩張原始 Large 卡的真尺寸；普通遙控改 Extra 且設定值讀回後，返回同來源首頁的卡片標籤未取得合格證據（`A06_CARD_LABEL`），未證 Extra 幾何、跟隨冷啟或最後還原。不能判產品尺寸故障。清理同次試簽工作區；唯一 [549 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51168395910/artifacts/17593984166)，ZIP SHA-256 `f6c09648aaeee7995ddd8fb501d2647ffd88be542900c326ef06e8982c4115dc`、605 B v102 JSON SHA-256 `bf45282b9d088b79834f71283a720c0b5c72b8dd0d09129a918cfffd29082365`，已核對 run／attempt／提交／實裝 SHA 與一項證據。沒有 APK、畫面或來源資料上傳；正式表 32／6／31 不變。 `4f81a614` [#51179480401](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51179480401)（2026-12-22 22:15:39 UTC）**同兩張推薦卡片實尺寸 1／4**：Android 11 API30 ARM64 轉譯，讀回 1080×1920／320、核同輪實裝 SHA `75adfa89…ad9c`。只證原 Large 兩卡尺寸；暖態 Extra 缺標籤 `A06_CARD_LABEL`，本輪 Android 未見合格的取證捲動或兩卡新尺寸。冷啟 Extra、還原 Large 後再冷啟均未跑。不能判產品未保存或未縮放；不原樣重跑，不增加正式列分。試簽與 APK 暫存已清，唯一 [548 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51179480401/artifacts/17598534893)（v102，605 B 單檔 JSON）；未上傳 APK 或畫面。 **換卡片大小暫時無法重新連線的產品修正（本機）**：正常 SIZE 從設定返回時，舊版會清除已有的推薦並重抓目錄；真本機 HTTP 503 可重現原卡消失。TV 現只重排同一設定檔、同站、仍已成功載入的非空推薦，不覆蓋獨立刷新。換來源、無有效結果、一般刷新、歷史重排和冷啟維持原路；同 ID 的過期卡仍拒絕。精確 Java＋真 localhost、Android UI 倍身由原 13／20 到修正 20／20。這不能證明早前 `A06_CARD_LABEL` 的 Android 首阻；四個 Android 實尺寸階段尚待獨立驗證。 [`d00e879b`／#51197044447](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51197044447)（2026-12-22 23:40:23 UTC，job `158130321188`，attempt 1）**暖態不重抓與冷啟實尺寸子項 0／4**。Android 11 API30／KVM x86_64＋ARM64 轉譯真開機，同輪試簽與實裝 593 SHA-256 `41b4310faf6cc3df9c19c8ef244b86d38b15bf243d7399f3741a9ee4d5e06443` 一致，實測面板原生軸 `1080×1920／320 dpi`。在原 Large 第一次正式階段前，兩次取樣未通過相隔 0.18–3.4 秒、同主程序／視窗／顯示及卡片幾何一致的組合門檻（`A06_LAYOUT_OWNED_STABILITY`）。未記實際是哪一分支，沒有發出改 Extra 的確認鍵，故暖態不重抓及冷啟後 Extra／還原 Large 均未驗，不能判產品修正失敗；既有原 Large 1／4 仍保留。試簽工作區清除，唯一 [531 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51197044447/artifacts/17606657221)，ZIP SHA-256 `770ebe4c5a2595e56551572ab77a843ec9cd93f518e940ad5630916238cab939` 已核對官方工件中繼資料；執行工作區恢復後，亦已驗 ZIP 內唯一 543 B v102 JSON（SHA-256 `f75cc5bccea9c8120c35d261a181eb4f3b501edd2d79e9289e894e640dd6587c`），確認同 run／attempt／提交／實裝 APK、`ANDROID_READY / INCOMPLETE / ASSERTION_NOT_MET` 及 0 階段。沒有上傳 APK、畫面或音訊，總表仍 32／6／31。 [`eb9fdd24`／#51227166642](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51227166642)（2026-12-23 02:38:54 UTC，job `158231300029`，attempt 1）**暖態 Extra 實尺寸候選仍 1／4**。Android 11 API 30／KVM x86_64＋ARM64 轉譯於 02:36:35 開機；實測原生面板 `1080×1920／320 dpi`，同輪試簽與實裝 SHA-256 `9ee6daff4a366c019bb2b9e0e59156e9ff41627269b8b209232e464189175f11` 一致。02:38:02 兩張原始 Large 實尺寸通過，回到暖態 Extra 首頁後仍不能認出所需卡片標籤（`A06_CARD_LABEL`）。只改測具：允許在兩次讀到原 App 同來源、確切非互動推薦與歷史標頭、無競爭控制時用正常方向鍵取證；本輪沒有新標頭路徑量到卡片的回報，也沒有驗到暖態 Extra 尺寸、隨後冷重開或還原。不能判定卡片未縮放、畫面一定剪裁或設定保存故障；不原樣再排。清理與工件上傳步驟完成。唯一 [548 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51227166642/artifacts/17620301498)，ZIP SHA-256 `d69e4f93c2a8c1ccd958ef096074ba86ee3cb65ba10e0846c7b3b6db96bb0393`，單一 605 B v102 JSON `d1029abfafdbeaf4eeccc72db25737160d6623490fe69b5c09b7b34721af4581`，同次／提交／實裝 SHA 與 1 階段已獨立核。無 APK、畫面／聲音或真實來源外傳；正式表 32／6／31（69）不變。 [`fcfb8ad8`／#51245592195](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51245592195)（2026-12-23 04:36:58 UTC，job `158292282812`）Android 11 API30／x86_64＋ARM64 轉譯，實裝 `12251ae1…cfe4`、實體顯示回讀 1080×1920／320 dpi；由正常首頁進入點播分類的尺寸子項 **0／4**。依精確守門次序，已進同程序的分類視窗並收到本次新完整分類回應；首次量測段因 `A06_LAYOUT_WMS_LAYOUT_NOT_SETTLED` 未能取得要求的穩定視窗讀值。固定碼不能分辨真正在排版、欄位缺失或哪一筆讀值被拒；真尺寸、暖機 Extra、冷啟及還原都未證，不判產品故障，不重做或推翻首頁原 Large 證據。工作區已清，唯一 [523 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51245592195/artifacts/17626922911) SHA-256 `9f17db3d7d6003a09c1edebb202e3251c791962df507420c014f0015b2745a26`，單一 537 B v111 JSON `6b963b726661b9a298f4aa2491a39d15084f248b186d0391165ac77e5c926162`，已核同 run／attempt／提交／實裝與 0 項正式子證據。無 APK、真來源或影像上傳；32／6／31 不變。 [`8d82c128`／#51252160645](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51252160645)（2026-12-23 05:22:33 UTC，job `158313903408`，attempt 1）Android 11 API30 x86_64/KVM、ARM64 轉譯，1080×1920／320dpi；同次試簽與實裝 593 的 SHA-256 `531bcd4e…a8cb` 一致。 分類卡尺寸四階段 **0／4**：第一個版面驗證報 `A06_CATEGORY_SIZE_WMS_PENDING_UNWITNESSED`，核到待排版狀態，未確認版面已穩定。固定碼不區分剩餘時間不足、一直待排版或取樣間再次待排版，不判產品尺寸保存故障。四階段未獲證，Android 9 及實體 TV 未驗。 試簽工作區已清，只上傳 [522 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51252160645/artifacts/17630821162) ZIP `9dd6ffc8…e35d`，單一 537 B v111 JSON `86e685ba…6666` 已核同 run／attempt／提交／實裝 SHA 與 0 筆正式證據；無 APK 或畫面。正式總表仍 32／6／31。 |
| A07 | ⬜ | 檔案管理、儲存權限與本機媒體 | 本機真 TV 對話框重現延後的舊選檔回覆覆蓋新選取／取消，並修正為只接受本次選取及目前視圖：完整類別 3/6→6/6，原設定編輯回歸 21/21。尚未驗 Android 的權限拒絕／授權／撤銷、外接儲存、本機播放、損壞檔案及掛載中斷。 `#50304419295` 在空白來源欄判據停住，尚未開啟 Android 權限頁，也未實際選檔。[Android 11 系統程式](https://android.googlesource.com/platform/frameworks/base/+/refs/tags/android-11.0.0_r1/core/java/android/widget/TextView.java) 可將空白欄的提示送為輔助功能文字；已新增核對提示狀態的本機測項，仍待上機。 `#50309333948` 未驗成權限拒絕、授權、撤銷或備份，第一個可確認的卡點是共用遙控定位，原始視窗層級未上傳。 `#50317050345` 在來源編輯的讀回關卡停住，權限拒絕、授權、撤銷與備份皆未證。 `#50321890239` Android 11 系統設定實測依序拒絕保留原值、允許並選合成本機檔、取消第二次選擇保留原值；之後從正常畫面撤銷。USB、本機影音及掛載中斷未驗。 `#50328427947` 同三項及正常撤銷再驗到；外接裝置與本機影音仍未覆蓋。 `#50334459638` 再次以 Android 正常系統 UI 證拒絕不改值、允許選檔、取消保留值並撤銷；USB 等其他條件未驗。 ✅ [#50756318428](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50756318428)（`7323acf8`）本機媒體子項 **3/3**：Android 11 API 30 ARM64 轉譯；一次性試簽與實裝 593 SHA-256 `a8d17e39…01a6` 一致。由 TV 設定的直播來源內建檔案選單，用一般遙控選本機合成 M3U；清單唯一媒體為同目錄 `file://` H.264 MP4，非遠端影片。正常進同台，先後看到兩段已知畫面並與同一播放工作階段的前進時鐘配對；Back 回到原首頁，兩讀確認工作階段與播放服務已釋放，正常撤銷本機儲存授權並清除合成檔。只保留 [550 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50756318428/artifacts/17419334613)，沒有上傳 APK 或畫面。未驗直接從一般檔案管理器點 MP4、損壞檔、USB 或掛載中斷、Android 9 與海信；本列尚未整體通過。 [#50760172983](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50760172983)（`a837449f`）空白本機媒體／手動恢復子項 **0/3**：Android 11 ARM64 轉譯已開機，試簽及實裝 593（`18ce87c5…63cb`）吻合；只回報 `STORAGE_SURFACE_UNWITNESSED`，未留下能區分選檔、進播放器或返回的畫面證據，故未證空白 MP4 拒絕、另選正常檔的實播與正常釋放，不能判 App 發生故障。既有正常本機播放 3/3 保留、正式狀態不變。試簽工作區已清，只上傳 [523 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50760172983/artifacts/17420479085)，無 APK 或畫面。 [#50763695740](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50763695740)（`c0a24661`）分階段補驗 **1/3**：Android 11 ARM64 轉譯；本輪試簽與實裝 593（`89439e52…a708`）吻合。用內建檔案選單選含 0-byte MP4 的合成本機清單；進同一播放器後證明有正常錯誤畫面，等台名橫幅自然消失、普通 Back 回首頁並確認工作階段／服務停止。另選正常片時停在 `STORAGE_SOURCE_FILE_FOCUS_NO_PROGRESSION`，沒有證明成功選檔、手動恢復或旅程最後退出，不判為產品故障。保留正常本機片 3/3，USB／掛載中斷、Android 9 與海信未驗；簽包工作區清理、只上傳 [539 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50763695740/artifacts/17423500811)。 ✅ [#50769828056](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50769828056)（`e40ab728`，2026-12-21 09:51:18 UTC）剩餘本機恢復 **2/2**：Android 11 API 30 ARM64 轉譯，試簽與實裝 593（`7a608586…cfaa`）吻合。當輪重新確認 0-byte 的合成影片正常顯示錯誤並返回，僅作前置、不另計分。用原內建 FileActivity 的一般遙控焦點選擇另一本機合成清單，再進同台；正確的新 H.264 畫面與同一播放器的兩次前進時計成立。正常 Back 回原首頁、雙讀工作階段與服務都已釋放；從原 Android 設定撤銷存取，並清除本輪合成檔、助手及試簽包。這是手動恢復，不是自動回復；只保留 [541 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50769828056/artifacts/17426610147)，不含 APK 或畫面。正常播放、零位元拒絕及手動恢復的分項證據都已取得；USB、拔除或掛載中斷、其他壞檔、Android 9／海信未驗，不升整列。 [`d2d2db99`／#51230585065](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51230585065)（2026-12-23 03:01:43 UTC；job `158242677137`，attempt 1）**直接開啟本機合成 MP4：0／3**。Android 11 API 30／x86_64 KVM＋ARM64 轉譯於 03:01:01 開機，03:01:13 本輪一次性試簽與實裝 SHA-256 `789b5608a61542a0cad798e23e0641f1701037f737bf785bbb106619cd647b54` 相符，裝入後未預設授權檔案。此案以正常 `ACTION_VIEW` 入口驗本機影片，不是 Android 檔案管理器點擊，也沒有重驗既有本機 M3U。實機執行遇 `STORAGE_FOCUS_UNWITNESSED`，守門沒有取得足以證明播放的焦點與流程證據；不宣稱已進影片畫面、位置前進、普通退出釋放或確定播放錯誤，亦不猜是哪一層焦點。試簽及工作區清理完成，唯一 [521 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51230585065/artifacts/17622050383) ZIP SHA-256 `0b99e65d61c8685a8a5e3e5d919d73a50c7fa50e0d30045a6d17dc776b483f97`，單一 537 B v107 JSON `b5c24dbb881dd4f638fa9c9441cff5642b34ac32e2de4e6b5460c2f8cf24ab26` 已核對本輪身分／實裝、`ANDROID_READY／INCOMPLETE／INCOMPLETE_BATCH` 與零項通過。無 APK、畫面、音訊或使用者來源上傳。既有正常本機播放、拒絕空檔及手動恢復分項不變；USB、Android 9 與海信未驗。 [`2f343f2e`／#51241893003](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51241893003)（2026-12-23 04:15:40 UTC，job `158280085255`）既有 Android 11 API30 x86_64／ARM64 轉譯**先由正常檔案選單授權，再直接開本機 MP4：2／4**。正常系統授權、原選擇器 Back、原來源編輯取消且值不變已證；正常 `ACTION_VIEW` 之後驗到同裝 APK `124dddb5…10fd` 的自家 VideoActivity。未得兩份合格的畫面／前進讀值、正常 Back 及服務釋放；共用讀取回 `L04_IMPORT_UI_DUMP_HOST_TIMEOUT`，監測與撤權同用該讀取，因此不能斷定第一次是哪一步出錯，也未證可見撤權。不判影片或產品故障，不冒稱已實播或首用直接請權通過。試簽工作區已清。[唯一 575 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51241893003/artifacts/17626091991) SHA-256 `08a66417beb09bfea28b9c9d57612a1a5ec4cfba82fe67ebcda597c9e4f298b9`，單一 666 B v110 JSON `b1e695932db476d7efeacb813fdb6adb11497670266548521c0ce2d6068de31c` 已核同 run／attempt／commit／實裝、`ANDROID_READY / INCOMPLETE` 及 2 事實。沒有 APK、原始畫面或真來源上傳，正式總表不變。 ✅ [`f8c2398f`／#51256252458](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51256252458)（2026-12-23 05:50:15 UTC，job `158327278220`，attempt 1）Android 11 API30 x86_64/KVM、ARM64 轉譯，試簽 593 與實裝 APK SHA‑256 `e9837c24…2661` 一致。 本機合成 MP4 直接開啟 **2／2**：以正常權限及選檔取消建立環境、不重算舊項；同集同視窗／程序／MediaSession 兩次新的播放進度發布確實前進；正常 Back 回原首頁，兩次確認 MediaSession／播放服務已釋放，正常 Android 設定撤銷該次授權及清除合成檔、卸載試簽包。此證據不是像素、聲音、USB、Android 9 或海信實機。 唯一 [549 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51256252458/artifacts/17631349862) ZIP `4e06109f…444b`、單一 658 B v113 JSON `6d7090d5…0cc5` 已核同一次 run／提交／實裝雜湊及 2 筆正式 Android 證據；無影像或 APK 上傳。正式總表仍是 32／6／31（69）。 |
| A08 | ⬜ | 模組、擴充與入口限制 | 驗載入、停用、缺依賴及載入失敗不拖垮首頁；確認 TV 不自動開機或誤走上游更新。 |
| A09 | ✅ | 背景播放設定保存 | `43b49e4` ARM64 候選：切換、重新開啟後值仍在，再還原。未證明播放服務已釋放（X14）。 |
| A10 | ✅ | 輸出及預載設定入口 | `43b49e4` ARM64 候選：兩個畫面都能進入、返回；未驗實際輸出或預載。 |
| V01 | ✅ | 合成點播配置與首頁 | `43b49e4` ARM64 候選：匯入後首頁顯示片目，可進分類；冷啟動重新取得設定和首頁片目。 |
| V02 | ✅ | 片庫進階瀏覽 | `#50279453489` Android 11 ARM64：分頁 4／4，正常到第二頁與宣告空終頁，三次回到終頁均未再取多餘頁，Back 返回首頁。`a009d0af` [#50427233227](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50427233227) Android 11 ARM64：合法空清單仍顯示可選篩選，普通遙控選取、更新取回新卡、清除後恢復空清單、換到另一站後載入該站並正常退出，6／6。兩筆都是合成站點，不是同一 APK 或實體電視整輪驗收。 |
| V03 | ✅ | 合成片庫搜尋 | `43b49e4` ARM64 候選：精確搜尋找到指定片名，搜尋記錄可見。 |
| V04 | ⬜ | 點播完整路徑 | 從片庫開詳情、選線選集、解析、首畫面與聲音、換源、斷線重試；合成和真實來源分記。 |
| V05 | ✅ | 順播／倒播與第二集（ARMv7） | `#50166438545` Android 11 轉譯候選：由 TV 遙控進合成片庫、開詳情、切換及還原播放方向與集數順序。選第 2 集後才收到該集 MKV，新標題及同一播放工作階段的位置前進均驗到。`43b49e4` 另有早期成功證據。 |
| V06 | ✅ | 歷史、收藏與續播的持久性 | `#50192696766` 轉譯雙 ABI 真驗重開歷史續播；`#50228380794` 真驗同站收藏、重啟開詳情及刪除持久。`#50294629368` ARM64 跨站子項 4/4：同片名與同原始 ID 的兩站各自收藏，各經重啟仍可辨認；精確遙控開北站只載北站資料，移除北站後再重啟仍可開南站。原 `#50284370903` 點座標未開詳情保留在逐輪紀錄；跨設定檔未驗。 `#50436848249` 的跨設定檔驗收在固定依賴下載 HTTP 429 停止；未組包、未執行 Android，跨設定檔仍待驗。 `#50473781634` 同樣在前置停止，這次缺 Okio。`#50481708918` 已過建置並真跑 Android 11 ARM64；A 站合成影片起播、同集位置前進且返回原首頁，但未見退出釋放的完整證據，正式階段 0／6；A 的歷史讀回、B、跨設定檔收藏與回 A 續播仍待驗。 `#50490300825` 上機再確認 A 設定檔合成初播與回首頁。測具卡在 API30 媒體工作階段全域／使用者結構；同 App 的 PlaybackService 在公開讀取未列出，沒有證據顯示返回後時鐘繼續前進。仍 0／6，B 與後續續播未驗。 `#50492847083` Android 11 ARM64 跨設定檔 4／6：A 播點保存，B 真播放和獨立位置／歷史，兩設定檔收藏，A/B 的普通返回都已驗同 App 的釋放。回 A 遙控未證歷史卡焦點，沒有選卡，該次續播和最後正常退出仍未驗。 `#50495634255` 再現 4／6；這次明確在歷史卡遙控聚焦時量到列表可視範圍改變，未選卡，後兩階段仍待驗，不判產品續播失敗。 `#50498925823` Android 11 ARM64 再驗 6／6：A、B 正常實播和各自播點／歷史、兩設定檔的收藏、切回 A 後從唯一歷史卡正常單按續播到原播點、普通退出及返回收藏。補齊舊輪未驗的剩餘步驟，正式本列通過；Android 9／海信仍未驗。 |
| V07 | ✅ | 合成片目詳情與首集起播 | `43b49e4` ARM64 候選從詳情頁播放第一集；ARMv7 候選另驗首集播放、暫停。未確認實際解碼核心。 |
| V08 | ✅ | 增加收藏與觀看歷史 | `43b49e4` ARM64 候選：收藏後可在收藏頁找到新項目，回首頁可見新增歷史。 |
| V09 | ⬜ | 跨來源搜尋與詳情更新 | 取消、重試、快換片名時，封面、簡介、演員及分集不得串片。 `#50385090518` Android 11 ARM64 收到兩站搜尋回應，首幀 `V09_FIRST_FRAME` 未能辨識同窗雙卡，0/5。未跑延遲詳情／重開／快速換搜尋，未證來源串片。 `#50408931811` 3/5：雙站同名同 ID 卡、延遲詳情隔離與原站新回覆已證。`#50414719082` 只補尾段 0/2，測具的舊 B 回覆期限先到；快速換搜尋的晚送隔離與退出仍待驗。 `#50419291647` 接續補驗 2/2：由 TV 搜尋歷史正常選 C，刻意延遲的 B 晚回仍不會覆蓋 C，正常退出；合併前批可核本組合成流程，不代表所有取消／重試、封面／演員或真站都已驗全。 [`bbb69b77`／#50826740299](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50826740299)（2026-12-21 15:06:54 UTC）同詞重試子項 **2／4**：Android 11 API30 ARM64 轉譯確實開機，當輪試簽及實裝 SHA-256 `838a0ed7…3661` 一致。兩站第一次的完整空回應及無卡畫面通過；普通 Back 回編輯器後以同一字詞重新搜尋，兩站各有新完整回應，且同一新視窗可辨同名、同 ID、不同站標的兩張卡。South 詳情曾收到完整回應並取得欄位快照，但未通過合併的請求／畫面時序守門（`V09_RETRY_DETAIL_ORDER`），不計詳情綜合步驟。未驗簡介開關及正常 Back／首頁雙次釋放，不判產品故障；亦未核海報像素。試簽工作區清理完成，唯一 [552 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50826740299/artifacts/17450078131) 已回讀單一 614 B 合成 JSON、同輪／attempt／commit／實裝 SHA 及兩枚證據；無 APK、畫面或真來源上傳。 [`dd58346f`／#50833860813](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50833860813)（2026-12-21 15:47:59 UTC）詳情／首集／退出獨立尾段 **0／3**：Android 11 API30 ARM64 轉譯完成開機，試簽及實裝 SHA-256 `780c4e76…7db7` 一致。已讓正常詳情可請求既有 72 秒合成 H.264，不重做先前同詞空結果／重試；本次在 `V09_SNAPSHOT_ADB_TIMEOUT` 停止，日誌沒有標示是哪一層視窗，故未證詳情欄位及簡介、首集實際前進或普通 Back／播放釋放。不把取畫面逾時當播放器或產品故障，v84 的 2／4 不變。一次性試簽目錄已清理，唯一 [516 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50833860813/artifacts/17452354881) 已回讀單一 530 B 合成 JSON 並核對同輪／attempt／commit／實裝 SHA、零階段；無 APK、畫面或真來源上傳。 [`55571df5`／#50967234283](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50967234283)（2026-12-22 03:54:29 UTC，job `157343699484`，attempt 1）獨立詳情／首集／退出 **0／3**。Android 11 API 30／KVM x86_64 ARM64 轉譯已開機，同次一次性試簽及實裝 SHA-256 `46bf38a180d3ae3433bce61f4e4ccecc37fcc5c00a671fcb03f38621e804ed66` 相符。到本 App `VideoActivity` 後，Android 的 UI Automator 明確回報裝置端在限定時間內未取得畫面空閒（`V09_TAIL_VIDEO_XML_DEVICE_IDLE`），並非主機 ADB 計時截斷；未證詳情／簡介、首集位置前進或正常退出，不判 App 崩潰、播放故障或內容串片。原同詞重試 2／4 不變。試簽與工作區清理成功；唯一 [515 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50967234283/artifacts/17509353810)（ZIP SHA-256 `ab66cbe6763d41138d56ee1674f159258f5a618bddb4d4d56c8074905ed017f6`）已核單一 530 B v85 JSON `ANDROID_READY／INCOMPLETE／INCOMPLETE_BATCH`、同輪／attempt／提交／實裝 SHA、零階段。不含 APK、畫面或真來源；正式總表 32／6／31（69）不變。 [`e051a1f1`／#51157767775](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51157767775)（2026-12-22 20:24:33 UTC，job `157994711527`，attempt 1）獨立詳情／首集／退出 **0／3**。Android 11 API 30／KVM x86_64 ARM64 轉譯真開機；當輪試簽與實裝 SHA-256 `d47e927fc6521c9a4c13af7b4a852db15a19b7162ee2b8a23068af50715f54ac` 相同。20:24:17 UTC 確認 stock TV 已自動送出合成首集的正常 GET，但測具正在有界保留此媒體回應；20:24:29 UTC、未放出媒體資料前，自有 VideoActivity 的原 Android UI Automator 已回 `V09_TAIL_VIDEO_XML_DEVICE_IDLE`。可排除這一次必須先收到首集媒體、解碼或開始播放才會發生的解釋；不能判定是 App 哪個畫面更新、資料錯誤、播放器故障或是否串片。未證兩次詳情字段／簡介、實播或正常釋放，既有同詞重試 2／4 保留。試簽暫存清除，只上傳 [514 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51157767775/artifacts/17589723692) ZIP SHA-256 `f91cd85d0f842e0b2b82131a1e33a633495b3143e2f3c952148577b2c04fdeef`；內單一 530 B v85 JSON `322a5f36bfd893af31c3f39366de5f052d0e721df5eebb1c2346f2afc92afe83`、同 run／attempt／提交／實裝 SHA 與零個正式階段已核。無 APK、畫面、聲音或真實來源上傳，正式總表維持 32／6／31（69）。 ✅ [`2b1802d9`／#51223298005](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51223298005)（2026-12-23 02:18:18 UTC，job `158218371831`，attempt 1）**正確來源首集播放與退出 2／2**。Android 11 API 30／KVM x86_64＋ARM64 轉譯；02:16:27 開機，02:16:40 核對同輪試簽及實裝 SHA-256 `592d2167631f3c301d80b103196d49976812b58efb7140cee3ffed2966cdf214`。從正常首頁、搜尋與同名搜尋結果選定正確的合成來源，取得該來源新的詳情交易與首集完整媒體，02:18:13 以同集、同視窗、同播放器兩筆獨立時鐘觀測播放位置前進；02:18:18 普通 Back 經原搜尋及首頁入口，確認 MediaSession／播放服務釋放和卸載。這輪**不取 VideoActivity 的閒置 XML**，也不把媒體請求或時計當作實際畫面、聲音、詳情／簡介可見或完整跨來源回覆隔離。第 19、22–24 步成功，已清理試簽；唯一 [540 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51223298005/artifacts/17617038858) ZIP SHA-256 `418f215a20c223a2f1c126d1f3659bea876374f4c1943f1a36836a31a71ef704`，內 623 B v106 JSON `0eb2c90b6860a75705982a46888c286f092684bac527ae8a73837daf73d4a146` 已核執行身分、實裝及兩項真證據。無 APK、影像、音訊或真實來源上傳；原同詞重試與詳情未驗範圍保留，未改正式 32／6／31（69）。 [`c8eff6a9`／#51238039969](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51238039969)（2026-12-23 03:51:13 UTC，job `158267432586`）Android 11 API30 x86_64／ARM64 轉譯已開機並驗同輪實裝 `bb912f69…47ba`；詳情／簡介子項 **0／2**。選南站後，已完成詳情回應並命中合成首集的有限 404 路徑；測具只在第七個符合次序的首集 GET 時報 `V09_DETAIL_FINITE_REQUEST_BOUND`，沒有確證重試來自哪一層。未取得合格詳情欄位、簡介開關及正常退出證據，不判產品故障、不重算此前健康首集 2／2。唯一 [524 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51238039969/artifacts/17623598741) SHA-256 `7498f517a336c6fab7ca414bfa30449df8dc76a3f297afb855b69319d401846c`；本機驗同輪、attempt、提交與實裝 SHA 的單一 540 B v108 合成 JSON，`INCOMPLETE`、0 事實。試簽工作區已清理，未上傳 APK、畫面或私有來源；正式總表、Android 9 與海信狀態不變。 ✅ [`cf6312e8`／#51248962574](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51248962574)（2026-12-23 04:56:42 UTC，job `158303372196`，attempt 1）同名兩站中的**無可播集數條目，詳情／簡介／正常離開 2／2**。Android 11 API30 x86_64 KVM＋ARM64 轉譯，實裝本輪試驗包 `1ef4044b…9fcd`。普通搜尋選南站後，目錄只供詳情、不提供任何可播集數，仍在同窗核到片名／站名／演員／導演；正常開關對應簡介，再逐層 Back 到原首頁，兩次確認播放工作階段與服務不殘留，並正常清理。本輪沒有首集實播、畫面或聲響主張，不重計已過健康首集 2／2，也不改有限 404 舊情境 0／2。[唯一 546 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51248962574/artifacts/17627717984) SHA-256 `f44f7102dea4405b89627e7d8d0f16a05973312f3cd847fd2ab39585a0df8407`；單一 652 B v112 JSON SHA-256 `508c679044837aeb4f91d47525600bf58cfac334c746f119cecc9b30d01546d9`，本機已核 run／attempt／提交／APK、兩證據及 `VERIFIED_TV_ARM64_V09_METADATA_ONLY`。無原始圖像、APK 或真來源上傳；正式總表仍 32／6／31，Android 9 與海信未驗。 |
| V10 | ✅ | 分集重繪、續集與預載 | `#50259830341` ✅ 手動上／下一集 4/4；`#50275113976` ✅ 自然續集與終集停止 5/5：第 2 集播完自動進第 3 集，確認片名、新媒體、位置前進、末集停止及退出。當時尚缺手動標記及動態分集重繪。 主機用真 TV 遙控方法查到片頭／片尾的自動與關閉舊顯示相同；TV 分開顯示兩模式，保留手動秒數和原播放規則。27／27 Java 遙控／三語對照，Android 畫面待驗，不加分。 `#50501688759` ✅ Android 11 ARM64 自動片頭／片尾子項 3／3：從 12 秒片頭後實播，76 秒片在約 56 秒的片尾標記提早轉下一集並持續播放，普通 Back 已驗釋放。當時手動調整、重繪與單集循環仍待驗。 `#50504610001` Android 11 ARM64 手動子項 1／4：同一集全螢幕暫停已證，第一個片頭關閉操作停在測具 `OWNER_CHANGED`；沒有片頭／片尾設定讀回、同集復播或普通 Back 釋放證據。此碼不足以判定產品有故障。 `#50507511354` ✅ 下一集預載 5／5：第一集仍播放時已解析並完整取到第二集媒體，普通下一集接續同一播放程序且不重複解析，正常返回釋放；不等於第二集已經解碼。單集循環只證實 EXO 與預載關閉 1／4，尚未看到循環鍵讀回、同集回捲或普通 Back 釋放；測具失證不判產品故障。 `#50510434209` ✅ Android 11 單集循環 4／4：普通遙控選取後同集回到片頭、位置重新前進、普通 Back 釋放。手動 0／4：本次停在暫停位置判據；不抹去上一輪 1／4，也不是功能故障判定。動態重繪 2／5：證實原來只有一集；更新後的分集列未取得合格視窗證據，未選新集。 `#50515066921`：手動 1／4，已證原集暫停；第一次片頭操作後無合格控制列讀回。重繪 2／5，已證原單集並到達新分集讀取；兩次觀測的無障礙視窗 ID 不同而停止，未按新分集或證明播放。不以測具失證判產品功能故障。 `#50522598437` ✅ Android 11 ARM64 動態分集 5／5：同畫面新增分集，正常遙控選新集、收到新媒體並續進、Back 釋放。手動仍 1／4，原片暫停有證，測具首次控制畫面未穩定，未驗到手動設定或續播。 `#50527589630` 手動仍 1／4：原集暫停已證且越過首次讀取；控制列內送方向鍵後未證焦點畫面，未驗到片頭／片尾改值、續播或釋放。不判產品故障。 `#50531921297` 手動 0／4：在新短按上鍵前，暫停時間與位置未通過測具判據；未驗新捷徑，不影響前輪暫停與重繪證據。 `93c5d102` [#50535936204](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50535936204) Android 11 ARM64 1／4：使用同一客體時鐘驗到原集全螢幕暫停與持位，越過先前卡點。片頭改自動後未見有效控制列 (`POST_VALUE_VIEW_UNWITNESSED`)；全部模式、片尾、同集復播及 Back 釋放仍未驗。主機用真 Android 11 `View` 按鍵方法與 TV 原回呼重現舊測具的瞬時 repeat 是短按，實際等待原長按門檻才觸發 Auto；該主機結果不是本輪實機讀回。 `f742cfa9` [#50538182422](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50538182422) Android 11 ARM64 再到 1／4：同集暫停與持位已驗；依模式順序，片頭三種已逐項讀回，越過前輪 Auto 卡點，到片尾關閉才遇 `ED_OFF_BAD_FOCUS`。無法確認當時片尾控制是否在可見焦點範圍；三種片尾設定、同集復播及 Back 未證。 ✅ `d4b3d05c` [#50540599773](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50540599773) 手動 4／4：同集暫停持位，片頭／片尾各關閉、1 秒及自動全部讀回；同集自然到後段，用原生上鍵直達片尾，編輯後普通按鍵續播並見位置前進，Back 釋放。合計已有同產品樹的自動片頭／片尾、預載、單集循環及動態分集實機子項，本列通過；不等於一次同 APK 整機驗收。 |
| V11 | ✅ | 順播／倒播與第二集（ARM64） | `#50166438545` Android 11 轉譯候選首次完成：由 TV 遙控進片庫及指定詳情，反向再順向、倒序再正序。第 2 集由按鍵選取後才取到指定 MKV，同一候選程序／畫面與播放工作階段中位置前進。非真實片源、聲音或實體 ARM 驗收。 |

### 直播、播放器與系統整合

| 編號 | 狀態 | 驗收項目 | 最近證據／通過條件 |
|---|:---:|---|---|
| L01 | ✅ | 合成 M3U 匯入與開始播流 | `0cff502`、`43b49e4` 候選、轉譯雙 ABI：收到媒體片段請求且播放工作階段啟用。未判定長播音畫。 |
| L02 | ✅ | 遙控切台（D07，另加觀測） | `43b49e4` ARM64 觀測版：第一鍵轉為導覽焦點，下一鍵送達 App；約 1.14 秒見新台片段請求、資訊改變且續播。 |
| L03 | ✅ | 遙控切台（D07，未加觀測，ARM64） | `#50119204814` Android 11 轉譯候選：導覽焦點穩定後只按一下方向鍵，新台片段在按鍵後才送出，同台名、進度前進及退出停止均驗到。舊 `43b49e4` 另驗快速連按；本輪沒有重測該子項。 |
| L04 | ⬜ | 直播來源、清單與備援線 | `#50294629368` 同台 M3U 備援線 1/5：主線的新資料、同台 PLAYING 和進度已證；切線控件未證實啟動，備援取流、線名、實播與本項 Back 未驗。查到正常資訊條最多停 5 秒，舊測具搜尋約 3.75 秒；已加等待資訊條收起；`#50299120360` 再測仍只有主線 1/5：可見線路控制但未通過精確標籤／控件判據，未送可確認的切線、未取備援資料。TXT／STRM、標頭、失效源、中途取消和更新回滾仍待測。 `#50309333948` 另一個遙控定位測具仍只完成 1/5：主線確實播，未辨認切線控制介面，沒有成立的切線鍵或備援片段。 `#50357992180` 1/5：主線同台播放與進度再次證實；新的測具能分出「未證實控制面板」，沒有確認線路切換動作、備援取流、備援實播或本項退出。不是驗到切線後播放失敗。 `#50391239259` Android 11 ARM64：M3U 同台主線實播 1/5，正常長按 OK 已送，但未證可操作的線路選項，未按備線；STRM 0/3，Android 已解析 VIEW 產品入口，前置啟動測具未確認，無普通／BOM 的實播或授權結果。 `#50395106443` 來源匯入 0/4：ARM64 同次試簽與實裝一致；普通匯入在首項證據前被測具拒絕，未證 TXT、自訂標頭或錯誤後手動復原。非零空白分案未執行。 `#50398875588` 本機 STRM（普通檔及 UTF-8 BOM）實播／正常退出與撤權 3/3；`#50405310604` 同台遙控切線 5/5：備線回新完整媒體、同台進度前進、讀回標籤、Back 停止。這兩小項已過，直播匯入與錯誤恢復、既有來源長按修改後重啟等其餘條件尚未驗成。 `#50512854772` Android 11 ARM64 再驗匯入 0／4：已證開機與本次 APK，但普通設定選單未證實焦點前進，未得到 TXT／自訂標頭／錯誤後手動恢復證據。非零空白未跑；不判定產品有錯。 `#50517559776` ✅ Android 11 ARM64 真正 TXT 匯入、實播與 Back 釋放（本輪 1／4）；測具誤拒固定 M3U 檔名，未送出或測到 M3U 播放、錯誤後重選與非零空白。 `#50520307418` ✅ Android 11 ARM64 合成 M3U 自訂標頭、同台實播進度與普通 Back 釋放已驗。本輪 1／3，後一步未證錯誤提示，沒有驗成手動重選和非零空白；不判成 M3U 產品故障。 `#50525455359` ✅ Android 11 ARM64 失效回應／非零空白拒絕與手動復原各 2／2：同 App 提示入列，普通歷史重選有效清單，另取新媒體、位置前進、正常退出。不是自動回復；現有來源長按更新後重啟與中途取消仍待驗。 `#50530022218` 既有來源長按子項 0／4：Android 11 ARM64 已裝包，系統介面樹主機等待逾時，未證取消、拒絕、重啟保留或冷開重播。不以此判產品長按／持久化失敗。 `378d1672` [#50533705339](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50533705339) 同 scope 最多 17 秒讀取版本真裝 Android 11 ARM64，仍 0／4，正式錯碼 `L04_IMPORT_UI_DUMP_HOST_TIMEOUT` 未能排除；取消、拒絕、冷啟保留及重播均未驗成。不再以延長同一路徑推判產品。 [a11ed4a7](https://github.com/rileyaaa/FingMi-Xray/commit/a11ed4a7dfd9c8fb5e53b7503b7ed078dbc50dcc) **普通 TV 直播來源保存修正，本機已驗、未上 Android**：編輯既有列時新舊來源保留同 ID。真 localhost 完整合成清單、精確對話框與最終保存方法＋模擬排程交錯，重現退役的 A 可在新 B 成功保存後蓋回 A；清除選擇後亦可誤寫。沿原 VOD 小範圍最終 ownership gate 加入 LIVE，舊／新各 6 組 JVM、各 6 組真 SQLite 回讀，兩個舊缺陷皆受阻，正常保存、不同列、VOD 與牆紙對照不變。沒有把本機交錯當 Android 復現、冷啟或已通過的整列；Android 9／海信未驗。 **TV Depot 子站清理修正（本機）**：直播／點播父來源若共用網址，原來一般成功切入子站後的 URL-only 清理會一起刪除另一類型及桌布的來源列。TV 生成版只清目前類型；直播將本來的擁有者檢查和該次清理保持在同一既有提交門內，退休請求不能在新選擇之後另清歷史。真 localhost＋Java 及 SQLite 各 3 組前後對照，保留已接受的原類型清理、正常換站及其他類型歷史；只變生成 TV LiveConfig／VodConfig，原始及 Mobile 語意不變。此功能尚未於 Android 驗，不改正式分。 |
| L05 | ✅ | 頻道管理與定位 | 分組、同名台、收藏、台號、最後頻道與切來源。`#50254973063` 台號小項 5/5：按 1、2、短按 OK 切到 12 台，播放前進，正常 Back 到首頁且停止。其餘分組、同名台、收藏、最後頻道及換來源未在本輪測。 `#50570281569` 雙 ABI 未簽 APK 組裝完成，L05 測試助手的封裝驗證中止，未試簽或啟動 Android；分組、同名台、收藏、暖／冷啟最後頻道、換來源與釋放八個階段皆未執行。只留一份 462 B 未執行回執，未上傳 APK。本機以官方 Build Tools 37.0.0 重現舊驗證器誤拒完整 Android XML 命名空間；這不是播放或換台功能失效。 `#50572437150` 真組包、一次性試簽和 Android 11 ARM64 實裝 593 本體均成立，安裝後回讀 SHA 一致；專用測試助手的安裝回執未被辨認，直播八階段皆未開始。已清理本輪工作區，只有一份 516 B 文字回執。標準 ADB 會輸出串流安裝標頭與成功兩行，舊測具會誤拒；不據此推論手機、切台或收藏功能失敗。 `#50574706465` ✅ Android 11 ARM64 實裝與專用助手身分核驗後，兩組同名台均實播、合併收藏入口也實播（2／8）。普通 Back 已回同一程序首頁；未能證明既有播放工作階段已停止（`L05_EXIT_NOT_STOPPED`），不從這個判據推定產品仍在播放。暖／冷啟最後台、取消收藏保留另一台、來源互切與最終釋放未完成。單份回執 567 B，當輪試簽物已清。 `fd473abc` [#50578623326](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50578623326) Android 11 ARM64 真開機與同輪 593 試簽安裝（`b7b4cc6a…a2b7`）。來源 A 的初始台走到正常完整媒體與播放前進門檻，未計新分。建立起始收藏所需的預定台在兩次讀回間未維持測具相同狀態（`L05_CHANNEL_TARGET_MOVED`）；尚未完成起始狀態，剩餘六階段 0／6，暖／冷讀回、取消收藏、換來源及最終正常退出未達驗收，不判作產品故障。先前 2／8 和台號證據保留。只上傳一份 527 B 合成回執，試簽工作區已除。 `e5d4f41e` [#50585344520](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50585344520) 新區段 **2／6**：同次 Android 11 ARM64 593 真裝（`80bb1840…5d28`），未計起始狀態；暖啟同程序與冷啟新程序都從原來源回到最後台、同台新媒體和位置前進，冷啟讀回收藏。取消收藏前助手沒有取得同一窗根與列的穩定證據（`L05_ACTIVATION_SURFACE_NOT_STABLE`），未送長按，取消後保留其他台、切 B、回 A 及最後正常釋放未驗；不判產品收藏故障。與前輪前兩段分列，整體此列仍待驗。試簽工作區已清、僅 570 B 合成回執。 `e1b13d7f` [#50589522777](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50589522777) Android 11 ARM64 轉譯補驗 **0／4**：真開機並驗裝本輪 593（`d5806f58…8336`）與助手。測具在重建必要收藏狀態時未確認同一播放視窗（`L05_ACTIVATION_WINDOW_UNWITNESSED`）；尚未執行本輪取消收藏、換來源、回原來源及最後退出驗收。不把這次失證歸為收藏故障，保留前輪已實測的 4／8 與台號結果。試簽工作區已清，唯一小型合成工件已上傳。 `3cf1ad8c` [#50656787308](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50656787308) ✅ Android 11 ARM64 轉譯剩餘 **4／4**：取消同名收藏後另一台仍在；切 B 取得該來源新完整媒體與前進時鐘，回 A 保留原來源的最後台並實播；普通 Back 後同 App 工作階段及服務皆釋放。試簽與實裝 `bee45746…350f` 相符，本輪起始暖／冷重建不重複計分，簽包工作區已清，只有 [603 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50656787308/artifacts/17379097092)。合併先前同層的分組同名／收藏實播 2／2、暖／冷最後台 2／2，頻道旅程 **8／8**；另已驗台號 5／5。列為本列通過；證據來自分輪合成測試，並非同一 APK、真頻道、Android 9 或海信。 |
| L06 | ⬜ | 節目表（EPG）與台標 | 正在播／下一節、跨午夜及時區、快取、切台時慢回覆不覆蓋新頻道；驗請求時機及路徑。`#50228380794` 遙控尚未取得正常清單的畫面證據（`GUIDE_LG_LIST_NOT_WITNESSED`），未進到當前／下個節目及台標核對；不能判為節目資料或圖片故障。`#50234817076` 以同台同窗從遙控列表進節目表，核對完整 XML、正在播／下一節文字及相符台標回應，Back 保持同台、再退出停播；不是像素、跨午夜、快取或慢回覆回歸。 [#50549794792](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50549794792) 已開機驗裝 ARM64，測具在讀固定合成影片時錯用了私有收據的檔案權限，兩個節目表案例未開始，不能視為 EPG 失敗。 [#50551626142](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50551626142) Android 11 ARM64 真驗 1／3：同台跨午夜合成節目列、實播及正常 Back／釋放通過。冷開確實換 PID、同台起播且看得到節目列，但未通過「不再抓 XML ＋ 冷開新媒體交易」組合核對，快取命中未證。慢回覆例換至 B 後已有 B 播放和完整新節目 HTTP body，B 畫面節目列未證，沒有執行舊資料送達後的比較。唯一合成收據上傳，原 APK 未上傳；驗收總分不變。 `ac26b43b` [#50560383617](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50560383617) 真 Android 11 ARM64 **2／3**：跨午夜節目列及 Back、換新 PID 冷開後同台完整新媒體與可見舊節目表、無 XML 重取，冷快取 2／2 通過。慢回覆案起初已確認 B 節目列與真播放，後續重讀失證，無法定位於老回應放出前或後，不能算作慢回覆防覆蓋已過。 `ee71c3fa` [#50564312712](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50564312712) Android 11 ARM64 慢回覆子項 **0／1**：在節目表正常收起前確認 B 節目列，放行舊 A 要求後觀測到其 HTTP 交易結束，並完成同 B 畫面重讀及播放時鐘前後取樣；最後未通過 HTTP／時鐘總核對（`GUIDE_LATE_RESULT_WITNESS_REFUSED`），不確定斷線或完整送達，未驗本案正常 Back／釋放。本輪不重跑已過的冷快取，整列仍待驗。 `2d62151a` [#50568604215](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50568604215) 慢回覆子案 **0／1**：Android 11 ARM64 轉譯真開機，已裝入本輪 593（`aeb8124e…84a4`）。換 B 後已有新媒體回應、同台播放位置前進與完整的新 B 節目 HTTP body；合成影片的完整位元覆蓋未證（`GUIDE_LATE_B_MEDIA_COVERAGE_MISSING`）。舊 A 慢回時畫面不變及普通退出未驗成；不判 EPG 或播放器故障。保留此前獨立已過的暖／冷快取。試簽工作目錄清除，僅上傳 517 B 合成回執。 `6c808f9d` [#50610348391](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50610348391) Android 11 API 30 ARM64 轉譯，當輪實裝和試簽 SHA-256 `f70a132b…4993` 一致。 **慢回覆 0／1**：D07 已驗 A 台清單、合成媒體 GET 及同台進度；8.47 秒後停在 A 節目表前置視窗／時間複合門檻（`GUIDE_LATE_WINDOW_TIME`），沒有第一個 A 節目列組合證據或 B 切台鍵。B 完整新媒體及節目畫面、A 舊回覆後不變、普通退出均未驗；未判產品失敗。試簽工作區已清理，[唯一 518 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50610348391/artifacts/17359444529) 已核中繼資料，未回讀 JSON，無 APK 上傳。先前同台跨午夜及冷讀快取的已驗結果不變；正式總表仍 31／6／32。 `9942d4cb` [#50612967114](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50612967114) Android 11 API 30 ARM64 轉譯，同輪試簽與實裝 `76edc114…f49f` 相符。 **慢回覆 0／1**：A 的真清單、媒體 GET 和同台進度再次成立；越過先前視窗／時間門檻後，在 A 畫面節目列讀取停止（`GUIDE_LATE_LG_ROWS_UNWITNESSED`）。無 A 節目列組合完成證據，未切 B、未驗晚回或普通播放退出；不能判節目資料壞。試簽目錄已清理，只上傳 [519 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50612967114/artifacts/17361002894)（中繼資料已核，未下載 JSON）；正式總表不變。 `3cbf18fc` [#50617065873](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50617065873) Android 11 ARM64 轉譯 **0／1**：首次見到 A 節目列與原台持續播放、正常切到 B 後有新 B 節目回應、媒體及播放。B 合成媒體出現重複的完整回應，測具以 `DUPLICATE_B_FULL_BODIES` 停在覆蓋判據；未放出 A 的遲到資料，因此未證切台後不被覆蓋、正常 Back 或釋放。一次性工作區已清、單一 518 B 合成收據已上傳；只依實際 job 日誌及工件清單，未將資料傳輸當成畫面或增加正式分。 `fc603acf` [#50621767282](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50621767282) Android 11 ARM64 轉譯，試簽／實裝 `25db4339…6f0c` 相符。由 A 正常切到 B，見兩台各自節目及進度、B 固定媒體完整覆蓋（同檔重複正常回應不重算）。舊 A HTTP 已中斷（`OLD_CONNECTION_CLOSED_B_RETAINED`），B 節目在舊請求中斷前後一致、沒有 B 節目重抓、同台位置前進，並且正常 Back 及媒體工作階段釋放。**取消舊請求、保留 B 已驗；舊內容未送達，原送達路徑 0／1**（`GUIDE_LATE_BODY_NOT_DELIVERED`），不把這一輪改算已過。清除試簽工作區，唯一 518 B 合成回執確認上傳（只核工件清單及實際日誌）。 [#51041116541](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51041116541) 台標真像素案 0／1：API30 ARM64 轉譯開機及本輪 593 實裝已驗，測具對同名但不同 Python 類別身分拒絕，未開直播、未擷取像素、未測正常播放釋放；不判產品故障，不改總分。 [#51044952477](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51044952477) 修復測具後的複驗在 Maven JavaPoet 1.13.0 429 停止，Android 未執行；不推論台標結果。 [#51065121283](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51065121283) 原 JavaPoet 已由 Git checkout 雙鎖命中，Android 11 真起播；台標畫面 0／1，測具的媒體身分解析把固定 `Fixture0` 擋在白名單外，未取得兩個台標或正常播放釋放的影像／狀態證據。 [#51070478271](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51070478271) 修正解析入口後真起播、跨過原身分檢查；顯示尺寸守門未證（`L06_STOCK_LOGICAL_DISPLAY_UNWITNESSED`），雙台標仍 0／1，未完成正常退出證明，不判產品故障。 [`c3cd4769`／#51090675982](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51090675982)（2026-12-22 15:05:36 UTC）Android **未執行**：來源驗證及 JavaPoet 雙鎖本機命中，編譯前置另遇 `juniversalchardet-1.0.3.jar` 的 Maven HTTP 429（無 Retry-After，未重試），尚未組裝或開機，與台標或播放無關。唯一 [458 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51090675982/artifacts/17559053854) 內 423 B v101 JSON，核對 `RUNNER_READY／NOT_RUN／PRIOR_STEP_FAILED`、同次身分、零裝機及零階段；已清理，不增加正式分數。 [`de606e7a`／#51097070707](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51097070707)（2026-12-22 15:50:38 UTC）Android 11 API 30 ARM64 轉譯真開機且試簽實裝一致；原件 `juniversalchardet-1.0.3.jar` 在編譯與離線組包兩路皆從 checkout 雙鎖命中。既有隔離顯示尺寸守門已通過，同台有完整合成媒體請求且播放位置前進；雙台標仍 **0／1**，固定碼 `L06_LOGO_STAGE_UNWITNESSED` 是測具未分類的拒絕，沒有雙台標、EPG 流程或本案正常播放退出的完整證據，不判產品故障。唯一 [526 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51097070707/artifacts/17566140762) 已驗同次與零正式證據；沒有 APK 或畫面上傳。 [fbb557df](https://github.com/rileyaaa/FingMi-Xray/commit/fbb557df494c20e97226259473c6bd8e063721d7) **TV 一般節目表快取修正，本機實證、Android 尚未驗**：同台返回時，普通舊回應已完整到達而尚未套入，舊版的退役請求雖不在 UI 刊出仍能搶寫共用快取，造成這次重進讀到舊節目。保留原有請求取消及舊 UI 回呼檢查，只讓當前擁有者提交短暫的記憶體寫入；已有效快取不清除，正常直接讀取不改。真 localhost＋JVM、模擬解碼時序與 UI 佇列：原版 6 組含已重現缺陷，候選 7 組通過；精確 ViewModel 與 Channel 額外原／新各 2 組符合預期。未宣稱 XML／台標、真 Android、Android 9 或海信驗過，正式分不增。 [`dac857c9`／#51190478900](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51190478900)（2026-12-22 23:18:25 UTC；job `158107966372`，attempt 1）**同台返回 A→B→A 子案 0／1**。隔離 Android 11 API30／KVM x86_64＋ARM64 轉譯真開機並實裝本輪 593，核 APK SHA-256 `92a79cfc4030c12dc2d23df61322c4c9416641fb2e60d00c060dd269d7eb9abd`。測具回 `L06_SAME_CHANNEL_FIXTURE_UNWITNESSED`，原有限碼不能再分實際首阻；未證 A→B→A、節目新舊順序、舊請求送達或中斷、普通 Back 與播放服務釋放。不得解讀為已見產品 EPG 失敗，也不驗到先前主機控制的解碼時序。工作區與一次性簽章清理完成，唯一 [523 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51190478900/artifacts/17605318631) ZIP SHA-256 `2ab17ef449dba815d93bf9a01711cc7a8c9a44d6da271963dff1a5d646594899`，541 B v103 單一 JSON `d781501ab4d30ef30a2eddeb32f5039d24547929d46d07457d21ef2960e8d36e` 已核同次、`ANDROID_READY / INCOMPLETE / ASSERTION_NOT_MET` 與 0 個正式證據；沒有 APK 或畫面，原跨午夜、冷快取等獨立證據保留。 [`7e9d14fe`／#51219116110](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51219116110)（2026-12-23 01:54:59 UTC，job `158204456546`，attempt 1）✅ **同台節目表 A→B→A 子案 1／1**。Android 11 API 30／x86_64 KVM＋ARM64 轉譯；01:52:27 開機，01:52:38 完成同輪試簽實裝，SHA-256 `e3a452021ddef81ca25c13bf373fe1e72b0e1c040b07a0dc057d038dea2ef29f`。只修正測具啟動時缺少已核 App PID 的問題，未改產品。正常 TV 設定與遙控切台後，回 A 保有新一版節目表並真實播放，再正常返回並驗證工作階段與服務釋放。舊節目表請求 **中斷**（`L06_SAME_CHANNEL_OLD_DISCONNECTED`），不等同真 Android 已收完晚到回應、也不證台標、Android 9 或實體 TV。清理與工件驗證步驟成功；唯一 [534 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51219116110/artifacts/17616379064) ZIP SHA-256 `85991dd6228e1e80a65f6baa5d1fede60b33efce76997f918b618de3b363251d`，610 B v103 單一 JSON `5229abe66444f90722e827d2ce3d9cc2f4dca6a5833ac9e4a0da65f77a7a1ff0` 已核同次／提交／實裝與一個實際階段。無 APK、畫面、聲音或使用者來源上傳，整列及 32／6／31（69）不變。 |
| L07 | ✅ | 回看與直播互轉 | `#50304419295` Android 11 ARM64 5／5：一般遙控選前一節目、指定回看內容實播並前進，結束自動回同台新的直播及正常 Back 釋放。`ebefa975` [#50556081087](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50556081087) Android 11 ARM64 7／7：空節目表不改原台或重取其他線；混合時區的合成節目對到完整回看片段、同回看按一次快轉後位置前進；正常遙控切到備線並讀回新直播內容、線名與位置，兩案皆正常退出。這兩輪不是同一 APK；沒有手動更改電視時區，也不是實機。 |
| L08 | ✅ | 遙控切台（D07，未加觀測，ARMv7） | `#50119204814` Android 11 轉譯候選：只按一次方向鍵即取得新台素材、指定台名與前進位置，退回首頁時停止；未驗快速連按。 |
| P01 | ✅ | 合成 MP4 播放控制（D08） | `0cff502` 候選轉譯雙 ABI 各 3 輪通過；`43b49e4` ARM64 候選再驗 3 段本機 MP4：啟動、暫停時進度已前進、續播與退出。 |
| P02 | ⬜ | Media3／ExoPlayer | 直播及點播分驗首幀、聲音、硬解／軟解、切換畫面與失敗回退。 |
| P03 | ❌ | MPV 與跨核心切換 | `#50208589705` Android 11 轉譯雙 ABI 的切換子項已通過：同一第 2 集切到 MPV 不回退、暫停持位，切回 EXO 仍在原位暫停，另按續播後位置前進，普通 Back 釋放工作階段。上輪回退已修。最新版廣測 `#50228380794` 真切 MPV、同集未回退、暫停停位；切回 EXO 時沒觀測到同個全螢幕介面返回，未驗隨後續播。`#50234817076` 最新 ARM64 四項補驗完整通過同集雙向切換、暫停持位、按鍵續播與 Back 釋放（11/11），切入兩個播放核心時也有新媒體回應。整列尚未完成；軟硬解、音量／靜音及畫面重建未驗。 [`cca2b0d4`／#50810924365](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50810924365)（2026-12-21 13:50:15 UTC）同集切換後出畫子項 **0／3**。Android 11 API 30 ARM64 轉譯已開機；同次試簽及實裝 593（`737dabbd…5b09`）核對，合成反向路由及助手均成立。依確切執行順序，已經過完整合成 H.264、同集切至實際 MPV 及位置前進守門；首個 MPV 雙圖樣與獨立時計配對未證（`P03_RENDER_TWO_PHASES_UNWITNESSED`），不能判實際黑屏。沒有切回 EXO 的畫面、普通 Back 或正常播放釋放證據；未測聲響、軟硬解與音量。工作區清理成功；唯一 [524 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50810924365/artifacts/17444185943) 已核 ZIP 雜湊、單一 541 B JSON、實裝 SHA、run／attempt／commit 及 0 個證據，沒有 APK 或影像。舊雙向切換 11／11 不改，正式總表維持 32 通過／6 未達標／31 待驗。 [`ed334ecf`／#50939027599](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50939027599)（2026-12-22 00:53:02 UTC）同集切換後出畫子項 **未跑 Android**。兩套鎖定依賴前置過；第 11 步 P03 專用組裝助手將 checkout 既有、僅供主機測試的 `GuideRowsTest.java` 誤當額外 APK 輸入（`P03_RENDER_HELPER_SOURCE_TREE`），無組包、試簽、開機、裝機或播放。以精確原檔已在主機重現，不判產品或播放器故障。本輪[唯一 461 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50939027599/artifacts/17497238100)，ZIP SHA-256 `16068517ed011e5f5fd9346175577dde3aea738dcfe790f4640f5cb28684d5e3`；單一 429 B v82 JSON 之 `RUNNER_READY／NOT_RUN／PRIOR_STEP_FAILED`、同 run／attempt／提交、無實裝且無階段已核，沒有 APK 或畫面。先前真 Android 邏輯切換 11／11 及出畫 0／3 不改，正式總表不變。 [`b8a43f56`／#50939891847](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50939891847)（2026-12-22 00:56:58 UTC）**未跑 Android**。Activation 固定原件再次由 checkout 命中；第 8 步另一個既鎖的編譯輸入 `jakarta.xml.bind-api-2.3.2.jar` 在官方 Maven 回 HTTP 429，無 Retry-After，守門即停、不重試。未到第 11 步，不把本機驗過的 checkout 修正算 Hosted 複驗；未組包、裝機、播片或切核心。唯一 [463 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50939891847/artifacts/17495994880)，ZIP SHA-256 `7d8b6d1d500f6dcfef2fb87f6c9aae81de83113ad15ad3835051dac04c5c8813`，429 B 單一 v82 JSON 已核 `RUNNER_READY／NOT_RUN／PRIOR_STEP_FAILED`、同次識別、無實裝及零階段。未上傳 APK 或畫面；總表維持 32／6／31。 [`b4ba52e7`／#50941436088](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50941436088)（2026-12-22 01:19:54 UTC）**未跑 Android**。Eclipse 同一官方發行包的兩個固定 JAXB JAR 與兩個 POM 均在 Hosted 由 checkout 命中；前一個 checkout 測具缺口亦通過，真 SDK 封裝 P03 私有助手未簽包，TV 離線 Gradle 59 項成功。最後既有測試簽章准入 `P05_SIGN_SCOPE` 拒絕這份私有投影，未簽、未安裝或播放；保留既有准入，不用其它標記替代，不判播放器故障。清除試簽暫存；唯一 [462 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50941436088/artifacts/17499800812)，ZIP SHA-256 `4754fe4b563ef52a4d226d5f29fa0be35e28b4a2b9d5dcd2686f5ce107c6b751`，內 429 B v82 單一 JSON 核證 `RUNNER_READY／NOT_RUN／PRIOR_STEP_FAILED`、同次識別、無實裝及零新階段。無 APK 或畫面上傳；既有 Android 出畫 0／3 與切換 11／11 保留，總表不變。 |
| P04 | ⬜ | 其他串流、封裝與保護內容 | `#50289886526` ARM64 轉譯 Android 11：片庫直連 RTSP／RTSPT 各 3/3，普通遙控選第 2 集、收到新 RTP、同集播放時間前進、正常 Back 釋放。`#50284370903` 的舊版各 1/3（選集後未到 DESCRIBE）已保留在逐輪紀錄；修正只涉及 TV 的普通 type-1 片庫來源。受保護路徑不變；普通 RTMP 合成實播另見下文，其他漸進式媒體及 DRM 未整體驗收，HLS／DASH 見 P15–P18。 [#50863881082](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50863881082) 的合成 RTMP 於 2026-12-21 18:00:09 UTC 在 Hosted 準備階段缺 `/usr/bin/ffmpeg`；[唯一收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50863881082/artifacts/17464148417) 核得 `RUNNER_READY / NOT_RUN / PRIOR_STEP_FAILED`（0/3，無 APK）。尚未開 Android，不能判定 RTMP 播放。 [#50865750106](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50865750106) 於 18:10:13 UTC：已確認 runner 原本兩工具皆缺，Canonical 簽名套件 87 份核對後以不下載模式安裝，`ffmpeg`／`ffprobe` 均讀回固定版本與雜湊；其後工具準備步驟失敗，尚未建 APK 或開 Android。日誌仍為 `RUNNER_READY / NOT_RUN / PRIOR_STEP_FAILED`，僅一份 [457 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50865750106/artifacts/17464763485)，沒有新增實播證據。不將前置失敗算成 RTMP 功能失敗。 [#50866902117](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50866902117) 於 18:16:20 UTC：工具及清理真通過，隨後主機本機 RTMP 對照 8/9；收不到合格 sender 影格門檻，仍無 APK／Android。[唯一 455 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50866902117/artifacts/17465808119)；日誌 `NOT_RUN`。官方 FFmpeg 6.1.1 以過濾器判斷是否報 `frame=`，原測具複製視訊時不走該路徑，不能據此判產品。 [#50867834881](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50867834881)（`2e043586`，2026-12-21 18:36:28 UTC）普通合成 RTMP **1／3**：Hosted 先真解 60 幀及 AAC；Android 11 API30 ARM64 轉譯另真開機，試簽與實裝 593（`84d92cf3…52a7`）吻合，正常遙控選第二集已證；未見本次 origin 新連線（`P04_RTMP_LOCAL_CONNECTION_UNWITNESSED`），所以未驗同集實播進位與正常退出，不判定是哪一層未連。試包與簽章暫存已清；[唯一 550 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50867834881/artifacts/17468586821) 的 ZIP SHA、單一 584 B v88 JSON、run／attempt／提交／實裝 SHA 及 1 個階段均已核；無 APK、畫面或私有輸入上傳。正式總表 32／6／31（69）不變。 [#50873320487](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50873320487)（`fe30f1fd`，2026-12-21 19:10:02 UTC）TV-only 明確 RTMP 加入原鎖定客戶端的單來源支援，不全域安裝協定，也不放行已保護來源；本機政策／生命週期 48／48、固定 Java 封套 7／7。Android 11 API30 ARM64 轉譯真試簽並實裝（`d99548a1…0381b`），正常選第 2 集；失敗碼從先前「無連線證據」推進為 `P04_RTMP_APP_CLOCK_UNWITNESSED`。同提交測具只在此次 origin 已有新 TCP、至少兩秒及 24 幀的傳送證據時回該碼，仍未取得 593 同集播放的兩筆合格時間，也未跑普通返回。正式仍 **1／3**。清除 APK／試簽暫存，[唯一 550 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50873320487/artifacts/17471366610) 內單一 584 B JSON 的身分、實裝 SHA 及一個正式階段已核；不把發送端的影格當播放或真聲畫，總表不變。 [`e4b97d47`／#50918339017](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50918339017)（2026-12-21 23:07 UTC）普通合成 RTMP **1／3**：Android 11 API30 ARM64 轉譯真開機，當輪試簽與實裝 `00eeb02f…2359` 吻合。普通遙控選第 2 集後，合成 RTMP 端確有新連線／影格；同 App 讀到同節目及 PLAYING，但未同時證實第 2 集描述和可用時計發布（`P04_RTMP_APP_CLOCK_EPISODE_OR_PUBLICATION_NOT_READ`）。未計 App 進度、解碼畫面、聲音或正常 Back 釋放；不能將送端視作實播。本機同一合成流立即／等 7 秒再接均有相同 H.264／AAC 封包，不能外推 Android。試簽工作區已清，[唯一 551 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50918339017/artifacts/17490351874) 單一 584 B JSON 已核 run／attempt／提交／實裝 SHA 與一個階段。RTSP／RTSPT 既有結果不變，Android 9 與海信未驗。 [`98d0dccd`／#50944411582](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50944411582)（2026-12-22 01:42:49 UTC）Android 11 API30 ARM64 轉譯真開機，同次試簽和實裝 593（`987a1bb5…22af`）吻合。普通片庫第 1 集 **HTTP FLV 對照已驗完整新媒體及同集播放時計前進**（`HTTP_E01_BODY_AND_STOCK_CLOCK_VERIFIED`），不算 RTMP 階段。第 2 集普通 RTMP **1／3**：依同次測具順序，遙控選集後有新 RTMP 連線與送端影格，也讀到同 App、該集描述及 PLAYING；兩個以上播放發布欄無法由本輪取得有效值（`P04_RTMP_APP_CLOCK_MULTIPLE_PUBLICATION_FIELDS_MISSING`），不能從本輪確定欄位未發布或讀取格式不符。未驗 RTMP 端播放位置前進、實際顯示／聲響或普通 Back 釋放；不能用 HTTP 對照或送端影格代替。已清試簽工作區；唯一 [547 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50944411582/artifacts/17498669708)，ZIP SHA-256 `567b584eef321115723a06d6e7e7c6481db29c18fca8d32741b0200912c583f1`，584 B 單一 v88 JSON，同次 run／attempt／提交／實裝 SHA 及唯一選集階段與日誌相符。無 APK 或影像。現有 RTSP／RTSPT 證據與總表 32／6／31（69）不變，Android 9 與海信未驗。 [`ac571bf0`／#50950115398](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50950115398)（2026-12-22 02:19:50 UTC）普通合成 RTMP **實播及退出 3／3（v93）**：Android 11 API30 ARM64 轉譯真開機，同次試簽與實裝 593（`9c599eb2…7649`）吻合。正常遙控選第 2 集後有本輪新 RTMP 連線、同窗同集前後兩種合成影片畫面實際呈現；普通 Back 先回同一明細，再回上一頁，並確認 MediaSession、播放服務及 RTMP 連線均已釋放。試簽暫存已清，唯一 [574 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50950115398/artifacts/17503341660)；ZIP SHA-256 `cf1681e48c71ae8c2f316e0bcf2e6c5b6b9f5617ce5b3844fff8922adef5139c`、單一 670 B JSON、run／attempt／提交／實裝 SHA 及三階段均已驗。v93 以獨立畫面證實播放，不改寫舊 v88 的發布位置；聲音、DRM、真來源、Android 9 與海信仍未驗。P04 整列未齊，總表 32／6／31（69）不變。 |
| P05 | ⬜ | 視訊與顯示 | `#50259830341` ✅ VP9、HEVC 各 4/4：看見兩段預期畫面及播放前進。`#50289886526` 同一灰階圖形做四組對照：H.264＋EXO 6/6；AV1＋EXO、H.264＋MPV 各 3/6（完整媒體、同集 PLAYING、實際引擎已觀測，首段預期畫面未證）；AV1＋MPV 1/6（取到完整檔案、同 App 工作階段暫只見 BUFFERING，未證播放或實際引擎）。不能據此說兩引擎的 AV1 都不支援。`#50299120360` 平台未宣告測件 AV1 格式；MPV 在 H.264 先驗選中硬解偏好並實播進度，改播 AV1 後收到完整檔案但仍緩衝（3/9）。EXO＋AV1、MPV＋H.264 都有完整檔、同集 PLAYING 及引擎讀回（各 3/6）；首段小區域分別非預期圖樣／偏暗，未證完整實播畫面或實體解碼能力。其餘解析度、比例、旋轉、色彩與硬解／回退待驗。 `#50309333948` 正常改成並重讀 Texture 後，H.264＋MPV 4/7：完整資料、同集 PLAYING 和 MPV 已證，首段合成畫面裁切仍暗；更換 Texture 沒讓本環境的驗收通過，不能推及真機畫面。 `b1a7bdf3` [#50587623868](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50587623868) Android 11 ARM64 轉譯 **1／7**：真開機、裝入本輪 593（`19c434e2…b5b`）及測試助手；在正常設定頁切至 MPV 並讀回顯示。測具其後在播放器設定路徑停止（`P05_STOCK_ROUTE_UNWITNESSED`），尚未走到 H.264 合成媒體；未證 Texture 讀回、實際播放引擎、畫面兩相位或正常播放退出，不能判成黑屏或解碼故障。簽名工作區已清，唯一小型合成工件已上傳。 `2ccac17c` [#50592947826](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50592947826) **0／7**：真 Android 11 ARM64 轉譯，當輪試簽 593（`ef504c27…fe57`）及助手裝入核對；還未確認全新程序設定頁的 EXO 讀回（`P05_RENDER_FRESH_EXO_UNWITNESSED`）就停止。沒有切 MPV／Texture，H.264 傳輸、畫面和正常播放退出未做；不判渲染或解碼故障。簽包工作區已清，只輸出一份 532 B 合成工件。 `b9cd5f3a` [#50606549440](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50606549440) 第 8 步 Maven Commons IO 2.16.1 依賴限流（HTTP 429、無重試指示）。試簽、Android 開機、遙控、H.264、畫面與退出 **未執行**，不算 P05 失敗；僅 464 B 未執行回執。其後已核提交 `6395fa75` 原件 508,826 B、兩鎖雜湊一致；在本機以原 LICENSE／NOTICE 驗兩條既有讀入，未降版本或碰 Mobile。 `cefc16d9` [#50608473032](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50608473032) Android 11 API 30 ARM64 轉譯 **4／7**：同輪試簽與實裝 SHA-256 `774cb299…59d6` 相符；正常遙控從新程序讀 EXO、切 MPV／Texture 並重讀，完整 H.264 和同集 PLAYING、實際 MPV 已驗。首段預期合成畫面未證（`P05_PAIR_EARLY_UNWITNESSED`），未驗第二段畫面或普通 Back 釋放；不能據此判成黑屏、輸出或解碼故障。試簽工作區清理步成功；只有 [626 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50608473032/artifacts/17359890857)（已核 GitHub 工件中繼資料，未下載 JSON），無 APK 上傳。正式總表仍 31／6／32。 `a432a370` [#50614984957](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50614984957) Android 11 ARM64 轉譯 **4／7**：精確試簽 APK、切 MPV／Texture 讀回、合成 H.264 完整回應、同集 PLAYING 與實際 MPV 已證。首個預期圖樣前取得的裁切樣本偏暗（`P05_PAIR_PRE_FIRST_DARK_GRID_SAMPLES`），擷取未與實際影片位置配對；後段合成畫面、播放後的正常 Back／釋放未驗。普通播放器「資訊」頁另讀到 TextureView、同集播放位置前進，並未證解碼首幀、全畫面黑屏或海信顯示。簽章工作區已清，只有一份 628 B 的合成收據，遠端工件已確認但未能本機解包。 `f8d1d81b` [#50619596013](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50619596013) Android 11 ARM64 轉譯 **4／7**：首幀修正編入並實裝 `8c512795…acce`；原 MPV／Texture／完整 H.264／同集播放前四段成立。這次已取得由同播放視窗兩個正確圖樣組成的有效畫面封包；測具之後在和獨立播放器時計配對時拒絕（`P05_PHASE_CLOCK_OR_SESSION_UNWITNESSED`），未算兩段完整實播通過，正常 Back、釋放未驗。不同於上一輪固定點位偏暗，不能推及所有顯示模式、Android 9 或實體電視。清理成功，只有一份 627 B 合成回執，未讀 JSON。 `d033f96c` [#50624171655](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50624171655) ✅ H.264／MPV／Texture 子項 **7／7**（Android 11 API 30 ARM64 轉譯）。本輪試簽與實裝 SHA-256 `b0551d4d…55c8` 一致。正常遙控由新程序 EXO 切到 MPV／Texture 並讀回；同集完整合成 H.264 及實際 MPV 成立，同一播放器視窗兩段正確畫面各自與獨立時鐘配對並證位置前進，正常 Back 後工作階段與播放服務釋放。只調測具至穩定後段才取樣，首幀產品修正與依賴未再變動。試簽工作區已清，只上傳唯一 [648 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50624171655/artifacts/17365699451)（核對官方日誌與工件中繼資料，未解包 JSON）。不代表 AV1／其他渲染模式、硬解、Android 9 或海信實體電視已驗，正式總表仍 31／6／32。  `48b38604` [#50659973623](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50659973623) 比例子項未跑：Ubuntu FFmpeg 6.1.1 的合成預檢拒絕，未開機。`cb8b5aff` [#50660695952](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50660695952) 明定亮度資料範圍後預檢通過，真 Android 11 ARM64 轉譯裝入本輪試簽包並比對 SHA；設定回讀事件未納入測具順序，比例子項 0／7，未開始比例證明。`74cc3fa9` [#50662957719](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50662957719) 修正測具接線後真 Android 11 本輪 **2／7**：完整 H.264、同集 PLAYING、實際 EXO 已核；四種模式的裝置端合成影格封包已回傳，但未能與獨立播放器時計完整對齊，正式原始／填滿／放大／還原與普通 Back 釋放均未驗。這不是比例壞掉的證據。同次試簽／安裝 SHA 吻合、測試區已清、僅一份 581 B 合成回執，未上傳包或影像。  `2a41a67f` [#50665306875](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50665306875) 的 3 秒發佈本機模型與反例通過，122 鎖定輸入、試簽包均成功，但官方 `sdkmanager --install emulator` 非零退出（`EMULATOR_DOWNLOAD_FAILED`，無保留 HTTP 狀態）。未開機，比例子項未跑；試簽區已清，只保留一份 458 B 合成回執，不用這輪主機結果替代上輪 2／7 實播。 [#50777126200](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50777126200)（`106ffa84`，2026-12-21 10:10:49 UTC）比例子項 **未跑 Android**：合成影片、比例取樣及本機套件前置已執行；真正停止於共用畫幅測具的舊版轉接（`KeyError: V04_VOD_LINES_VERSION`、未定位現行四模式的唯讀驗證）。SDK／簽包／Android 步驟均略過，不能將主機結果或舊 2/7 視作本輪實播。僅 [457 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50777126200/artifacts/17427217481)，不含影片／APK。已用相同遠端原檔在主機重現失敗，沒有跳過顯示尺寸、擁有者及模式隔離守門。 [#50779157556](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50779157556)（`588b557c`，2026-12-21 10:36:00 UTC）比例子項 **未跑 Android**：原畫幅預檢已通過，同次 AAR、全 740 個 TV Java 單元型別檢查均成功；第 15 步準備比例助手時 `P05_PROJECTION_SCOPE`。官方 Git 樹的現行 `WholeProof.java`（`75c349b6…`）是 99,600 B，舊比例封裝器限 96,000 B 並釘了舊版，與產品編譯無關。試簽、Android、比例視覺及普通退出均未開始；清除試簽工作區，唯一 [456 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50779157556/artifacts/17429506143) 為 `NOT_RUN RUNNER_READY PRIOR_STEP_FAILED`，無 APK 或畫面。既有真 2／7 不變。 [#50782535436](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50782535436)（`616d73bc`，2026-12-21 10:58:18 UTC）**比例子項 6／7**：Android 11 API 30 ARM64 轉譯，真讀取 640×1280／320 dpi；一次性試簽與實裝 593 SHA-256 `f0051509…4450` 一致。完整 H.264 合成媒體、同集實播及實際 EXO 成立；一般遙控下原始→填滿→放大→還原原始均見正確同窗畫面，並以獨立、成對發佈的播放位置證實。最後的正常返回／工作階段與播放服務釋放未取到合格證據（`P05_NORMAL_EXIT_UNWITNESSED`）；無法由此分辨首個退場子關卡，不能判 App 停播故障。試簽暫存已清，只上傳 [617 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50782535436/artifacts/17429464545)，無 APK 或畫面。四種比例不再重新計分；硬解、其餘視訊格式、Android 9 與海信不在這輪涵蓋。 [#50788629680](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50788629680)（`78efd2df`，2026-12-21 11:31:59 UTC）獨立正常退出子項 **0／1**：Android 11 API 30 ARM64 轉譯、640×1280／320 dpi、同次試簽與實裝 593（`bd1970a9…7aee`）及助手均核對；正常播放前置的初始路徑只得到 `P05_STOCK_ROUTE_UNWITNESSED`，未見本輪反向路由、合成媒體新回應、正常 Back 或工作階段與服務雙讀釋放，不能判產品退出失敗。這輪沒有重跑四個比例，不更改前輪真 6／7。試簽工作區已清，只上傳 [519 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50788629680/artifacts/17433871437)，無 APK 或畫面。 [`a8e0b885`／#50970064932](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50970064932)（2026-12-22 04:13:26 UTC，job `157353010457`，attempt 1）獨立正常退出 **0／1**。Android 11 API 30／KVM x86_64 ARM64 轉譯實際開機並確認 640×1280／320 dpi；當輪試簽與實裝 593 SHA-256 `b0b4905d1a60b4eca89a4085efb6c804b1d26f40de99a6b48a77b28e57ebca14` 及助手已驗。由原程式順序和本輪反向路由標記可證初次正常遙控設定／EXO 讀回已結束；其後合成來源設定再次進入 Settings 時被錯套「只能進一次」的測具擋下（`P05_EXIT_SETTINGS_CALL_ORDER`）。此輪沒有證明整片資料、播放前進或正常 Back／釋放，不判 App 或播放器故障；先前四種比例的 6／7 不變。試簽工作區已清，唯一 [520 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50970064932/artifacts/17511665970) 已驗 ZIP SHA-256 `1258fbc04e25f49cc8507c246952546431fe389670f33cc6bf664661ed3aa8a6`、單一 531 B v79 JSON、同 run／attempt／提交／實裝 SHA、`INCOMPLETE` 與零階段。沒有影片、畫面或 APK 上傳；整列表 32／6／31 不變。 ✅ [`1b852d5b`／#50973752279](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50973752279)（2026-12-22 04:38:18 UTC，job `157365179392`，attempt 1）獨立正常退出 **1／1**，04:57:25 UTC 得 `NORMAL_BACK_AND_RELEASE`。Android 11 API 30／KVM x86_64 ARM64 轉譯、640×1280／320 dpi；同輪一次性試簽及實裝 SHA-256 `dacb586a2be5d40400db988c9c8451fe39b8e24c5af5e962a473a681cf32de0b` 及助手均核對。測具只將新的遙控導覽限於正常 EXO 設定讀回，獨立來源設定不再搶用其單次狀態；修正了合成片名與第二集的原誤判，不改產品。按原門檻取得同集完整合成 H.264 並確認實際 EXO，由前景播放頁使用正常兩次 Back 返回詳情與片庫，兩次核播放器工作階段及播放服務均已釋放，反向路由／試簽區與測試包均已清。唯一 [521 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50973752279/artifacts/17512497441) 已核 ZIP SHA-256 `551438770b0023f4e794ba89740ac3c6abc2c296b06cdd3d270557e7a902a88a`、單一 577 B v79 JSON `ANDROID_READY／VERIFIED_TV_ARM64_ASPECT_EXIT`、同 job／run／attempt／提交／實裝 SHA 與唯一實測階段。補上舊四種比例 6／7 留下的退出缺口；四種比例未重跑，並非同一 APK 的單輪 7／7，硬解、其他格式、Android 9 和海信均未驗於本輪。沒有 APK、畫面或真媒體；正式總表仍 32／6／31。 [`2412dcbc`／#51032518026](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51032518026)（2026-12-22 10:35:47 UTC）新測「同片比例冷啟保留」**0／3，測具未啟動播放**。Android 11 API 30／KVM x86_64 ARM64 轉譯正常開機，一次性試簽及實裝 593 的 SHA-256 `005c7785…32b3` 相符。試簽助手已安裝，隔離測具在建立合成路由以前拋 `KeyError`；原批次在完全沒有 `JAVA_HOME` 的隔離環境可精確重現，故不判播放、比例或持久化壞。清除工作區，唯一 [528 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51032518026/artifacts/17536577547)（ZIP SHA-256 `5e4c24f3116a444fe6481d770d1dbb7d1162716e07f5ac086b1ed2a6c9c57ca2`；單一 538 B v100 JSON）同 run／提交／APK 身分，`ANDROID_READY / INCOMPLETE / RUNTIME_FAILURE`、零已驗階段。舊四種比例、正常退出的既有證據保留；未上傳畫面或 APK，整表仍 32／6／31。 `#51037196268` 冷啟比例補驗 NOT_RUN：AVD 準備及試簽成功，但 Android 開機／安裝前，本輪測具的隔離 JDK 來源守門拒絕，未執行 3 階段；不減已過的一般比例與退出證據。 [#51078458638](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51078458638) 去除隔離測具的主機 Java 執行後，真開機、實裝、同集 EXO 和正常暫停前置已到；試具停在比例控制列角色（`P05_COLD_ACTION_ROLE`），冷重開仍 0／3，不判持久化失敗。 [`f0b27860`／#51085056615](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51085056615)（2026-12-22 15:02:37 UTC）冷啟比例 **0／3**：Android 11 API30 ARM64 轉譯確實開機，當輪 593 試簽與實裝 `7f456a8a…ba56`、同輪既有助手與反向通道均核對。將原裝比例工具列的重複讀取縮短後，所讀畫面仍未見合格控制列（`P05_COLD_ACTION_ABSENT`）；未證擬驗比例的變更、冷啟保留或本案正常釋放，不判定產品沒有保存。試簽工作區已清；唯一 [525 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51085056615/artifacts/17561050976) 內 539 B 單一 v100 JSON，已核同 run／attempt／提交／實裝 SHA、0 個階段，與日誌一致，沒有 APK 或畫面。既往比例切換與退出證據仍各自保留，總表不加分。 [`218f6f02`／#51101607008](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51101607008)（2026-12-22 15:54:52 UTC）冷啟比例 **Android 未執行**：兩路鎖定依賴均由 Git checkout 命中；現有共用顯示主機測具在 Step 11 拒絕已新增 L06 的合法顯示分支（`expected current stock physical display guard`），未組包、開機、實裝或送鍵，不是 P05 控制列或保存結果。唯一 [458 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51101607008/artifacts/17564682744) 核為 424 B v100 JSON、同 run／提交／attempt、`RUNNER_READY／NOT_RUN／PRIOR_STEP_FAILED`、零裝機與零證據，既往真 Android 比例及退出證明不變。 [`d3d898b8`／#51104898854](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51104898854)（2026-12-22 16:26:31 UTC）冷啟比例仍 **0／3**：共享顯示主機前置已修並實際通過；Android 11 API30 ARM64 轉譯真開機，同輪 stock 593 與助手實裝、物理顯示及隔離反向通道均已核。測具停在 `P05_RAIL_XML_UNWITNESSED`；現有日誌無法分辨暫停視口採樣或播放中控制列，也無法分辨 dump 回執或本次檔案讀回。未證比例變更、冷重開保留或本案正常釋放，不判產品保存故障。唯一 [525 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51104898854/artifacts/17569475206) 已核同次、安裝 SHA 與零正式證據，既往比例實播和獨立退出保留。 [#51118415205](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51118415205) 的畫面比例冷啟子項 **0／3**：同次 Android 11 試裝已越過暖機 Original→Fill 的相同片段畫面與時計門檻，仍未證普通退出已回原首頁及釋放；此處早於冷啟，未測設定保留，不能判產品保存或退出故障。舊四種比例實播保留。 [#51124696628](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51124696628) 用已離線重現的正常返回時限修正複驗，真 Android 11 **0／3**：這輪在暖機的播放控制條／隱藏視窗驗證更早停，沒有證實實機退場修正或冷啟保留。隔離主機的快速退場 8／8 不是 Android 通過。 |
| P06 | ⬜ | 音訊與輸出 | AAC、AC-3／E-AC-3 等，解碼、直通、多聲道、音軌切換、音效預設、延遲、音畫同步及音訊焦點。 `f4b5aa3f` [#50576684342](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50576684342) Android 11 ARM64 轉譯真開機及安裝本輪試簽 593（`257fd2fd…167b`）和測試助手；開始時反向連線的所有權證據未通過（`P06_REVERSE_OWNER_CHANGED`），本機媒體、EXO 搶／歸還焦點與正常釋放均未執行，0／2，不能當成產品音訊故障。以官方 API30 無序號的 `(reverse)` 列格式和舊測具在本機能重現同一拒絕碼；該輪沒有保存原始反向連線表，具體列格式未證。試簽工作區已清，只一份 519 B 合成回執。 `727a4f0c` [#50580586936](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50580586936) 真開機、同次 ARM64 593 試簽裝入（`f4ebc141…641d`）及助手驗證。接受官方 `(reverse)` 格式後仍出相同的 `P06_REVERSE_OWNER_CHANGED`，可排除只補這個標記就能通過；實機原始映射未取，不能定因。正常同集播放、搶／還音訊焦點及退出 0／2 未執行，不是產品音訊判決。試簽工作區清除，只留一份 519 B 合成回執。 `2fa9715a` [#50583559988](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50583559988) **1／2**：Android 11 ARM64 真開機，裝入同次試簽 593（`60c41e4d…952f`）及預期助手；認出三欄的本次反向埠對。正常播到同一集完整合成媒體、實際 EXO 控制條與同程序 PLAYING。正式搶焦點前無法證明同集連續進位＋初始焦點堆疊（`P06_FIRST_STOCK_PLAYING_UNWITNESSED`），沒有發出搶焦點，停位、還焦續播及正常 Back 釋放未驗。不判音訊故障，不證聲音輸出。試簽工作區清理通過，一份 547 B 合成回執。 `e0f01b86` [#50594638839](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50594638839) **1／2**：Android 11 ARM64 轉譯真開機，當輪 593（`f0cbc756…c92f`）、助手及本輪三欄反向埠核對，正常 EXO 同集完整合成媒體與 PLAYING 已證。單次同窗讀取把前置阻斷縮到初始音訊焦點堆疊未證（`P06_BASELINE_FOCUS_STACK_UNWITNESSED`），未發搶焦點，不證停位／還焦／正常退出或實體聲響。真實原始堆疊未保留；獨立的 Media3 1.11.1／AOSP11 原始格式 JVM 對照證實舊測具會拒正常 EXO 的 `DELAY_OK`，非產品焦點故障證據。試簽目錄清理、547 B 合成工件完成。 `febe01d6` [#50596256588](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50596256588) ✅ 音訊焦點子項 **2／2**：Android 11 ARM64 轉譯，試簽 593（`bb53e528…a23a`）、助手、完整合成資料與同集進位已核；一次正常短暫搶焦點後同集停位，還焦在原位附近續播並有新進度，正常 Back 後工作階段、播放服務及焦點皆釋放。只修測具辨認標準 `DELAY_OK`，不改播放器。試簽工作區清除、單一 562 B 合成工件；實際聲響、直通、多聲道等未測，不升 P06 大列。 [#50792779266](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50792779266)（`d3ee6958`，2026-12-21 12:02:54 UTC）普通 AAC／AC-3／E-AC-3 選軌 **0／5**：Android 11 API 30 ARM64 轉譯，當輪試簽與實裝 593（`5a280103…4f12`）及助手均吻合。由 `P06_AUDIO_VIDEO_OWNER` 的唯一位置，可核對已越過已知合成初始 512 KiB 與同一集 EXO 播放前置，但尚未開啟音軌選單、沒有送選軌鍵，也未驗普通退出。獨立查證 App 以預設 ID 建立工作階段，Media3 1.11.1 的正常相容標籤有句點，而舊測具只允許英數、底線、連字號；這是可重現的身分判據限制，不是產品音軌、解碼或聲音故障。試簽工作區清除，只保留 [530 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50792779266/artifacts/17436096426)，未上傳 APK、聲音或畫面，不增加正式分數。 [`c19837e4`／#50797327921](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50797327921)（2026-12-21 12:27:50 UTC）Android 11 ARM64 轉譯、實裝同次試簽 593（`3bf4dc28…e2e`）。更正原有工作階段辨識後，確實走到同集 EXO 播放且打開原裝音軌選單；初次成對讀回未取得合格助手封包（`P06_AUDIO_HELPER_RESULT_UNWITNESSED`），尚未按任何音軌切換鍵，未證實聲音、選取後位置進位或正常 Back 釋放，**0／5**。沒有保存原始封包或視窗樹，不能判定是音軌數、焦點、視窗或封包輸出，也不判產品故障。試簽工作區清除；唯一 [532 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50797327921/artifacts/17436224397) 已下載並驗 ZIP 雜湊、單一 542 B JSON、同次 run／attempt／commit／實裝 SHA、缺少五個正式階段，與日誌吻合。正式分數不變。 [`be8848fe`／#50801810572](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50801810572)（2026-12-21 12:53:27 UTC）Android 11 ARM64 轉譯已開機，驗裝同次試簽（`acc5d4f5…080d`）。同集 EXO 已進原裝音軌選單；擴充分類後，首讀停於 `P06_AUDIO_PANEL_ROOT`：助手沒有取得可證明是本 App 的活動根視圖，尚未進入音軌列或焦點判定（不分辨根視圖暫缺、身分不符或更新時機）。**0／5**，未送切換音軌鍵、未證聲音與正常退出，不判作產品故障。試簽工作區已清；唯一 [531 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50801810572/artifacts/17439575779) 已讀原始 ZIP 雜湊、單一 JSON、身分、實裝 SHA，確認與真實步驟吻合，無 APK 或聲畫。正式分數不變。 [`69f45b01`／#50849155955](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50849155955)（2026-12-21 17:05:28 UTC）Android 11 API 30 ARM64 轉譯，當輪試簽及實裝 593（`e3a09c0b…7f4a`）吻合。先前 `PANEL_ROOT` 未證已推到 `P06_AUDIO_PANEL_DIALOG`：依同提交測具判句，已跨同集 EXO、合成媒體、目前 App 根、焦點視窗與安全幾何，尚未證標題和清單角色的對應，不能分辨哪一個節點未出現或重複。**0／5**，沒有實際送音軌選取，AAC／AC-3／E-AC-3 讀回、選後時鐘與正常退出均未驗，不能判作播放或聲音故障。現行正式 TV 三語音軌標題與測具常數一致，未用改文案或放寬判據作假通過。試簽工作區清除；唯一 [532 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50849155955/artifacts/17461495407) 已驗 ZIP 雜湊、單一 542 B JSON、run／attempt／commit／實裝 SHA 與 0 個正式證據，沒有 APK／畫面／聲音。保留舊已過的音訊焦點結果，整列分數不變。 [`bce7f405`／#50877891964](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50877891964)（2026-12-21 19:37:24 UTC）普通 EXO 音軌切換 **3／5**：Android 11 API30 ARM64 轉譯，實裝同輪試簽 593（`4133e608…2f4bd`）與助手已核對。原裝選單讀回起始 AAC，普通遙控切 AC-3、E-AC-3 都有同集新位置發佈。嘗試最後切回 AAC 時 `P06_AUDIO_PANEL_WINDOW`，未見合格的活動及焦點視窗；未證回選或正常 Back 釋放，不把測具失證當成音軌故障。只修測具合法視窗深度與原版三語音軌名稱，無播放器改動；沒驗實際聲響／直通／實體電視。試簽工作區清除，[唯一 577 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50877891964/artifacts/17473386099) 內單一 663 B v80 JSON 的身分、實裝 SHA 和三個階段已核，大列分數不變。 [`497ff403`／#50883446830](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50883446830)（2026-12-21 20:00:47 UTC）：Android 11 API30 ARM64 轉譯真開機，試簽與實裝 `d142a323…93c2` 吻合；這次又較早在合成片庫進場停於 `P05_STOCK_ROUTE_UNWITNESSED`（0／5），未讀初始 AAC、未做切回或普通返回，不能判音軌版本退化。前輪實測 **3／5** 沿用，不把新唯讀窗口保護算 Android 通過。試簽目錄已清、[僅 532 B 工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50883446830/artifacts/17475191594)；單一 542 B v80 JSON 的執行身分、實裝 SHA 與 0 個階段已核，無 APK 或圖像上傳。 [`8cb5e1d7`／#50891664852](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50891664852)（2026-12-21 20:28:43 UTC）：獨立正常 Android VIEW 音軌候選 **未執行**。Hosted 本機測具前置 `test-shape.py` 的舊路由清單檢查拒絕新寫法，尚未組包、試簽、開機或進音軌選單，不判播放故障。清理與唯一 [464 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50891664852/artifacts/17478165118) 均完成；ZIP SHA-256 `003a5ba6929a48a665e269655f4707597438821246b3d52a2421e649ad46da6b`、單一 435 B v91 JSON、同 run／attempt／提交、`RUNNER_READY`／`NOT_RUN` 和零裝機證據已核。舊片庫路徑 3／5 不變，未與 VIEW 混計。 [`083952dc`／#50893841204](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50893841204)（2026-12-21 20:54:04 UTC）：修前置後真 Android 11 API30 ARM64 轉譯開機、核同次試簽與實裝 `94d78adf…6fec`。一般 VIEW 確實取得本輪合成 MKV 的連續起始資料與同標題兩個前進播放位置。停於 `P06_VIEW_ACTUAL_EXO`：無法核定同工作階段的全螢幕／實際引擎前後條件，未開音軌選單、未切軌或正常 Back，本輪 **0／5** 不與歷史片庫 3／5 混計。產品對照：一般 VIEW 不帶投放全螢幕旗標，且正常全螢幕第一次 Back 只回詳情；不得假設所見原因為解碼器或 Android，未證畫面模式、實際聲響或直通。清理完成；[唯一 524 B ZIP](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50893841204/artifacts/17479820481) SHA-256 `525752bde65a6d2e97443f030a115e7dc390980b29a4f968e8854d4dbf20694d`，內單一 546 B v91 JSON、執行身分、裝機 SHA 與零階段均核對，無 APK／畫面；總表 32／6／31 不變。 [`f492e505`／#50906037063](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50906037063)（2026-12-21 22:03:44 UTC）Android 11 API 30 ARM64 轉譯已開機，原 TV 試包以 `5d8a1eb2…fe44` 核裝。正常 VIEW 已越過當次合成 MKV 新資料與同集播放時計的前置（不計分），但未證明 compact 播放框有可按的輸入焦點（`P06_VIEW_COMPACT_FOCUS_UNWITNESSED`），測具沒送 Center、未開音軌選單、未做普通 Back，這項仍 **0/5**。既有片庫路線先前 3/5 獨立保留，不能推論音訊故障或已通過。[同輪唯一收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50906037063/artifacts/17485425994) 為 525 B ZIP／546 B JSON，已對 run、提交、試簽 APK 與實際階段；試簽工作區已清，未上傳 APK／畫面。 [`228faf18`／#50914112010](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50914112010)（2026-12-21 22:47 UTC）普通 VIEW 音軌子項 **1／5**：Android 11 API30 ARM64 轉譯，實裝同輪試簽 `fc9b7781…0a40`；同集完整新合成 MKV 後，以 Android 正常輸入焦點與一次遙控中鍵進全螢幕，並在音軌選單讀到原 AAC。下一段等同一選單視窗時 `P06_AUDIO_PANEL_WINDOW_EMPTY`；未證切到 AC-3、E-AC-3、切回 AAC 或正常 Back 釋放，不判音訊功能壞。既有目錄入口 3／5 不混算，聲音實出、直通、實體電視與 Android 9 未驗。已清試簽工作區，唯一 [546 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50914112010/artifacts/17487653175)（單一 601 B JSON）核對同輪、attempt、提交、實裝 SHA 與一個階段；無 APK 或畫面上傳。 [`7f9252b7`／#50921856568](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50921856568)（2026-12-21 23:45:44 UTC）普通 VIEW 音軌 **4／5**：Android 11 API30 ARM64 轉譯、當輪試簽與實裝 `08a45d6d…23af`。同集全螢幕下，原 AAC 讀回、普通遙控切 AC-3、切 E-AC-3、切回 AAC，各有同集播放時鐘證據。退出階段出 `ADB_SHELL_TIMEOUT`；共用測具把這個例外映成 `P05_DISPLAY_PAIR_UNWITNESSED`，不是畫面失敗證據。未能確認哪個 ADB 子命令逾時、普通 Back 完整退出或播放服務釋放；不判產品退出故障。實際聲響、直通、多聲道、Android 9 與海信未測。試簽工作區清理通過；[唯一 578 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50921856568/artifacts/17492119386)，ZIP SHA-256 `abfc6076acd2951e557f3d1d9c4e2bd00267e1e8d3686d051b9fb732f8f03a2e`，內單一 692 B v91 JSON、執行身分、實裝 SHA 與四階段均和真實日誌吻合；無 APK、音訊或畫面上傳。整列分數不變。 ✅ [`7c9e98a3`／#50960263912](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50960263912)（2026-12-22 03:24:54 UTC，job `157320702200`，attempt 1）普通 VIEW 音軌子案 **5／5**：Android 11 API 30 ARM64 轉譯真開機，試簽及實裝 593（SHA-256 `491ed4e80ed727ce65a4a5dc664f5fe6b2a711221158eda197b95621d076a3f0`）一致。同一集真播先讀 AAC、正常遙控切 AC-3 與 E-AC-3、切回 AAC；前四步重建同次退出所需狀態，不另計。這次新增：普通 Back 先回已核縮小播放框，再正常回原首頁，兩次確認 MediaSession／PlaybackService 均釋放；原判據不降，不用退場時舊版會等逾時的 XML 讀取。同輪試簽與暫存清理通過；[唯一 579 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50960263912/artifacts/17507386346)，ZIP SHA-256 `a63bb32228b7585bffd6551240da6987e2c337d700d3ebdb6ce78d8d60272cdd`，單一 723 B v91 JSON 核對 run／attempt／提交／裝機及五項實測。未驗實際聲響、直通、多聲道輸出、Android 9 或海信，整列及正式總分不變。 |
| P07 | ⬜ | 播放控制與遙控 | `#50254973063` TV 同集 ±10 秒、續播及 Back 釋放 4/4。`#50294629368` ARM64 倍速子項 4/4：同集 1×→2×→1× 均有依速度前進的位置證據，普通 Back 釋放同工作階段。此輪用真播放器時鐘，未觸發僅供失敗用的目視時碼診斷。舊版未達標見 `#50284370903`；拖曳與其餘操作未整體驗收。 [#50632858938](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50632858938) Android 11 ARM64：正常進合成第三集、完整 MP4、同集前進、EXO 及遙控暫停位置保持已驗。未證時間條焦點，未送預覽、取消或確認，0／4，不判產品操作失敗。主機重現有一般視訊軌按鈕時測具混淆同名視圖；此次實機原因尚未獨立證明。 [#50636898379](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50636898379) ✅ Android 11 ARM64 時間條子項 **4／4**：同集暫停並真正聚焦時間條，右鍵預覽後 Back 保留原位；重開後再預覽，OK 跳轉且以兩筆發布取得真實前進，普通 Back 釋放播放器及服務。測試包匹配安裝雜湊、暫存金鑰清理、唯一 [587 B 收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50636898379/artifacts/17370334895)；不含觸控拖曳、Android 9 或海信，整列仍待完整驗收。 [`6b1708aa`／#50983773735](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50983773735) 專用媒體鍵 0／4：實裝後普通 VIEW 開啟指令回執，完整資料／同窗焦點／指定工作階段的初始組合未證，沒有送任何媒體鍵；不是既有時間條結果，也不判播放器故障。 [#50990375627](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50990375627)（`03f0b346`）補上取證分因後 **0／4**：完整新合成資料、同 Video 窗／PID、指定同片的 active MediaSession 已讀到；Android 預設媒體鍵路由未證，未送鍵，不判播放器故障。 |
| P08 | ⬜ | 字幕與翻譯 | 內封／外掛、線上搜尋下載、雙字幕、字型、手動與連動偏移、快速編輯、翻譯服務失敗。 `#50317050345` 合成外掛 SRT 在正常播放器設定未核到 EXO，未開始外掛字幕讀取或實播；不算字幕故障或成功。 `#50321890239` 已讀回正常設定的 EXO、預載關閉（1/8）；走到合成站點詳情時，剩餘時間不足 125 秒的播放守門，尚無外掛字幕播放或畫面證據。 `#50328427947` 2/8：第一集的合成 SRT 路由完成、同集處於播放；未證選第二集的焦點，沒有跨集字幕畫面證據。 ✅ `#50334459638` 合成外掛 SRT 子項 8/8：EXO／預載關閉，從第一集切第二集有新 SRT 與進度，字幕在時間窗前空白、窗內有可見字形、窗後消失，普通 Back 釋放。同列線上搜尋下載、雙字幕、字型、偏移與翻譯未完整驗。 `#50361711113` 字幕偏移已排驗，但依賴下載限流前置未過，沒有建立 APK 或執行 Android；這不是字幕偏移功能未通過，也不影響已驗外掛 SRT。 `#50367332008` 固定依賴補齊後實際上到 Android 11 ARM64；第二集、全螢幕和 EXO 前置已驗到，後續測具未證播放器控制表面，偏移 0/5。不能判定偏移功能故障。 `#50373659466` 介面測試助手的簽後驗證中止組包，本輪未開 AVD、偏移未執行；不是前次 Android 失證的重現。 `#50377622340` 原碼前置下載時無法連線 GitHub 的固定 FriBidi 上游資產；尚未真簽新版 helper 或執行偏移。 `#50378747179` 修前置後正常簽包、Android 11 ARM64 實裝。已到正常字幕鍵後的選單採證，未證字幕選單焦點（`OFFSET_TRACK_NOT_WITNESSED`），偏移仍 0/5，不推論產品字幕故障。 `#50433740068` 在舊工作流測具的文字斷言停止，未組裝或開機；不是字幕功能重測失敗。 `#50434420084` 原前置誤判已解，真裝 Android 11 ARM64；測具未辨認字幕設定（`OFFSET_SETTINGS_NOT_WITNESSED`），偏移 0/5，仍未驗。 `af60193d` [#50591197003](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50591197003) Android 11 ARM64 轉譯字幕偏移補驗 **0／5**：真開機、裝入本輪 593（`559d42e6…5d52`）；已由同集新合成片源走到 EXO 全螢幕及字幕設定，分頁移焦時未能確認結構或焦點（`OFFSET_SETTINGS_NAVIGATE_STRUCTURE_OR_FOCUS_NOT_WITNESSED`）。未證 0、正負偏移、歸零字幕字形時序或正常播放退出。只上傳唯一小型合成工件；先前外掛字幕 8／8 不變，不推論字幕功能故障。 `db44f6f8` [#50599802643](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50599802643) Android 11 ARM64 轉譯，試簽 593（`5fde38bb…af1b`）核裝。到達偏移頁條件後，沒有同時證明偏移控件（`OFFSET_SETTINGS_NAVIGATE_OFFSET_CONTROL_NOT_WITNESSED`），比上輪拆出更明確的失證位置。**0／5**：零、正負偏移、重設後的影像與正常退出未驗，不能判作字幕失效。只上傳 518 B 合成工件；沒有額外簽包清理步的獨立成功日誌。 `c57fcf5f` [#50604140462](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50604140462) Android 11 ARM64 轉譯實裝、簽入雜湊一致（7ce56ce3…3728）。 **字幕偏移子項 5／5**：同集經普通遙控驗到 0／+30.100／−30.100 秒及重設後字幕字形分別在應出現的時段顯示、前後空白且影片時計前進；普通 Back 後原 MediaSession 已不活躍或已停止，本輪反向路由已復原。不同工作階段的播放服務未獨立檢驗。既有外掛 SRT 不重測，線上搜尋、雙字幕、字體及翻譯等不從這輪推論。 只上傳一份 553 B 合成工件，未上傳 APK。 [#50628164640](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50628164640) Android 11 ARM64 已開機並裝入核對雜湊的測試包；測具重複載入使入口拒絕，未進播放或雙字幕切換，收據未完成。主機 A/B 已重現並修正測具，未計 Android 通過。 [#50630768077](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50630768077) Android 11 ARM64 已透過正常片庫取得完整指定 MKV、同集 PLAYING、讀回 EXO 與字幕預設狀態；預設畫面與獨立時鐘未取得合格的聯合證據，雙字幕選取與關閉未操作，0／4，不判產品字幕故障。有界收據和同次測試包／金鑰清理完成。 [#50634823218](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50634823218) Android 11 ARM64 已再證正常 MKV、EXO 與預設狀態。第一組取樣在確認同一全螢幕播放器窗時停止（`DUAL_DEFAULT_OPTICAL_OWNER_UNWITNESSED`），未比較字幕像素或時計，未操作雙軌切換；0／4、測試暫存清理成功，不能判字幕產品故障。 [#50639007645](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50639007645) Android 11 ARM64 已再次真裝本輪包、播指定 MKV／讀回 EXO 與字幕預設；觀測者取得合法全螢幕窗口，但未過取樣最小尺寸守門（`DUAL_DEFAULT_OPTICAL_OWNER_ENTRY_GEOMETRY_UNWITNESSED`），未開始截取或判斷字幕，未操作 Select／Off，0／4。當輪未保存實際尺寸，不把 Emulator 預設值說成實測或產品字幕故障。試簽暫存清理，唯一 529 B 合成工件。  `35578dc1` [#50648249852](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50648249852) 真 Android 11 ARM64 轉譯，試簽及實裝 `1377b9f8…bb0f`，唯讀確認實際畫幅 **640×1280／320 dpi**。同集預設單字幕的成對畫面及獨立時鐘 **1／4** 通過；字幕對話框確認正常選取第二軌，但沒有得到兩個合格的雙字幕畫面（`DUAL_SELECT_OPTICAL_GLYPH_UNWITNESSED`）；關閉第二軌及最後普通釋放未完成，試簽暫存清除，唯一 549 B 合成工件。另於主機用同版 Media3 排版及原合成畫面重現：第二軌 SRT 的 Canvas 預設內距與 TV 頂端位移累加會裁切文字。修正只移去生成 TV 第二字幕檢視多餘的底距，主字幕、明確定位、libass 與畫面判據不變；主機舊／新對照不能代替下一輪 Android 結果。  ✅ `aab3fd59` [#50651423789](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50651423789) **雙字幕子項 4／4**：Android 11 ARM64 轉譯，實際 640×1280／320 dpi，試簽及實裝 `1901a131…077f` 一致。同一合成 MKV 在預設時只顯示主字幕，正常遙控選第二軌後兩種不同字形同時出現，關閉第二軌後保留主字幕；三個狀態各用兩次同窗畫面及獨立播放時鐘核對，普通 Back 後釋放。試簽工作區清除，唯一 [580 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50651423789/artifacts/17376922534)，未上傳 APK。字型、線上字幕搜尋／下載及翻譯等仍非本次涵蓋，未把 P08 整列升級。 |
| P09 | ⬜ | 彈幕 | 搜尋、載入、開關、同步、密度、切換影片後舊請求與畫面清除。 `#50309333948` 在設定導覽停於 `STORAGE_FOCUS_CYCLE`（0/5），尚無載入、顯示或舊集清除的 Android 證據。 `#50317050345` 正常遙控已確認彈幕 Load／Auto（1/5），上輪的共用焦點卡點已跨過；測具餘時不足，沒有進到彈幕實播或跨集舊請求覆蓋。 `#50321890239` 正常 Load／Auto 再確認（1/5）；不再是先前餘時不夠，停在合成證據驗收，仍未證兩集彈幕圖像或舊回覆拒絕。 `#50328427947` 1/5：已確定第一集媒體資料在預定選集按鍵前開始請求；測具因此停止，不能算真實同集播放或彈幕有出畫。 `#50334459638` 3/5：第一集自然實播且舊查詢仍扣住，第二集正常切換實播後放出前一查詢。因目視色彩合併碼拒絕（紅色、混色或綠色幾何不符無法從本輪分開），尚未證實第二集只顯示正確新彈幕。 `#50342167985` 3/5：同樣驗到兩集實播及延遲查詢交棒。當時只有綠色像素、未達可辨識彈幕字形的門檻，且沒有收到舊集 XML 請求。不能證實彈幕顯示或完整清除，亦不是舊彈幕殘留的證據。 ✅ `#50350139634` 合成跨集子項 5/5：新一集播放進度推進，同一畫面前段無彈幕、到時只有新集字形、尾段清空；遲到舊請求沒有覆蓋，普通 Back 正常釋放。密度、完整開關與其他搜尋情境未全測。 [`8c0e08c0`／#50934614515](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50934614515)（2026-12-22 00:47:27 UTC）密度／開關／同集重開子項 **0／6**。Android 11 API 30 ARM64 轉譯、640×1280／320 dpi，同次試簽與實裝 593（`1f4be032…68d2`）核對。依同提交執行順序，已過同集合成媒體、彈幕資料與前段無彈幕的畫面／播放時計前置；預設密度的兩次合格畫面未證。此次有限記錄 `P09_MGMT_OPTICS_OBSERVATION_FULL_SURFACE` 不足以分辨視窗根節點與擷取畫布哪一層未證，不判 App 黑屏或彈幕沒畫。未操作密度、關閉頂部、重開或正常返頁與釋放，既有跨集 5／5 保留、不重計。已清本輪試簽暫存；[唯一 520 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50934614515/artifacts/17496776584) ZIP SHA-256 `3f01a70600cadd6325024601f661d8e6a24bb97bc629858b71e5b123eec47363`，內 540 B 單一 v71 JSON，核 run／attempt／提交／實裝、`ANDROID_READY／INCOMPLETE` 及零個正式階段。無 APK 或圖像上傳；正式總表仍 32／6／31，Android 9 與海信待驗。 |
| P10 | ⬜ | 外部播放、投放與畫中畫 | 外部播放器無進度／零進度返回、投放探索及中斷；系統支援時驗畫中畫、回前景與退出。 `#50385090518` Android 11 ARM64 2/7：同集完整合成影片與同窗實播成立，第一次外部選擇器流程遇 `ADB_SHELL_TIMEOUT`；未證取消、無回傳時間、明確 0／6200ms 或退出。不是已證產品返回失敗。 `#50414719082` 2/7：已越過播放畫面的空閒限制，到引擎選單並送 Other；未證系統選擇器、外部回傳或釋放。 `#50419291647` 2/7：同集持續實播，已證當前 Android 系統選擇器與兩個合成候選標籤，但可操作格形未證，沒有操作選擇器，外部播放器的返回仍待驗。 `#50424646199` 單獨補驗仍 2／7：影片實播，系統選擇器的可操作格幾何未能證實；尚未執行外部返回，不判為播放器返回功能已失敗。 `acede15f` [#50431673777](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50431673777) 2／7：同集實播不變；兩個合成候選格已通過標籤與幾何核對，標題焦點周圍的可操作分支未通過測具驗證，未送選擇器動作或驗外部回傳。 `4f700dc4` [#50547735303](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50547735303) **3／7**：首次驗到取消真實系統選擇器後原集畫面前進；第二次未證輸入焦點，尚未執行外部播放器的返回。投放／畫中畫不在該輪。 `75d8f9c6` [#50553799596](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50553799596) 單獨補驗三種返回，Android 11 ARM64 **2／6**：同集完整合成片與同視窗實播成立；選擇器有唯一 Android 輸入焦點，但不是已核格或標題，測具保守拒絕，不曾啟動外部播放器。無時間／6200／0 ms 與最後普通釋放仍未驗；前一輪取消的證據另保留，沒有新增整列通過。 `506a31ae` [#50558524985](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50558524985) Android 11 ARM64 **2／6**：整條同集正常實播成立，所得系統輸入焦點仍不符合已知標題／候選格或本輪新增的原生列表守門，因此沒有機上 Tab、候選確認或伴隨播放器。三種回傳及退出未驗成；建置前假裝置的 Tab 證據不算 Android，沒有重跑已過的取消。 |
| P11 | ✅ | 選擇 MPV 後從外部 VIEW 入口播放 | `43b49e4` ARM64 候選：EXO 改選 MPV，另開本機合成 MP4，暫停時進度超過 500 ms，續播、退出、重開仍選 MPV，再還原 EXO。非 V07 首集，不證明底層解碼器、聲畫品質或無縫熱切。 |
| P12 | ✅ | MKV 多音軌及字幕切換 | `#50140783673` Android 11 轉譯 ARM64、ARMv7 在同一廣測批次再次驗到音軌／字幕選取和重開讀回，以及 cue 前空白、期間字形、結束消失；同批亦通過獨立暫停／續播。原 `#50126118668` 也有兩 ABI 的真出畫證據。不是聲音品質或 OCR。 |
| P13 | ✅ | 緩衝取消與恢復 | `#50172858927` Android 11 轉譯兩 ABI：合成影片 GET 被延後時按 Back，同程序回首頁；放行舊資料後沒有復播，再開同一合成素材則取得新回應及前進位置，退出後停播。 |
| P14 | ✅ | 由外部 VIEW 入口播放獨立合成 MKV（ARMv7） | `43b49e4` 未加觀測候選收到開啟回執並請求新樣本；Android MediaSession 顯示指定標題且正在播放，影片頁穩定在前景及全螢幕。未驗選軌、字幕或聲畫品質。✅ `c9200b0` Android 11 轉譯 ARM64 也以指定標題、合成資料與位置前進證明 MKV 實播。 |
| P15 | ✅ | HLS 片段請求（ARMv7） | `43b49e4` 合成 HLS 服務端收到未加觀測候選的多個片段請求。只證明資料請求，不是實播。 |
| P16 | ✅ | DASH 初始化與影音分片請求（ARMv7） | `43b49e4` 未加觀測候選請求合成 DASH 的音訊、視訊初始化及分片。只證明資料請求，不是實播。 |
| P17 | ✅ | 合成 HLS 實播證據 | `#50119204814` Android 11 轉譯 ARM64、ARMv7 均以同一指定標題、前景、清單、完整分片與兩筆新發布證明位置前進。早期 ARMv7 未達標保留於逐輪紀錄。 |
| P18 | ✅ | 合成 DASH 實播證據（ARMv7） | Android 11 轉譯 ARMv7 在 `#50119204814` 首驗通過。`#50148560909` 兩 ABI 在同一批均取得前景、完整影音分片、指定標題及位置前進，補回上一輪 ARM64 未確認的發布證據。 |
| P19 | ✅ | 獨立 MKV 暫停及進度核對（ARMv7） | `#50132814244`、`#50140783673` Android 11 轉譯 ARMv7、ARM64 均完成全螢幕 D-pad 中鍵暫停、位置穩定、另按續播、位置前進。核對同一播放器與畫面，不把它當作 Android 全域媒體鍵路由通過。 |
| N01 | ❌ | 網路切換與恢復 | `#50184457866` 兩 ABI 首頁重新取得資料並顯示新分類；從正式片庫打開的合成直連 HLS，在預設 Wi-Fi 真正中斷及復原後，同一播放器繼續取得媒體、進度前進並正常停止。但 #50214352811 ARM64 再測時，片庫直連與外部 VIEW／PUSH 兩條 HLS 均在 Wi-Fi 恢復後停於 `IO_NETWORK_CONNECTION_FAILED`，沒有新 GET 或播放位置恢復；本輪首頁重新取得資料仍通過。#50220669452 ARM64 在修後窄批再驗片庫直連恢復同工作階段、位置確實前進；外部 VIEW 仍未恢復。#50224051871 ARM64 兩路在新預設 Wi-Fi 回來後皆恢復同工作階段與進度；驗到舊 HTTP 請求的完整媒體回應，沒有新 GET。`#50228380794` 首頁與外部 HLS 再次通過；片庫 HLS 在新 Wi-Fi 回來後雖收到完整媒體，仍顯示 `IO_NETWORK_CONNECTION_FAILED`、未見播放位置恢復。`#50234817076` 窄補再測仍同樣：新 Wi‑Fi／舊媒體回應、無新 GET，片庫播放器仍未離開錯誤。`#50241174727` 同片庫 HLS 子項 7/7：原播放器的 prepare 返回、原工作階段實際繼續，但先前未達標保留，不能當穩定性已修。實體 Wi-Fi／有線、DNS、閘道及權限限制未驗。 同網路連播 A→B 的原產品狀態機在 API30／28 Java 倍身能重現 B 被拒；現行版本同 14 情境共 114 項、真 loopback 與假 Android 18／18 過，未再執行 Android。Hosted 的 Wi‑Fi 回來可獲新 Network，不能當作同 Network 的機上證據。 |
| N02 | ⬜ | HTTPS、憑證與錯誤提示 | 一般可信來源可讀；憑證失效、名稱不符或降級須拒絕，畫面及錯誤記錄不得暴露來源。 [`59e179bf`／#50901346740](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50901346740)（2026-12-21 21:19 UTC）Hosted 工具前置未過，Android **未執行**：[465 B 唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50901346740/artifacts/17481526294) 為 `RUNNER_READY / NOT_RUN / PRIOR_STEP_FAILED`；舊兩個工具檢查沒分原因，不能判為 TV 憑證問題。 [`e65590b7`／#50902569607](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50902569607)（2026-12-21 21:39:27 UTC）直接重用已封存的合成 H.264，不需 FFmpeg；Android 11 API 30 x86_64＋ARM64 轉譯實際開機、同次 stock TV 試簽 APK 校驗 `1dac2503…161fd`。普通 VIEW 的**不可信合成憑證拒絕子案 3/3**：伺服端收到憑證拒絕訊號、同窗顯示通用錯誤且無來源、普通 Back 回原首頁並確認播放工作階段與服務釋放。[580 B 唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50902569607/artifacts/17481638561)（686 B JSON，校驗同 run、commit、APK 與三個日誌標記）；只上傳去識別回執，試簽工作區已清。可信正常 HTTPS、Android 上的過期／名稱不符／降級以及所有日誌的遮蔽都尚未驗；不視為整列通過，Android 9 與海信仍待驗。 **TV 錯誤快照防露源修正（本機實證）**：原 TV 產生的 JSON 會保留原始媒體位址、例外自由文字，Media3 的格式摘要也可含來源提供的 ID、標籤與額外資料。TV 專用生成層改成去除這些原文、保留結構化錯誤碼、時計、解碼器與常用 MIME／編碼家族等技術值；既有正常播放、TLS 判定及非 TV 源碼不改。`python3 -I -B scripts/media-source/test-tv-playback-log-private.py` 可重跑真 Java 方法投影；原版對照／TV 修正各 50 個實際 JVM 判據通過，含正常媒體類型、截短／多層例外、去來源與數值不丟失，另 2 個來源形狀負對照拒絕。36 份真產品來源投影逐位元對比只改生成的 `PlaybackLog.java`。這是快照範圍，不宣稱整體 Logcat、第三方輸出、Android 或真來源 TLS 已驗，不改正式分數。 |
| N03 | ✅ | 合成標記的日誌檢查 | `43b49e4` ARM64 觀測版：這輪合成直播、點播標記未出現在受檢的 Android 日誌。非所有資料與錯誤路徑的保證。 |
| N04 | ⬜ | 長時間穩定性與資源 | 長播、反覆換台與背景往返，失敗後恢復；量測記憶體、執行緒、描述符、播放實例及服務是否回收。 ✅ `#50357992180` 短循環合成子項 7/7：同一 TV 程序一次點播暖機及四次普通點播，實際播放並從正常 Back 回原首頁、工作階段釋放；這段安定採樣未見超出限定門檻的上升趨勢。不等同長時間、全部資源回收或實機證據。 [#50735543712](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50735543712)（`ce30e766`）真 Android 11 ARM64 轉譯續播 **3/3**：普通 VIEW 進同版 593，收到完整 276 秒合成片，同片同窗口／工作階段，以獨立客體時計核對持續前進至少 4 分鐘；正常 Back 回原首頁，兩次確認 MediaSession 與播放服務不在、沒有遲到媒體請求，反向路由及試簽工作區皆清理。試簽與安裝 APK SHA-256 一致（`6cab5cd4…2ec3`）。唯一 [565 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50735543712/artifacts/17411500161)，未上傳 APK、實際畫面或聲音。不同於既有短循環，不重計；未驗真正畫面品質、聲音實出、資源長期趨勢、實體待機或海信，N04 整列仍待驗。 |

<a id="tv-evidence"></a>

## 分層測試證據：不替代整機驗收

### Android 11 獨立元件（`43b49e4`）

| 編號 | 狀態 | 對照組 | 實際結果 |
|---|:---:|---|---|
| I01 | ✅ | 原生 x86_64 核心 | B03、D09 探針和單取版本共 3/3，均回報 26.11.9；最小啟停後兩個本機監聽器均釋放。不是 UI 儲存測試。 |
| I02 | ❌ | 轉譯 ARM 核心 | 同樣三項，ARM64 在首次 JNI 回傳前收到 SIGILL，ARMv7 收到 SIGSEGV。連只讀版號都失敗，不能推論為草稿資料錯誤或實體 ARM 必然崩潰。 |
| I03 | ✅ | 原生 x86_64 獨立 Binder 服務 | 使用候選的服務原始碼及真實 JNI。綁定、啟動、兩次檢查、拒絕過期操作、停止、再啟動、解除綁定與釋放監聽器均有回執。 |
| I04 | ✅ | 服務程序內觀測 | 首次 JNI 呼叫前確認只有一條 Java HandlerThread。跨停止與再啟動，19.637 秒內 156 次均為同一物件及執行緒 ID；銷毀後 23 次均未再見。 |
| I05 | ✅ | Java 與作業系統執行緒交叉核對 | 以首次 JNI 前確認的執行緒身分比對，51 份狀態快照均有效。Linux 同名工作項由 1 增至 8，不代表有 8 條 Java HandlerThread。僅獨立服務通過，非 ARM 整機驗收。 |

### 主機回歸（以下是分項檢查，不能相加當 App 通過率）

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

## 逐輪紀錄（時間為 UTC+8）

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
| 2026-12-15 | 廣測前置中斷 | 測試控制連線逾時，沒有 Android 分項回執。復原後另跑下一輪，不列為 App 功能未通過。 |
| 2026-12-15 | `43b49e4` ARMv7 候選：獨立 MKV | ✅ Android 11 模擬器開機、未加觀測候選安裝、指定影片起播與全螢幕（P14）。❌ 未取得暫停進度證據（P19）。⬜ 未定位選單，未執行音軌或字幕切換（P12）。 |
| 2026-12-15 | `43b49e4` ARMv7 候選：HLS 與 DASH | ✅ HLS 多片段、DASH 影音初始化與分片請求（P15、P16）。❌ 兩者均未同時驗到指定標題與播放狀態，未證明實播，也未定位產品故障（P17、P18）。 |
| 2026-12-15 | `43b49e4` 廣測範圍 | ⬜ 模擬器待機與網路切換只收到 MP4 請求，未通過播放前置，未送待機或飛航操作。全程合成，未測真實片源、原生 ARM 或實體電視。 |
| 2026-12-16 03:17 | `fb513a7` [#49622191055](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49622191055) | ✅ 同一 Hosted job 建置並核對一次性 ARM64 測試包、Android 11 API 30 轉譯開機、安裝、首頁、HLS 開啟與前景，並送完清單和至少兩個片段。❌ 兩次指定標題的播放狀態有回讀，但位置前進未能確認（P17）；回執不能區分前進太少、跳幅異常或速率不合。⬜ 本輪未測 ARMv7、DASH、MKV、真實來源、實體電視。測試包與金鑰未上傳；僅留合成回執。 |
| 2026-12-16 08:13 | `944dd38` [#49678766858](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49678766858) | ✅ 冷 Hosted Runner 同 job 建置、核對與安裝一次性 ARM64 測試包；Android 11 轉譯候選通過首頁及 HLS 實播（P17），包含指定標題、前景、合成清單、至少兩個完整分片及位置前進（`POSITION_ADVANCED`）。⬜ 本輪未測 ARMv7、DASH、MKV、真實來源或實體電視。測試包與金鑰未上傳，私有暫存已清，唯一附件是核過的合成 JSON 回執。 |
| 2026-12-16 08:32 | `ab3e5d2` [#49681627647](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49681627647) | ✅ 同 job 冷建置、核 APK 身分後安裝、Android 11 ARM64 轉譯首頁、HLS 再通過；DASH 取得影音初始化與分片、同標題播放和位置前進。❌ MKV 正式開啟、前景及資料已確認，未在時限內取得第二筆新位置發布，不判定產品無法播放。⬜ 音軌、字幕、ARMv7、真實來源、實體電視未測；測試 APK 與臨時金鑰清除步驟成功，唯一附件為合成 JSON 回執。 |
| 2026-12-16 08:38 | `1716b56` [#49685178859](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49685178859) | ⬜ 修後媒體複測在編譯前取 `org.jupnp.android` 遇官方 HTTP 429，沒有重試，未建置或簽署 APK、未開 Android、未取得任何新播放或選軌證據。唯一合成回執核對為 `RUNNER_READY / NOT_RUN`。 |
| 2026-12-16 08:48 | `41714b4` [#49686788800](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49686788800) | ✅ 只驗依賴的 Hosted Runner 已讀取並核對兩顆原版 jUPnP checkout；未重新向 Maven 請求這兩顆。❌ 編譯依賴第 3 項 `org.jupnp.support` 返回供應端找不到輸入（回執分類 HTTP 404／410），停在 2／122；835 個 Maven 條目和 17 項媒體 metadata 未執行。⬜ 沒有建包、簽署或 Android，不改測試項狀態。 |
| 2026-12-16 | `c5e3015` [#49764515223](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49764515223) | ✅ 既有 Hosted Runner 的只驗依賴分支：編譯 122／122、Maven 835／835、媒體 17／17；未建包或啟動 Android，不計 App 驗收。 |
| 2026-12-16 | `e254346` [#49766767042](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49766767042)、`170eea8` [#49769100737](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49769100737) | ⬜ 第一輪在合成素材工具的簽署索引準備中止；第二輪改讀與驗證固定的自製合成資料，不再需要 APT，後續在編譯依賴收到官方 HTTP 429。兩者皆未建 APK 或開始 Android 播放。 |
| 2026-12-16 18:23 | `c9200b0` [#49771294336](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49771294336) | ✅ GitHub Actions 同 job 冷建置、核對並安裝 5.9.3 ARM64 臨時測試包；Android 11 API 30 轉譯首頁及 HLS、DASH、MKV 實播均取得指定標題、資料和位置前進；MKV 暫停／恢復亦皆通過。❌ MKV 音軌與字幕選擇未達驗收，原因待定位；⬜ 未執行字幕顯示、ARMv7、真實來源與實體電視。批次 `INCOMPLETE`，不改既有 22／69 通過數；清除測試包與金鑰，官方附件只含校驗通過的 635 B 合成回執。 |
| 2026-12-16 18:42 | `5b534ea` [#49777716303](https://github.com/rileyaaa/FingMi-Xray/actions/runs/49777716303) | ⬜ 只選定 Android 11 ARM64 合成 MKV 選軌，隔離 Runner／KVM 前置通過；下載已鎖定的 Gson 依賴收到官方 HTTP 404 與 `Retry-After`，未重試。沒有建包、簽署或啟動 Android；v7 唯一合成回執 `RUNNER_READY / NOT_RUN`，無安裝、測項或觀測。P12/P18/P19 與 22／69 通過數維持不變。 |

| 2026-12-17 23:50–23:51 | `625f7fb` [#50093465222](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50093465222) | ✅ Hosted 依賴專項讀到使用者補入且大小／SHA-256 完全相符的原版 Gson 2.15.0；編譯依賴 122／122、Maven 835／835、媒體 metadata 17／17。未建包、簽署或啟動 Android，不能計入 App 測試數。 |
| 2026-12-18 00:10–00:11 | `2fad9ca` [#50094214781](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50094214781) | ✅ 同 job 冷建置 ARM64 5.9.3 測試包，Android 11／API 30 官方 x86_64 映像以 libndk_translation 安裝與實播 MKV；指定標題、片段請求及位置前進通過。✅ 實際切換音軌並重新開啟選單回讀選取狀態（`AUDIO_SELECT`／`AUDIO_READBACK VERIFIED`）。❌ 測試助手關閉音軌選單未取得證據（`CLOSE:NO_MATCH`），後續字幕入口仍見音軌選單（`TRACK_WRONG_SURFACE`），因此字幕選擇／回讀未執行，尚不能判定產品字幕缺陷。⬜ 未驗字幕實際顯示、聲音輸出、Android 9、原生 ARM 與海信。整批仍 `INCOMPLETE`，22／69 不變；測試包／金鑰清除，唯一附件為核過的合成 JSON 回執。 |
| 2026-12-18 00:37–00:38 | `b6f1dd8` [#50098995466](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50098995466) | ✅ 同 job 冷建置與安裝 ARM64 593，Android 11／API 30 轉譯實播 MKV、音軌實際切換＋重開選單回讀、字幕實際選擇＋重開選單回讀、兩個選單關閉全部通過；整個窄批次 `VERIFIED_MKV_TRACKS`，測試助手等待視窗與收尾修正已由真正 Android 驗證。⬜ 字幕畫面渲染仍 `NOT_RUN`，不是完整 P12；未驗聲音輸出、Android 9、原生 ARM 或海信。APK／金鑰清除成功，附件只含合成回執。 |


### 2026-12-18：真 Android 批次與剩餘卡點（UTC 12-17）

- ✅ `#50099635359` Android 11 官方 x86_64 映像的 ARM64／ARMv7 翻譯執行：TV 安裝、冷啟動、三次返回、背景 5／30 秒、休眠後返回、非法 Xray 草稿拒絕、TV 二維碼視窗顯示與取消、三組合成 MP4 播放／暫停／續播、直播首台取得素材且進度前進。這不是原生 ARM 電視或聲音驗收。
- ❌ 同一輪 Xray 離線檢查及最小設定保存會重啟程序：ARM64 `SIGILL`，ARMv7 `SIGSEGV`。尚未證明第一個失敗原生呼叫，不以翻譯器出現在堆疊就宣稱環境問題。後續只以固定離線向量定位載入、版本、驗證與信任判斷邊界。
- ❌ 同一輪直播切台：ARM64 取 UI 樹未成功；ARMv7 首次方向鍵後沒有符合條件的新頻道播放證據。測試流程已改用擁有者／焦點穩定證據及明確 D-pad 輸入，禁止無證據追加第二次方向鍵。尚待 Android 再驗。
- ✅ `#50098995466` 的 ARM64 MKV 音軌／字幕選取、重開讀回與關閉皆已通過。
- ❌ `#50104023808` 再驗時 MKV 正常播放、字幕選取／讀回通過，但音軌選取後重開前目標判據變動，拒絕計分。字幕實際出畫因此仍為未測；不把前一輪通過當作這輪完成。
- 未測：Android 9 同產物相容性、真聲音、真實路由、長播與海信實機。正式整體清單仍為 22／69，不以本機替身或僅原生診斷加分。

### 2026-12-18：原生崩潰邊界與字幕證據把關（UTC 12-17）

- `#50109015948`：Android 11 轉譯雙 ABI 的 Java `go.Seq`／`Bridge` 類初始化返回；VERSION 第一個原生呼叫即崩潰，CHECK／TRUST 也在各自入口後崩潰。ARM64 為 `SIGILL / SI_TKILL`，ARMv7 為 `SIGSEGV / SEGV_ACCERR`。類初始化返回不等於 Go 非同步 runtime 全部初始化成功。診斷流程完成而非整機通過，回執仍 `INCOMPLETE`、正式項目不加分。
- 字幕測試輔助程式的獨立紅隊重現：重複的可見控制層會使唯一 ID 查找回空，舊判據可能誤接受畫面。已改為任何可見控制層皆拒絕，兩張證據須相同視窗、影片節點與範圍；拍攝前後另核實際 PID、前景與時間。真 Java 入口合成測試 8／8，既有關閉及導航各 14／14；沒有放寬像素判準，也沒有修改產品。此修補仍須下一輪 Android 實測。

### 2026-12-18：ARM64 字幕實際出畫（UTC 12-17 17:28）

- ✅ `#50109720576`、來源 `9217756`：真 Android 11 ARM64 翻譯執行的音軌選取與讀回、字幕選取與讀回全過；固定合成片的 cue 前空白、cue 期間字形、cue 結束消失均有連續時序證據，回執 `VERIFIED_MKV_VISUAL`。截圖只在 guest 記憶體處理，不匯出畫面。
- ✅ 同一輪真日誌首次明確顯示 `AUDIO_REOPEN BUFFERING`，約 0.56 秒後 `PLAYING_RECOVERED`，未重送選軌操作。這解釋本輪同一會話暫態，不把前輪沒有記錄的狀態硬說成已確認。
- 待回歸：`ec96a5f` 新增的同窗／同 PID／控制層隔離判據；未驗 ARMv7 字幕、聲音品質、Android 9 與海信。字形判據不是 OCR 內容辨識。

### 2026-12-18：補強判據後再次通過（UTC 12-17 17:46）

- ✅ `#50114575217`、來源 `c962d26`：帶 `ec96a5f` 的同視窗、同影片節點／範圍、拍攝前後同 PID 及無控制層條件，在真 Android 11 ARM64 翻譯執行再次完成全套 MKV 選軌與字幕出畫，回執 `VERIFIED_MKV_VISUAL`。同一會話選音軌後約 0.49 秒由 BUFFERING 恢復 PLAYING，未重送選軌。
- 已通過本輪的輔助 APK 與臨時簽章皆依原有清理路徑移除；沒有建立 Release／Tag 或公開 APK。
- 未通過：Xray VERSION／CHECK／TRUST 的首次原生呼叫仍崩潰，未把診斷 job 成功算產品成功。直播導航修補僅本機條件驗證通過，尚未帶入 Android。
- 未測：ARMv7 選軌與字幕、Android 9 同產物、真聲音、真實路由與海信。總表仍維持 22／69；ARM64 子項進展在 P12 分列。


### 2026-12-18：Android 11 雙 ABI 實播回歸（UTC 12-17 18:15–18:22）

- ✅ `4d9e2ae` [#50119204814](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50119204814)：同一 Hosted job、官方 API 30 x86_64 轉譯 ARM64／ARMv7，兩份 593 測試 APK 核對雜湊後安裝。兩 ABI 均通過 TV 清單／冷與暖啟動、D07 真正換台與退出、各三輪 D08 MP4 暫停／續播、HLS 與 DASH 實播。MKV 兩 ABI 都完成音軌及字幕選取與重開讀回。
- ❌ MKV 差異：兩 ABI 的畫面子試驗已完成選軌，但未通過 cue 前空白條件，未進 cue 出現／消失。獨立暫停試驗的 ARM64 未見第二筆新播放位置，ARMv7 已見位置前進卻未送暫停鍵。這些回執不足以判定播放器暫停或字幕渲染本身出了故障。
- ⬜ 測試未執行 Xray 離線檢查、儲存或原生診斷；前述 Xray 失敗仍未修復。未執行 Android 9、實際聲音、真實來源、原生 ARM 或海信。回執仍為 `INCOMPLETE`：窄批次 12／16 組通過，正式清單只新增 P18，為 23／69。測試包、臨時金鑰與測試輔助 APK 未發布。

### 2026-12-18：雙 ABI 字幕出畫驗證（UTC 12-17 18:43–18:52）

- ✅ `2bf4b5a` [#50126118668](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50126118668)：Android 11／API30 官方 x86_64 轉譯 ARM64、ARMv7，均通過 D07 實際切台與退出、D08 三組 MP4 暫停／續播、HLS、DASH。雙 ABI 的 MKV 均通過音軌／字幕選取、重開讀回、cue 前空白、期間字形及結束消失。窄批次 14／16 組，正式清單新增 P12 為 24／69。
- ❌ MKV 獨立暫停／續播仍未驗成：雙 ABI 均能取得兩筆位置前進，但未證明 Android 全域媒體鍵會路由到這次播放，測試未送任何暫停或續播鍵。不能推論播放器收到按鍵卻不能暫停。批次 `INCOMPLETE`，一次性 APK／金鑰未發布、測試包已移除。
- ⬜ 沒有真聲音、真實片源、Android 9、海信原生電視或 Xray 儲存重驗。先前 Xray 原生呼叫的失敗仍未修復。

### 2026-12-18：雙 ABI 電視遙控暫停／續播（UTC 12-17 19:22–19:31）

- ✅ `c359818` [#50132814244](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50132814244)：Android 11／API30 官方 x86_64 轉譯 ARM64、ARMv7 再次通過 D07 直播切台、三組 D08 MP4、HLS、DASH。兩 ABI 首次同輪確證全螢幕 D-pad 中鍵暫停、播放位置維持、第二次中鍵後續播且位置前進。正式清單新增 P19，為 25／69。
- ❌ 這輪字幕子試驗 ARM64 選軌／讀回完成，但取得畫面前已超過 cue 前空白時窗；ARMv7 先停在位置發布不合條件。本輪未驗成字幕畫面，仍保留 `#50126118668` 兩 ABI 的實際出畫紀錄。VOD 兩 ABI 已讀取設定／首頁內容，但都未找到指定片卡，沒有進詳情或選集；不能推論產品順倒序或第 2 集播放失效。
- ⬜ 沒有重測全域媒體鍵路由、Xray 儲存、真實片源與聲音、Android 9 或海信實機。v10 為窄範圍 14／18 組通過，整批 `INCOMPLETE`，未發布測試包或臨時金鑰，測試包已清。


### 2026-12-18：雙 ABI 暫停與字幕在同批實測（UTC 12-17 20:01–20:13）

- ✅ `0ba825b` [#50140783673](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50140783673)：Android 11／API30 官方 x86_64 轉譯 ARM64、ARMv7，在同一批通過 D07、D08、HLS，以及 MKV 全螢幕 D-pad 暫停／續播、音軌／字幕選取回讀、前段空白／期間字形／結束消失。ARMv7 DASH 實播也通過。新版合成字幕片給選軌操作預留更長的前段，未放寬畫面、擁有者或時序核對。
- ❌ ARM64 DASH 確認前景及合成素材完整請求，但位置發布未合判準（`POSITION_PUBLICATION_INVALID`）；較早該 ABI 的真實播證據仍保留。雙 ABI VOD 均看到正確合成來源與「點播」入口，但單次觸碰沒有得到目錄已開啟的回執（`VOD_CATALOG_NOT_OPEN`），沒有重送或進詳情，順倒序與第 2 集仍未測。
- ⬜ 此次 15／18，整批 `INCOMPLETE`，正式清單 25／69 不變。測試包已清、未發布。Android 9 同產物、海信、聲音、實際片源及 Xray 儲存仍未驗收。

### 2026-12-18：雙 ABI DASH 回歸與 TV 分類入口（UTC 12-17 20:42–20:55）

- ✅ `f281f2a` [#50148560909](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50148560909)：Android 11／API30 官方 x86_64 轉譯 ARM64、ARMv7，同批通過 D07 真實新台請求與播放、各三組 MP4、HLS/DASH、MKV 電視 D-pad 暫停／續播，以及音軌字幕選取回讀、前段空白／期間字形／末段消失。
- ✅ 兩 ABI 的 VOD 都經實際方向鍵確認「點播」焦點，按中鍵後開啟目錄、收到新的合成分類回應並找到該分類的指定片卡。❌ 單次片卡觸碰後未同時收到詳情畫面與新回應；尚不能判定是觸碰未送達、畫面未開或回應未取得，未執行順倒序及第 2 集。
- ⬜ 16／18 個窄測分組通過，正式清單維持 25／69，非整機驗收。Android 9 同產物、海信、真實片源／聲音與 Xray 儲存仍未驗收。未發布測試包，臨時簽章及雙 ABI 測試包已清。

### 2026-12-18：雙 ABI 遙控片卡與詳情進入（UTC 12-17 21:18–21:21）

- ✅ `4006b46` [#50156276045](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50156276045)：Android 11／API30 轉譯 ARM64、ARMv7。僅驗 TV APK 與合成 VOD；兩 ABI 都以方向鍵移至指定片卡後按一次中鍵，看到詳情頁並收到新的詳情回應。ARM64 另外讀到初始分集順序及播放方向。
- ❌ 兩 ABI 後續都停在 Android 介面樹快照不可用（`UI_DUMP_UNAVAILABLE`）；未取得順倒序或第 2 集實播證據。A02 兩 ABI 通過，VOD 完整項兩 ABI 均未達標。不能把這個測具卡點當作產品排序故障。
- ⬜ 正式清單 25／69 不變；沒有重跑前批影音、Xray、Android 9 或海信。測試包和一次性金鑰已清，沒有發布。

### 2026-12-18：雙 ABI 詳情初始畫面讀回（UTC 12-17 21:47–21:49）

- ✅ `5b3ca53` [#50162365795](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50162365795)：Android 11／API30 轉譯 ARM64、ARMv7。兩 ABI 通過 TV APK 核對、遙控打開指定詳情、新詳情回應，及初始分集順序與播放箭頭的直接讀回。相比上一輪，ARMv7 也實際讀到了順序與箭頭。
- ❌ 下一次讀取停在 `VOD_DETAIL_OWNER_CHANGED`，未取得順倒序或第 2 集實播結果。當時同一拒絕碼同時涵蓋真正的 App Window／PID 與每次呼叫的無障礙連線 ID，不能由本輪回執判定是哪一項，也沒有可據以確認產品重啟的證據。
- ⬜ 正式清單 25／69 不變。A02 兩 ABI 通過，VOD 完整項兩 ABI 均未達標；未重跑前批影音。未測 Xray、Android 9 或海信，測試包與臨時金鑰已清，沒有發布。

### 2026-12-18：雙 ABI 片庫順倒序及第 2 集實播（UTC 12-17 22:12–22:15）

- ✅ `f6a6deb` [#50166438545](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50166438545)：Android 11／API30 官方 x86_64 轉譯 ARM64、ARMv7，TV APK 核對及遙控片庫測試同輪 **4／4**。兩 ABI 都選中指定片卡、取得新的詳情回應，讀回初始箭頭／集數、反向／還原、倒序／還原，再選第 2 集，取得新的指定 MKV 回應及同一播放工作階段的前進位置。ARM64 新增 V11，正式清單 **26／69 已通過、4 未達標、39 未測**。
- ✅ 兩 ABI 均實際觀察到無障礙連線重新註冊，但原 App Window／PID 不變；單次取樣仍在同一無障礙視窗比對兩次。前輪混合的擁有者拒絕碼拆開後，沒有把連線重新註冊當成 App 重啟。回執 `VERIFIED_TV_CATALOG_ONLY`，不是整機驗收。
- ⬜ 未重跑前輪影音、未驗真實片源／聲音、Xray 儲存、Android 9 或海信。測試包及臨時金鑰已清，未發布。

### 2026-12-18：緩衝取消、背景播放及 Wi-Fi 中斷（UTC 12-17 22:44–22:55）

- ✅ `96978c3` [#50172858927](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50172858927)：Android 11／API30 轉譯 ARM64、ARMv7。同程序在緩衝時 Back 回首頁，舊回應釋放後沒有復播；再開合成媒體取得新資料及實際前進位置，退出停播。P13 新增通過。
- ✅ 兩 ABI 直接點播關閉背景設定後，經正常桌面返回同一活動、同集同進度，快速返回沒有重置；Back 回片庫後原 PlaybackService 與 MediaSession 均釋放。開啟背景時兩 ABI 都在桌面量到新發布與實際位置前進，ARM64 回原集及退出均過。❌ ARMv7 開啟背景的返回停在 `BG_PROGRESS_UNCONFIRMED`，不因在桌面續播就算返前景通過；沒有測代理工作執行緒或監聽器釋放。
- ❌ 兩 ABI 播放路徑實測 AVD 沒有預設網路且播放器停滯，Wi-Fi 回來也確認；當時媒體新請求、傳回和播放位置合併成一個判準，`RECOVERY_PLAY_CLOCK_UNWITNESSED` 無法定位是哪一步。首頁子試驗讀到配置與初始首頁 HTTP，未見指定卡片就停，沒有切換其首頁網路。
- ⬜ 本批 **7／12**，正式清單 **27 通過、6 未達標、36 未測**。未重跑上一輪點播或 Xray，未測 Android 9、海信、實體網路或聲音；測試 APK 與臨時金鑰已清，未發布。

### 2026-12-18：首頁 Wi-Fi 復原與背景續播再驗（UTC 12-17 23:16–23:24）

- ✅ `b861cfa` [#50178674442](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50178674442)：Android 11／API30 轉譯 ARM64、ARMv7。同一首頁經歷沒有預設網路到 Wi-Fi 回來，不重開程式即重新取得內容並發布新分類。兩 ABI 的開啟背景播放亦驗成：桌面上的新位置、回到原集進度及 Back 後正常釋放服務和播放工作階段均過。
- ❌ 外部直接 HLS 兩 ABI 均看到 Wi-Fi 回來；先前掛起的舊連線分片在服務端寫完，但沒有新 GET，MediaSession 之後仍為 ERROR，未驗成續播。這能區別「連線回來／服務端完成傳送」與「產品續播」，但未取得原始播放器錯誤型別或證明客戶端用過該分片。
- ⬜ 窄批 **6／8**。正式清單 **27 通過、5 未達標、37 待完整驗收**，X14 的直接播放子項已過，仍需驗代理 worker／監聽器；未重跑 P13、背景關或原生路徑。Android 9、海信、實際聲音、實體網路未測。測試包與臨時金鑰已清，沒有發布。

### 2026-12-18：片庫直連點播 Wi-Fi 恢復（UTC 12-17 23:56 至 12-18 00:05）

- ✅ `b51b566` [#50184457866](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50184457866)：Android 11／API30、x86_64 AOSP 轉譯 ARM64 和 ARMv7。兩 ABI 各 4 項，全批 **8／8**：安裝和 TV 入口、同一首頁復原後重新取新分類、配置型直連點播復原、背景開啟時續播與返回及正常 Back 釋放。
- ✅ 點播從片庫選擇合成 HLS，不從外部 VIEW／PUSH 送入。Wi-Fi 失去預設網路、原播放器停滯；回來後既有請求中的完整新分片才傳送，同一集、同一播放工作階段重新取得兩筆前進位置，最後正常退出。兩 ABI 均沒有新 GET：證明這條直連工作流程通過，不證明新的一次 prepare 已被呼叫。獨立主機合成驗證（不是 Android 實播）則驗到同一合法播放嘗試只可重啟一次，拒絕過期、已切集、失焦與 TLS／憑證錯誤。
- ❌ 外部 VIEW／PUSH HLS 的前一輪實際 ERROR 保留。正式清單仍 **27 通過、5 未達標、37 待完整驗收**；N01 和 X14 完整範圍尚未驗收。未跑 Xray、實體網路、Android 9 或海信。本批測試包與臨時金鑰已清，未發布。

### 2026-12-18：歷史續播首次實播（UTC 00:23–00:26）

- ✅ `17cd76b` [#50189382152](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50189382152)：Android 11 轉譯 ARM64／ARMv7 的 TV 入口，以及兩邊從片庫開第 2 集、驗新素材與同一 MediaSession 的非零播放位置。
- ⬜ 真 Android 批次 **2／4**。兩邊停在 `TV_HISTORY_MEDIA_KEY_ROUTE_UNWITNESSED`，當時尚未退出或重開，因此不能判定歷史持久性。接續測具改走電視本來的 Back 與同一播放工作階段的位置讀回，不使用全域媒體暫停鍵。正式清單不變。

### 2026-12-18：正常 Back、程序重開後從最近觀看續播（UTC 00:45–00:49）

- ✅ `9ea17a2` [#50192696766](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50192696766)：Android 11／API30、AOSP x86_64 轉譯 ARM64 及 ARMv7。TV 入口與歷史續播各兩 ABI，全批 **4／4**。
- ✅ 兩 ABI 都由片庫選播第 2 集，到非零位置後用普通 Back 將播放交回原片庫、再回首頁；同一安裝的舊程序停止並啟成新程序，未清除 App 資料，首頁「最近觀看」仍正確顯示這集。以一次 D-pad 確認重新取回新詳情與新媒體，第一筆有效位置已在離開前的時間附近，往後仍前進；退出後播放工作階段釋放。未使用前一輪無法查證的全域媒體暫停鍵。
- ⬜ 此證據是單一合成片庫的歷史續播，不涵蓋收藏、刪除或跨站點／設定檔；正式清單仍 **27 通過、5 未達標、37 待完整驗收**。未讀寫 Xray 功能、手機版或用戶真實來源，Android 9、海信及實際聲音未測。本批測試包與臨時金鑰已清，未發布。

### 2026-12-18：播放器切換首輪實播（UTC 01:19–01:23）

- ✅ `eed1cf9` [#50197095012](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50197095012)：兩 ABI 的 TV 入口通過（本批 **2／4**）；Android 11 轉譯 ARM64／ARMv7 都播放指定第 2 集，從該 App 的遙控操作進入全螢幕。
- ⬜ 兩 ABI 首次切換關鍵步停在 `TV_ENGINE_SWITCH_NO_NEW_MEDIA_OR_POSITION`。該測具還沒獨立讀回目前引擎，也無法分辨是沒有新輸送、沿用媒體快取、沒有新時鐘、或其他原因；不是 MPV 成功或確定的產品故障。接續需驗實際引擎、傳送種類及新播放狀態三者。主機的實際乾淨 TV 狀態轉交原始碼另有 7／7 合成控制驗證（含非預設速度、音量／靜音、暫停、舊 owner 失效），不是 Android 音畫結果。總清單不變。

### 2026-12-18：第一次實際讀回 MPV（UTC 01:42–01:46）

- ✅ `c3785b3` [#50201131225](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50201131225)：Android 11／API30 轉譯 ARM64、ARMv7，批次仍 **2／4**。兩邊由 TV 片庫播放第 2 集，遙控選 MPV，再開選單讀回確實在 MPV；伺服器有同一集的新 GET 與完整傳送，Android 工作階段也報 PLAYING。
- ❌ 兩邊 Android 工作階段未提供對應片庫標題，無法用這個工作階段確認同一集的位置；未走到 MPV 暫停及切回 EXO。TV 的 MPV 包裝層原先未公布 `COMMAND_GET_METADATA`，而釘定的 Media3 1.11.1 在缺這個唯讀能力時會發空的工作階段中繼資訊。這輪修正只公布既有當前媒體的讀取能力；未改寫標題、沒有降低實播判準，修正尚待 Android 驗證。
- ⬜ 正式清單仍 **27 通過、5 未達標、37 待完整驗收**。本批測試包與臨時金鑰已清，未發布；沒有跑 Android 9、海信或 Xray 原生路徑。

### 2026-12-18：MPV 標題已恢復，續播位點實測回退（UTC 02:12–02:16）

- ✅ `5cd4c19` [#50204567281](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50204567281)：Android 11／API30 轉譯 ARM64 與 ARMv7，均從 TV 片庫播放第 2 集、遙控選到 MPV，系統工作階段報 PLAYING 且讀回同一集標題。上一輪缺失的標題已恢復。
- ❌ 正確標題下兩 ABI 的第一筆新 PLAYING 位置都低於輸入時間允許的下限；`TV_ENGINE_PLAY_POSITION_REWOUND`。批次依然 **2／4**，未跑到 MPV 暫停或切回 EXO。根因追到 TV 的 HTTP DataSpec 在 mpv 首輪判斷時沒有檔長，直接回覆不可 seek。修正候選只對有非零進度的 HTTP 直連片，在原 App 資料源上做可取消的 1 位元組 Range 查證；無有效範圍仍照原本順序串流能力處理。單位元組回覆不列入實播。主機控制源驗證成功不等於 Android 已通過。
- ⬜ 正式清單 **27 通過、6 未達標、36 待完整驗收**；測試 APK 和臨時金鑰已清，沒有發布，未跑 Android 9、海信或 Xray 原生路徑。

### 2026-12-18：修復跨核心切換位置與暫停接續（UTC 02:38–02:42）

- ✅ `643cbb9` [#50208589705](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50208589705)／job `154847150937`：Android 11／API30 Google APIs x86_64、ARM 轉譯。ARM64、ARMv7 均核對已裝 TV 測試包版本、ABI、SHA-256 及 TV 入口；兩 ABI 的 A02、P03_ENGINE 共 **4／4**。此輪唯一附件為 464 位元組的合成文字回執 ZIP，未上傳 APK。
- ✅ 從 TV 片庫啟動同一第 2 集，遙控切 MPV 後讀回真正選用的引擎及時鐘，收到新媒體，位置沒有回退且繼續前進。MPV 暫停維持位置；用同樣選單切回 EXO 後仍是同集、同位置、暫停；另按續播才前進，普通 Back 後停止播放並釋放工作階段。兩個 ABI 各完成一輪。
- ⬜ 這輪只跑跨核心切換子項與入口，不覆蓋軟硬解、實際音量／靜音、畫面重建、Android 9、海信、真實來源或代理路徑。正式清單仍是 **27 通過、6 未達完整驗收、36 待驗**，不把這一個子項視為整列通過。測試包和臨時金鑰不作發行，測試包已確認移除。

### 2026-12-18：整批停在依賴前置，Android 未執行（UTC 02:46）

- ⬜ `346bda0` [#50212010624](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50212010624)／job `154858587391`：既有 TV ARM64 合成驗收入口已選中，隔離前置通過，但固定的 `okhttp-jvm-5.5.1.jar` 取件收到 HTTP 429，沒有重試時間，也沒有重試。未組裝簽署 APK、未準備 Android、18 個場景均未執行。
- ⬜ 工作日誌的回執為 `NOT_RUN / RUNNER_READY / PRIOR_STEP_FAILED`。沒有新的 App 失敗或通過；正式清單維持 **27 通過、6 未達完整驗收、36 待驗**，前批雙 ABI 播放切換結果不受影響。
- ✅ 另以當前 TV 原始碼重跑主機 EPG 投影：補齊舊測具中缺失的 TV UI 替身後，UTC、台北及紐約共 **594／594**，包含視窗失焦不搶焦、已顯示節目表清空、換台清掉上一台的數字提示。故意令投影搶焦／遺留數字，新增判據各抓到 18／3 個錯誤；這不是 Android 實播或實機結果。
- ✅ 子源補進的原版 OkHttp JAR 已用兩份既有鎖確認：963,622 位元組、SHA-256 `4039527b…f1047`。主機以真檔重跑 compiler 和 Gradle 的 checkout 路徑，兩者皆在禁止網路時取得相同 bytes；另補官方 Apache-2.0、MPL-2.0 聲明和來源，內含的 PSL 資料可由固定上游檔逐位元組還原。這只解除這一個取件阻塞，尚非新的 Android 實測。


### 2026-12-18：Android 11 ARM64 TV 廣測（UTC 03:26–03:44）

- ✅ `14e9230` [#50214352811](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50214352811)／job `154866314041`：鎖定的原版 OkHttp 同時從 checkout 供應編譯器與 Maven；完成 TV 雙 ABI 建置及一次性測試簽章。本輪 Android 11／API30 Google APIs x86_64 與 `libndk_translation` 實際開機，只安裝及實測 ARM64，核對版本與 APK SHA‑256 `dbdddc98b76ecdace8e7c71f1843e8278bf5db4e118705ff26d52ddfbd08cd33`。
- ✅ **14 項通過**：A02 TV 入口；A03–A07 的本輪首頁回返、5／30 秒背景、喚醒與設定入口；D07 一鍵切台、D08 MP4；HLS／DASH 實播；MKV 控制、多音軌與字幕畫面；片庫排序、第 2 集及重開程序後歷史續播；緩衝取消與重開；首頁復網；背景播放關／開。
- ❌ **3 項未達標**：收藏未取得首頁正確遙控焦點（`TV_KEEP_FOCUS_DID_NOT_MOVE`），即使此前送過收藏操作，也沒證明是否存入或可刪。外部 VIEW 和片庫直連 HLS 均能先播放、觀測到預設網路失聯及 Wi-Fi 回來，但只有舊請求的分片在服務端完成傳送，沒有新 GET，播放器報 `IO_NETWORK_CONNECTION_FAILED` 且位置未前進。這不是只有外部 VIEW 才失敗，也不抹掉 #50184457866 的先前成功。
- ⬜ **1 項未跑**：本輪剩餘時間不夠跑跨核心切換 `P03_ENGINE`；#50208589705 的雙 ABI 切換 **4／4** 獨立保留。Android 9／海信、真人聲音、真實來源、實體網路、跨裝置手機輸入及 Xray 原生路徑也都沒跑。
- ⬜ [唯一附件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50214352811/artifacts/17192947132) 為 635 位元組的合成回執 ZIP（單一 904 位元組 JSON）；校驗身份、APK 與逐項日誌一致，終態 `INCOMPLETE_BATCH`。測試包和金鑰已清，沒有上傳 APK 或發版。18 項分項不等於完整驗收，正式清單維持 **27 通過、6 未達標、36 待驗**。


### 2026-12-18：收藏與兩條 HLS 路徑回歸（UTC 04:09–04:14）

- ✅ `35ea67f` [#50220669452](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50220669452)／job `154887163890`：API30 Google APIs x86_64、ARM64 轉譯，確實開機並安裝同輪已核 APK（`b78b17b2…5d8b3`）。本輪 **2／4 通過、2 項未達標，沒有跳過**，只跑 TV 入口、收藏、外部 VIEW 與片庫 HLS。
- ✅ TV 入口及片庫直連 HLS 通過：初播後預設 Wi-Fi 真正中斷，回來後舊請求完成資料傳送。同一集、同一播放工作階段的新時間前進，正常 Back 後停止。沒有觀測到新的 GET，因此不把它當作建立新連線的證據。
- ❌ 外部 VIEW 初播、斷線與 Wi-Fi 回來都有證據，但仍報 `IO_NETWORK_CONNECTION_FAILED`，未有新 GET 或前進位置。收藏這次已能開到收藏頁，不再卡在上輪首頁焦點；但未取得同一片名和站點的卡片（`TV_KEEP_ADDED_CARD_MISSING`），不能判定未存、也沒有重啟／移除證據。
- ⬜ [唯一附件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50220669452/artifacts/17194381517) 547 位元組 ZIP 僅含 595 位元組合成 JSON；首次、源碼、安裝 SHA 和逐項日誌均相符，收到清理回執。Android 9、海信、實際聲音、代理與真人來源仍沒跑，正式清單維持 **27 通過、6 未達標、36 待驗**。

### 2026-12-18：片庫及外部開啟的 HLS 均恢復（UTC 04:38–04:42）

- ✅ `22be7d` [#50224051871](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50224051871)／job `154898191666`：API30 Google APIs x86_64、ARM64 轉譯，開機、同輪安裝與 A02 通過；測試 APK `e0edf19a…0c0831`。**4 項有結果：3 通過、1 未達標、0 未跑**。
- ✅ 片庫直連與外部 VIEW／PUSH 合成 HLS：確實播放前進、Android 失去預設 Wi-Fi 時播放器進 ERROR，預設 Wi-Fi 恢復為新 Network，原請求完整媒體回應送達，同一工作階段恢復位置前進，普通 Back 停播。**不等於有新 GET 或新 HTTP 連線**，也不等於實體路由、DNS 或海信已驗。
- ❌ 收藏：`UI_DUMP_UNAVAILABLE`，尚無該輪實際收藏新增、重開或刪除證據；也不能由此判定產品沒有保存。
- ⬜ [唯一附件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50224051871/artifacts/17195491589)：540 位元組 ZIP 只有一份 586 位元組 JSON；第一次嘗試、checkout、APK SHA、逐項日誌與清理均已核。Android 9、實體海信、真實聲音與代理／真人片源未驗。正式清單仍為 **27 通過／6 未達標／36 待驗**。

### 2026-12-18：廣測前置斷言攔下，Android 沒有執行（UTC 04:49–04:51）

- ⬜ `5b81aa6` [#50227480264](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50227480264)／job `154909349355`：依賴與合成工具前置通過；第 11 步舊隔離測具對此廣測 scope 仍要求 `RuntimeMaxSec=1500`，實際是已限定的 `1620`，在編 App 及 Android 啟動前停止。
- ⬜ [唯一附件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50227480264/artifacts/17195947569) 的 457 位元組 ZIP 只有一份 419 位元組 JSON，核對為 `NOT_RUN / RUNNER_READY / PRIOR_STEP_FAILED`、APK 未安裝，19 項全未執行；不算產品故障、不更改正式清單。
- ✅ 本機使用同一門鈴重現舊測具唯一錯誤，再按實際 acceptance、followup、一般回歸及純媒體分別核對原有隔離與上限，完整重跑同一 YAML 第 11 步通過。這是測具修正，正式執行上限與產品未改，未計入 Android 通過數。

### 2026-12-18 13:29｜ARM64 功能廣測：同輪驗出收藏，也留四項未達標

- [#50228380794](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50228380794)／job `154912276503`／`70cf411`：雙 ABI 測試包在本輪組裝；裝入實際測項的只有同輪 ARM64（SHA-256 `d1a8b5923e9bc3d8cba32898bf4ad865a74f8274eb816a8e2d113c37ad4a374d`）。Android 11 API 30、x86_64 Google APIs 轉譯，開機完成、清理生效；不是原生 ARM 或實機。**19 項：15 通過、4 未達標、0 未跑**。
- ✅ 通過：A02 啟動、A03–A07 的本輪暖啟動／返回／設定子項，V06 收藏新增／重啟保留／同片同站詳情／移除再重啟，D07 遙控切台，D08 MP4、HLS／DASH 實播、MKV 暫停續播及音軌／字幕出畫、點播詳情、歷史續播、P13 緩衝取消、首頁復網重取、外部 HLS 原播放復網、背景開啟續播及釋放。外部 HLS 驗到完整既有 HTTP 媒體回應與原工作階段位置前進，沒有新 GET。
- ❌ 片庫 HLS：Android 預設 Wi-Fi 確有中斷、恢復成新 Network，原媒體回應已讀完、無新 GET，原播放器仍是 `IO_NETWORK_CONNECTION_FAILED`、未前進。背景關閉：播放已暫停持位，返回時未證進度（`BG_PROGRESS_UNCONFIRMED`）。節目表：未取得遙控打開清單的畫面（`GUIDE_LG_LIST_NOT_WITNESSED`），後續畫面／圖示不算驗過。EXO↔MPV：已看到同集切到 MPV、不回退並暫停，切回 EXO 缺少全螢幕返回回讀，不能算已恢復播放。
- ⬜ [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50228380794/artifacts/17197987445)：642B ZIP，僅 938B JSON；第一次嘗試、checkout、安裝雜湊、19 項終態、實際日誌及 test APK 清理均一致。此輪不做有效 Xray 原生檢查、真實來源、可聽輸出、實體 Wi-Fi／有線、Android 9 或海信驗收。全表仍 **27 通過／6 未達標／36 待驗**，不把局部結果加進已通過列。

### 2026-12-18 14:10｜只補四項：節目表、雙向核心切換成功

- [#50234817076](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50234817076)／job `154933162143`／`79e79b3`：Android 11 API 30 Google APIs x86_64＋ARM64 轉譯，同輪安裝 SHA-256 `5df2b327f6d91a04b1a8264738238619b4a4424ea5b61e7b276ae51461594bd9`。只驗開機安裝門檻和先前四個未達標項，**3 通過、2 未達標、0 未跑**；沒有重跑上一輪已驗的收藏或整套媒體。
- ✅ A02。L06（4/4）：遙控從確定的同台打開節目表，讀到完整 XML 和預期當前／下一節，台標有相符圖檔回應；Back 保留同台，再退出停止。圖檔回應不等於畫面像素，慢回覆、跨午夜及時區仍待驗。P03（11/11）：同一第 2 集 EXO→MPV 確實切換、原位置不倒退；暫停後 MPV→EXO 維持原位置暫停，按續播才進度前進，Back 釋放。不是音效、解碼模式或實際音畫品質。
- ❌ N01 片庫 HLS（5/7）：確認預設 Wi‑Fi 斷掉、回到新 Network，已收完整原本的媒體回應但沒有新 GET，仍為 `IO_NETWORK_CONNECTION_FAILED`，未見同一播放工作階段時鐘回復。X14 關閉背景（3/7）：真正暫停且停位；回前景後後續位置更新超出播放時鐘合理範圍（`BG_OFF_RETURN_POSITION_JUMPED`）。此證據不判定影像內容跳到哪裡，也不算續播穩定。
- ⬜ [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50234817076/artifacts/17199658371)：553B ZIP、單一 612B JSON；已核第一次嘗試、checkout、安裝雜湊、同輪五項終態與清理。不推論到 Xray、真實片源、Android 9 或海信。正式表仍 **27 通過／6 未達標／36 待驗**，驗過的子項與未驗條件分開。

### 2026-12-18 14:53｜只查片庫復網與背景關閉回前景

- [#50241174727](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50241174727)／job `154953870488`／`d15c90d`，第 1 次。Android 11 API 30 Google APIs x86_64＋ARM64 轉譯。一次性診斷版已裝入 SHA-256 `f93fad4b206c0d4b93f5b3dcb6e70169fcb37e5ac8881c5335622e4134d052a2`；僅執行安裝門檻及兩項補驗，**2 通過／1 未達標／0 未跑**。不是正式 APK 或實機。
- ✅ A02 與 N01 片庫直連 HLS（7/7）：Android 確認沒有預設網路、回到新的 Wi‑Fi，原媒體請求收到完整回應、沒有新 GET；同一播放器的 `prepare` 已返回，且播放位置確實前進，正常 Back 停止。先前同入口有通過也有失敗；這輪不能證明先前已修或已穩定。
- ❌ X14 關閉背景（3/7）：正常暫停並停位；回前景後仍為 `BG_OFF_RETURN_POSITION_JUMPED`。合成畫面時間碼未能獨立見證（`X14_OPTICAL_UNWITNESSED`），所以不推論影片畫面確實跳位，也不當成只誤報。
- ⬜ [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50241174727/artifacts/17201699814) 上傳成功，574B ZIP，已獨立讀回單一 649B JSON，run／commit、APK、終態及兩項定型診斷均與同一作業的 Android 日誌相符。已見測試 APK 清理。正式表維持 **27 通過／6 未達標／36 待驗**，不計入真片源、Android 9、海信或未驗的 Xray 路徑。

### 2026-12-18 15:26｜正常測試包：背景關閉回前景通過；數字鍵未發出

- [#50245689577](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50245689577)／job `154968661812`／`f485c5a` 第 1 次，API 30 x86_64＋ARM64 轉譯。正常 App 測試包（沒有前輪 App 診斷投影），一次性簽章，裝機 SHA-256 `72969a2714cc7d672ba30efcb1b103811b0214c3cc57ae3bbbfa1c350fcdca34`。功能證據為 **2 通過／0 產品未達標／1 未執行**。
- ✅ A02；X14 OFF（7/7）：第 2 集正常暫停持位、回同集同位置、快速返回、正常 Back 到片庫及播放服務釋放，這輪沒有再見跳位。不是產品已修的證據，先前未達標仍保留；本輪也沒有獨立的光學故障分類。
- ⬜ L05 台號：`NUMERIC_SCOPE` 在送出 1、2、短按 OK 之前拒絕；隔離行程沒有環境中的 GitHub 嘗試次數，原測具未使用同輪已驗回執。原 receipt 將此早退列 `ASSERTION_NOT_MET`，實際完成階段為 0/5，不算產品失敗。
- ⬜ [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50245689577/artifacts/17203579049) 已獨立核對 543B ZIP、577B JSON、第一次嘗試、checkout、裝機 SHA、分項與測試包清理。正式表仍 **27 通過／6 未達標／36 待驗**，沒有發布或計入真片源、海信及 Android 9。

### 2026-12-18 16:02｜正常測試包：數字切台已證實，退出與遙控跳轉未完成

- [#50249270405](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50249270405)／job `154980392448`／`beda308` 第 1 次。Android 11 API 30 x86_64＋ARM64 轉譯；正常 ARM64 App、一次性測試簽章，裝機 SHA-256 `273556f1d2a0c3a1cc8eb36dc2b9493d7a122514a8935c54dde73c39346e3f4d`。ARMv7 有建置，這輪未裝入或執行。
- ✅ A02 測試包安裝與 manifest 門檻已驗；不是冷／暖啟動全項驗收。
- ❌ L05 台號（4/5）：原台播放中；實際進入 `12` 並短按 OK；新台媒體在 OK 放鍵後、可自動進台的時間前才要求並完整收到；同一個 App 播放視窗在指定新台的播放位置持續前進。正常 Back 後未取得「已回首頁且停止」的證據（`NUMERIC_NORMAL_EXIT_UNWITNESSED`），不可據此判定切台失敗或產品無法退出。
- ⬜ P07 遙控跳轉：已開始但未完成（0/4）。測具以 `ValueError` 中止，沒有快轉／倒退按鍵或進度證據，實際原因未定，不算產品結果。
- [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50249270405/artifacts/17206408332) 已獨立校驗：544B ZIP 內單一 556B JSON（SHA-256 `51c7f20c5e17fc1b98948d443db0a33e64bc4aa94d8270c5c01aca2259230ff3`），首次執行、原始碼、裝機雜湊、終態與 Android 日誌一致，測試包已清理。正式整表仍 **27 通過／6 未達標／36 待驗**。沒測真片源、Android 9 或海信實機，沒有發布。

### 2026-12-18 16:36｜正常測試包：台號正常退出、點播左右鍵跳轉均通過

- [#50254973063](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50254973063)／job `154999176819`／`fcf71dc` 第 1 次，Android 11 API 30 x86_64＋ARM64 轉譯。正常 ARM64 App（未加入診斷投影），一次性測試簽章，裝機 SHA-256 `f143c89832495dbf99fe36329514b409ddce84871da212097d9f330ad7fbe7b4`。ARMv7 有建置，未裝入或執行；不等於真 ARM 或實體電視。
- ✅ A02 測試包安裝與 manifest 門檻。
- ✅ L05 台號（5/5）：原台在播，按 `1 → 2 → 短按 OK`，指定台的媒體請求在放開 OK 後、可自動切台的時間前發出，隨後收到完整媒體，新台的播放位置亦前進；台名列消退後，用一次 Back 回首頁並確認停止。
- ✅ P07 左右鍵跳轉（4/4）：第 3 集的獨立媒體要求完整送達；同一集單按右鍵約 +10 秒、單按左鍵約 −10 秒，兩次各有後續 Android 播放位置前進的證據；正常 Back 經過詳情畫面後釋放播放。未證倍速、拖曳、邊播邊緩衝等其他組合。
- [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50254973063/artifacts/17209176640) 已獨立校驗：513B ZIP 內單一 559B JSON（SHA-256 `6184d2e88a72cc72524eddc0d3e31553ae84712f327d3fb20af508eb26f1e374`），與輪次、原始碼、裝機雜湊、三項結論、清理日誌一致。**本輪 3 通過／0 未達標／0 未跑；整表仍 27 通過／6 未達標／36 待驗。** 沒有測真來源、Android 9 或海信實機，沒有發布。

### 2026-12-18 17:13｜正常測試包：上下集、VP9／HEVC 通過；AV1 首段畫面未證實

- [#50259830341](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50259830341)／job `155015441504`／`b214286` 第 1 次。Android 11 API 30 x86_64＋ARM64 轉譯；正常 ARM64 App、一次性測試簽章，裝機 SHA-256 `ba961fca31b42c0d274ca025021a7ef9b91a4dae61b677635599a8cf2752c48c`。ARMv7 有建置，未裝入或執行。
- ✅ A02 測試包安裝與 manifest；V10 上／下一集（4/4）：第 2 集真播放，正常遙控下一集到第 3 集，取得新媒體完整內容並見播放前進；上一集回第 2 集，正常恢復播放及退出釋放。
- ✅ P05 VP9、HEVC（各 4/4）：兩種合成媒體各自有完整內容、正確片名及播放狀態；在同一播放窗看見兩個不同的預期畫面，並獨立確認播放時間前進及正常退出。沒有證明實體裝置的硬體解碼或實際音訊。
- ❌ P05 AV1（1/4）：完整媒體、正確片名及 PLAYING 已驗，首段畫面資料不足（`CODEC_PALETTE_EARLY_UNWITNESSED`）。後段畫面及該項正常退出未驗，不據此推斷 AV1 不支援或有產品缺陷；整個測試包稍後已清理。
- [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50259830341/artifacts/17210749779) 為 539B ZIP、單一 598B JSON（SHA-256 `a4739e7c1ff44d3a49bd6b0151f206dd045462776590880153b63232b98c0efc`）。已獨立核對輪次、原始碼、裝機雜湊、Android 階段與清理；先前主機假 ADB 同名事件不計。**本輪 4 通過／1 未達標／0 未跑；正式整表 27 通過／6 未達標／36 待驗**，P05、V10 是部分覆蓋，沒有發版、真來源、Android 9 或海信實機結果。

### 2026-12-18 17:48｜片庫首頁已見；翻頁焦點及 AV1 畫面未達標

- [#50265909677](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50265909677)／job `155035753357`／`158cdd4` 第 1 次。Android 11 API 30 x86_64＋ARM64 轉譯，正常 App 與一次性測試簽章，ARM64 裝機 SHA-256 `d17d032aeddcacc6d6a1a79b08c32f6468ce96668f0fc1443a5aa3ef71cdb4a6`。ARMv7 有建置，未裝入或執行。
- ✅ A02 測試包安裝與 manifest。
- ❌ V02 分頁（1/4）：第一頁完整回應、首批卡片及焦點已見；送出後續方向鍵，但未取得新焦點判據（`V02_FOCUS_MOVE_UNWITNESSED`）。不判定 App 無法翻頁；第二頁、空終頁及正常返回未驗。
- ❌ P05 AV1（1/4）：完整媒體、片名及 PLAYING 證實；測具在看到早段時鐘後啟動擷取，同一播放窗的樣本未符合預期固定色塊（`PALETTE_EARLY_CAPTURED_PATTERN_NOT_RECOGNIZED`）。這區分了「樣本未匹配」與「完全沒擷取」，但沒有同步證據定位取樣當下的媒體位置，也不能推論 AV1 不支援。後段畫面及該項正常退出未驗。
- [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50265909677/artifacts/17213897441) 是 526B ZIP、單一 558B JSON，SHA-256 `b5766fafc82e95f21c9363e3ba2c4f7d6ffdccc571b9929b85feb872d40f255b`。已獨立核對輪次、裝機雜湊、固定診斷與清理；排除上機前的主機演練。**本輪 1 通過／2 未達標／0 未啟動；正式整表仍 27 通過／6 未達標／36 待驗。** 未重跑通過的 VP9、HEVC、上下集、台號與左右跳轉；不含真片源、Android 9、海信或發布。

### 2026-12-18 18:17｜分頁焦點未讀回；已校時的 AV1 首段畫面仍未匹配

- [#50271500744](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50271500744)／job `155054799074`／`57d978c` 第 1 次。Android 11 API 30 x86_64＋ARM64 轉譯；正常 ARM64 App、一次性測試簽章，裝機 SHA-256 `b08bd7d415649b9e261dbbd45ba81df004660bb8cdbf62ac60089d776acdcf43`。ARMv7 有建置，未裝入或執行。
- ✅ A02 測試包安裝與 manifest。
- ❌ V02 分頁（1/4）：頁一完整回應、精確卡片及焦點已見；發出方向鍵後沒有收到可用的同窗焦點讀回（`V02_POST_KEY_READBACK_UNAVAILABLE`），不是已證焦點不動。另以同版分類程式及本機框架替身重現：正常移到第 2 列會隱藏標頭，舊測具因而拒絕已移動的焦點。第二頁、空終頁與正常返回仍未驗。
- ❌ P05 AV1（1/4）：36 秒合成片完整送達，片名與 PLAYING 比對通過。至少一筆同窗擷取由 Android 開機時計與同段播放狀態夾住，但畫面未符合首段預期色塊（`PALETTE_EARLY_CAPTURED_PATTERN_NOT_RECOGNIZED`）。排除「只有時間過了卻未擷取」作為該筆原因，仍不能據此判播放器不支援 AV1。後段畫面、單項正常退出未驗。
- [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50271500744/artifacts/17217031341) 為 526B ZIP、單一 558B JSON（SHA-256 `2bdc4a935106970c24ab42634df5f8be11775048747bb57599bb12b808700541`）。輪次、原始碼、裝機雜湊、測項與卸載均已交叉核對。**本輪 1 通過／2 未達標／0 未啟動；正式整表仍 27 通過／6 未達標／36 待驗。** 沒有發布、真片源、Android 9 或海信實機結果。

### 2026-12-18 18:43｜自然續集與末集停止通過；分頁和兩種 RTSP 仍待驗

- [#50275113976](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50275113976)／job `155066935671`／`7719c5d` 第 1 次。Android 11 API 30 x86_64＋ARM64 轉譯；正常 ARM64 App、一次性測試簽章，裝機 SHA-256 `cdd118326264e74512b8709d341234b31c74f065135c766b5460d0f5173c571d`。ARMv7 建置、未裝入。
- ✅ A02 安裝與 manifest；V10 自然續集（5/5）：以正常遙控選第 2 集後不再下指令，起播及近尾已驗；自動取得第 3 集新素材、核對新片名及兩筆有效前進位置。最後一集自己停止，普通 Back 釋放播放。無實際聲音、跳片尾或單集循環證據。
- ❌ V02（1/4）：首頁與精確焦點已見。兩次分離的測試助手讀取結果出現不同的無障礙窗號（`V02_CONTENT_WINDOW_REPLACED`），而外層 Android 活動窗及應用程序檢查沒有報更換。讀不到後續有效焦點，不能說 App 視窗已換或翻頁功能故障。
- ❌ RTSP 與 RTSPT（各 0/3）：停在 `RTSP_DETAIL_NOT_READY`，未取得詳情的選集判據，沒有按該集、RTSP 資料或播放進度證據。本輪無協議層結論，主機 FFmpeg 僅是獨立對照。
- [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50275113976/artifacts/17218801957) 為 550B ZIP、單一 636B JSON（SHA-256 `fc1e6bc2e2d173c4149db5561f4615aa9fe22ae904dfc45d85d8dc18706fbf43`）；與當輪 APK、逐項 Android 日誌及卸載一致。**本輪 2 通過／3 未達標／0 測項未開始，兩種 RTSP 僅開始準備、未進實播。正式整表仍 27 通過／6 未達標／36 待驗。** 不含真片源、Android 9、海信或發布。

### 2026-12-18 19:14｜分頁通過；兩種 RTSP 尚未送出，AV1 分引擎未完成

- [#50279453489](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50279453489)／job `155081707093`／`5661ff2a` 第 1 次。Android 11 API 30 x86_64＋ARM64 轉譯；正常 TV 產品、一次性測試簽章，裝入 APK SHA-256 `4e6fe9f13870f321e7a25dab99a4b4963b033f6521383130875b7840c1e15ed5`。ARMv7 只建包，未裝機驗收。非實體 ARM 或海信。
- ✅ A02，V02 分頁 4/4。精確首／次頁卡片與回覆，三次返回宣告的空終頁未新增頁面請求，正常 Back 回原首頁。只結分頁子項，不代替篩選、刷新等完整 V02。
- ❌ RTSP／RTSPT 各 0/3：`RTSP_CASE_SCOPE`。遠端測具把 v25 常數傳給 v26 收據，先於選集與連線即拒絕。協議播放仍是未驗，不定性為產品錯誤。
- ❌ AV1／EXO 3/6，確認普通設定及實際引擎、同片內容送入、同集標題／PLAYING；時窗內已有樣本但不符預期顏色。後段畫面及該測項的正常退出未驗。❌ AV1／MPV 1/6，只證已選 MPV 設定；把送達與工作階段合查的起播判據未達，實際引擎、畫面及正常退出未驗。不能把設定值當作播放成功，也不能推說兩個引擎都無法解碼。
- [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50279453489/artifacts/17219024238) 為 550B ZIP、單一 660B JSON（SHA-256 `824d55f27b5925147487544cded1777067748507172bd26a505176c98daec0b0`）；當輪身分、裝機雜湊、順序及測包清理與日誌相符。**本輪 2 通過／4 未達標／0 測項未開始。兩個協議實播及 AV1 未到的子階段仍未驗；正式 69 列 27 通過／6 未達標／36 待驗不變。**

### 2026-12-18 19:44｜真選了 RTSP 片集但尚未播；雙站收藏已證持久

- [#50284370903](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50284370903)／job `155098430502`／`13b2ad6d` 第 1 次。Android 11 API 30 x86_64＋ARM64 轉譯；普通 TV 測包，裝機 SHA-256 `fd8c843dfdf8aa9f870975144120a96b28d41d89290afe4cadb8639c192844c1`。本輪只裝 ARM64，另有 ARMv7 建包，未驗實體。
- ✅ A02 安裝。❌ RTSP／RTSPT 各 1/3：選第 2 集已證，伺服器沒有成功送出 DESCRIBE 回覆；SETUP、RTP、播放與釋放未證。本機已重現這兩種直接網址共用的 type-1 自動解析錯誤。TV 修正只在既有普通直連且沒有明示解析、DRM 或指定路徑時去掉該推定；實際 Android 協議仍待驗。
- ❌ V06 跨站 2/4：兩個同名／同原始 ID 的不同站點均可收藏，重啟仍在。第一次開卡沒有取得預期的詳情視窗；未驗該站新詳情或僅移除一站。❌ P07 倍速 1/4：1× 的同集與位置前進成立；同一工作階段報 2× 後位置增量未達 2×，目前不能分辨實際播放速率與工作階段位置量測。未驗其後還原與退出。
- [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50284370903/artifacts/17223030913)：536B ZIP／單一 626B JSON，SHA-256 `a49551670bb7760da45732dced3a83fd42f60cd1d4e553892928f65a2502de7d`。與當輪身份、裝機 SHA、各階段及清理一致。**本輪 1 通過／4 未達標／0 測項未開始；正式 69 列仍為 27 通過／6 未達標／36 待驗。**

### 2026-12-18 20:19（台北）：TV 片庫直連與同畫面編碼對照

- [#50289886526](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50289886526)／job `155117079986`／`7528ea2a` 第 1 次。實際為 Android 11／API 30 x86_64＋`libndk_translation`，ARM64 裝入未加觀測、一次性簽章測試包，SHA-256 `4e88cf92bb3aaf706341f1c8b6f53416935ccf74df5a68bfdef9edbd47306882`，114,872,521 B；ARMv7 只組裝簽名，沒跑。
- ✅ 通過 4 項：A02；直連 RTSP 3/3；直連 RTSPT 3/3；H.264＋EXO 6/6。前兩種串流都實選第 2 集、新 RTP 和同集位置前進，普通 Back 釋放；H.264＋EXO 兩段真畫面和播放前進，退出也釋放。
- ❌ 未達 3 項：AV1＋EXO／H.264＋MPV 各 3/6，已讀完整媒體、同集 PLAYING、實際引擎，沒有首段圖形證據，因此後段與該項正常退出未證。AV1＋MPV 1/6，新檔完整送達，但只觀察到 App 所有的 BUFFERING，尚無同集實播或實際引擎證據。比較組的失敗不證明是編碼器或環境。
- ⬜ 本批未跑 0/7。實體 ARM／海信、Android 9、真來源、原音與受保護路徑不在本輪。測試包已移除；[唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50289886526/artifacts/17226485116) 564 B ZIP／704 B JSON，SHA-256 `b3ad068bbe286d79a0c50558925977400371bee18d69a7448b595f8f47975b00`。這些是部分大項的子測試，整表仍 27 通過／6 未達標／36 待驗。

### 2026-12-18 20:45（台北）：直播備援線、跨站收藏與倍速

- [#50294629368](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50294629368)／job `155133116110`／`a84d9bfd` 第 1 次。Android 11／API 30 x86_64＋`libndk_translation` 實際開機及安裝 ARM64 TV 試包，114,872,521 B，SHA-256 `2e19f30192ef825b50004defa1ca833513c2cdc80ee149a799324a4cf84f5383`；ARMv7 只組裝簽名，沒跑。
- ✅ 通過：V06 跨站收藏 4/4（同名同原始 ID 仍各自保存、重啟仍分開、北站只讀北站資料、刪北並重啟後仍能開南）；P07 倍速 4/4（同集 1×、切 2×、切回 1× 各有匹配位置時計，Back 釋放），沒有把播放速度欄位或影像診斷單獨當作通過。
- ❌ 未達：L04 同台備援線 1/5。主線確實收到資料並播放前進；未證控制啟動，尚未驗到備援線。舊測具的搜尋時限短於正常資訊條最長顯示時間，已以本機負對照重現時序衝突並補守門；不能據此斷定那一次的確切失敗原因，也未當作韌體故障。
- ⬜ 本批未跑 0/3；Android 9、海信實體、真來源與原音不在本批。測試包已移除；[唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50294629368/artifacts/17227112108) 525 B ZIP／558 B JSON，SHA-256 `e5ff26559e3a208233804c1a313131f1a2692b84f2d250dff1168d5981228fc1`。這些是子項，整表仍 27 通過／6 未達標／36 待驗。

### 2026-12-18 21:19（台北）：備援線控件與三個編碼／引擎邊界

- [#50299120360](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50299120360)／job `155148347163`／`5f45c2e3` 第 1 次。Android 11／API 30 x86_64＋`libndk_translation` 真開機並安裝原版 ARM64 TV 試簽包，114,872,521 B，SHA-256 `bb92a91adda6d31fb408404952d6847cc986860b5dd3438c344089dd7803ae43`。ARMv7 只組裝及試簽。
- ❌ L04 備援線 1/5。主線同台確實前進；線路控件可見，但精確標籤、可操作性及位置的聯合條件未證，未確認送出切線或收到備援媒體。不推論標籤必然遺失。
- ❌ AV1＋MPV 硬解偏好 3/9。從正常 H.264 看見硬解偏好已選、同集播放前進；AV1 完整媒體已送，目標工作階段只見緩衝，未確認 AV1 實播或解碼器。兩次 AV1 平台查詢未宣告此測件格式，不代表所有設備都不支援。
- ❌ AV1＋EXO、H.264＋MPV 各 3/6。均有完整媒體、同集 PLAYING 及正確引擎讀回，早期畫面未符正式判據。小區域附帶觀察：EXO＋AV1 非預期圖樣，MPV＋H.264 偏暗；不是整畫面、實體 TV 或新產品根因的證據。
- ✅ 試驗包及本次測試檔已移除。正式子項 0 通過／4 已測未達／0 未跑。唯一[合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50299120360/artifacts/17229339610) 553 B ZIP／641 B JSON，SHA-256 `46518966af3989d2072a3f8d499f4e464f08defd101e843083d9417e5168ec22`；Android 9、海信實機仍未做。整表仍為 27 通過／6 未達標／36 待驗。

### 2026-12-18 21:46（台北）：過去節目回看並自動回直播；本機儲存尚未進權限頁

- [#50304419295](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50304419295)／job `155166359281`／`22b67c34` 第 1 次。Android 11／API 30 x86_64＋`libndk_translation` 真開機，安裝原版 ARM64 TV 試包，114,872,521 B、SHA-256 `6ffca13811a61e2d2f0b5df1bef721aa44311a0cbe3e9ca39bbf1617e71424be`；ARMv7 只組裝試簽。
- ✅ L07 回看基本路徑 5/5：原直播開始並進展，普通遙控在節目表選已播節目，收到新的合成回看資料且位置前進，播完自動向原直播取得新的資料並前進、正常 Back 不留播放器。
- ❌ A05/A07 組合子項 0/8：來源欄尚未通過可信的空白判定（`STORAGE_SOURCE_NOT_PRISTINE`），未開啟 Android 權限操作，兩站保存、選檔、備份／還原及錯檔保留都未驗。只確定測具遇到該前置，不是已證實產品儲存失敗。下一輪以 Android 的「正在顯示提示」狀態區分空欄與實際輸入。
- ✅ 已確認移除本輪試包。[唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50304419295/artifacts/17231468810) 615 B ZIP／727 B JSON，SHA-256 `98e82a6988aad7d9ac24ffb9494ea5d314c2df3ae11b3aec6ba3f72d2cf78cbc`。本輪 1 子項通過、1 組合子項前置未達；整表仍 27 通過／6 未達標／36 待驗，Android 9 與海信實機未測。

### 2026-12-18 22:17（台北）：備援線、MPV Texture、彈幕與儲存權限未達標

- [#50309333948](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50309333948)／job `155183245710`／`65e2bbe3` 第 1 次。Android 11／API 30 x86_64＋`libndk_translation` 實際開機，原版 ARM64 TV 試包 114,872,521 B，組裝與安裝 SHA-256 同為 `8a9aa51c875beacbd31b223cb6de9f4f112fa67b0769fdb86955736e35b243b2`；ARMv7 本輪僅組裝試簽，不算上機。
- ❌ L04 備援線 1/5：主線同台進度前進；新遙控測具未辨識切線介面，未證切線動作／備援流／退出。❌ P05 H.264＋MPV Texture 4/7：在正常設定頁選中、重開保持 Texture，收到完整媒體、同集 PLAYING 且確認實際 MPV；首段自製畫面仍只觀測到暗裁切。沒有後段畫面及這小項正常退出證據，不能推定所有顯示路徑黑屏。
- ❌ P09 彈幕 0/5、A05/A07 來源與檔案 0/8：兩者都到共用 D-pad 導覽的 `STORAGE_FOCUS_CYCLE`，沒有驗成載入／過期請求、權限拒絕／授權、來源保存或備份還原。原始介面未輸出，不能從此代碼獨立推定是哪一列或系統權限頁是否打開。
- ✅ 驗證清除本輪試包。[唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50309333948/artifacts/17233727017)：687 B ZIP／876 B JSON，JSON SHA-256 `008d488e107ec65525fad2cb4bdb8988cf4d7ad1b82aa70311480086ce759acc`，與同一個 job 的逐項結果一致。整輪 0/4 通過、4 項未達標；整表仍 27 通過／6 未達標／36 待驗，Android 9、實體音訊及海信真機未測。

### 2026-12-18 22:55（台北）：彈幕正常設定通過，三個完整子項仍未達標

- [#50317050345](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50317050345)／job `155209743914`／`bf807092` 第 1 次。Android 11／API 30 x86_64＋`libndk_translation` 實際開機；ARM64 TV 試包 114,872,521 B，組裝與安裝 SHA-256 同為 `ff46a00c16f449cde770556d3b92f088e033b92604f753a4b4e9bb58e2569ab5`，ARMv7 本輪只有組裝試簽。
- ❌ P08 外掛字幕 0/8：正常設定未驗到同窗 EXO 讀回，未開始外掛字幕或實播。不等於 Media3、MPV 或字幕有故障。
- ✅ P09 子階段 1/5：正常遙控進入並驗 Load／Auto 設定；❌ 剩餘播放預算不足（`P09_BUDGET_AFTER_SETTINGS`），未開始彈幕、跨集或退出播放驗證。
- ❌ A05/A07 0/8：實際進到來源編輯，但兩次欄位讀回不一致（`STORAGE_CONFIG_VALUE_CHANGED`）。尚未驗成權限拒許、儲存或備份，不代表已有資料變更。
- ✅ 確認正常清場。[唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50317050345/artifacts/17235729997)，577 B ZIP／659 B JSON，JSON SHA-256 `4b3387f4963fa8fec0a988069312abfa417148c3975e66027cf696fbe1e5204d`；與同一個 job 的簽裝及各項日誌一致。整輪 0/3 完整通過，3 項未達標；整表仍 27 通過／6 未達標／36 待驗，Android 9 和海信實機未驗。

### 2026-12-18 23:27（台北）：實測儲存權限的拒絕、允許、取消與撤銷

- [#50321890239](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50321890239)／job `155226612842`／`fc384b36` 第 1 次。Android 11／API 30 x86_64＋`libndk_translation` 實際開機。ARM64 TV 試包 114,872,521 B，組裝和安裝 SHA-256 相同：`d7c78c8d81b5ffc534f8b9c30dfb2f70d1b5db69e6a9cb777b1d14a74f90fe02`。ARMv7 只組裝試簽。
- ❌ P08 外掛 SRT 1/8：已在正常設定讀回 EXO 與預載關閉；合成站點詳情可開，惟播放守門的時間未保住（原測具含混回報 `SRT_FIXTURE_BUDGET_OR_SETTINGS`）。未驗附檔載入、實播或字幕畫面。
- ❌ P09 彈幕 1/5：Load／Auto 從正常頁面確認，預算門已跨過；測具停於 `P09_SYNTHETIC_EVIDENCE_REFUSED`，無法從此碼判定是產品、前置請求或測具。未驗兩集實播與彈幕圖像。
- ❌ A05/A07 3/8：拒絕後來源未變、允許後選取本機合成來源、取消第二次選檔仍保留已儲存來源，三項子階段已驗。停止於 `STORAGE_EVIDENCE_REFUSED`，沒有兩站冷啟或備份還原證據。收尾從 Android 正常設定讀回已撤銷，不以這個收尾替代其他階段。
- ✅ 正常移除試包。[唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50321890239/artifacts/17239268930)，662 B ZIP，只有 836 B JSON，JSON SHA-256 `166b0a395ed57e0264258eef69fdd05634118163a06b2e7af2208a37eadd9156`；已核當輪封裝、App 簽裝、三列及撤銷和清除。0/3 整組完整通過、3/3 未達標；整表維持 27 通過／6 未達標／36 待驗。Android 9、原生 ARM 實機與海信 TV 未驗。

### 2026-12-19 00:01（台北）：第一集 SRT 路由與播放成立；定位彈幕提前取件

- [#50328427947](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50328427947)／job `155249426479`／`26c8deb6` 第 1 次。Android 11／API 30 x86_64＋`libndk_translation` 轉譯 ARM64，實際開機。未加產品診斷投影的 TV ARM64 試包 114,872,521 B，組裝／安裝 SHA-256 都是 `bea909c999e75e87990831143a0f337f6f103b47be0be188fbb357141fd49d76`；ARMv7 只有組裝試簽。
- ❌ P08 2/8：正常設定 EXO、預載關閉，第一集合成 SRT 路由完結且同集處於播放；第二集選集前未能觀測可用的遙控焦點（`VOD_NO_OWNED_DETAIL_FOCUS`）。未到第二集字幕、位置或退出證明；不把 SRT 取回寫成畫面有字幕。
- ❌ P09 1/5：Load／Auto 已核。首次定位為第一集媒體請求早於預定的選集按鍵（`P09_E01_MEDIA_PRECEDES_KEY`）；尚未證是自然播放或只取件，也不算已進入跨集彈幕畫面。
- ❌ A05/A07 3/8：照常再證權限拒絕、允許及選合成檔、取消不改值。這次到第一站冷開後，沒同時見正確新站回應和卡片（`STORAGE_COLD_SITE_CONTENT_UNWITNESSED`）；未開始備份或還原。正常設定畫面已撤銷權限。
- ✅ 試包移除。[唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50328427947/artifacts/17242691703) 為 673 B ZIP，單一 855 B JSON，JSON SHA-256 `d8acd3968b905f0b50292df6fd8f8e96c21efbe7cefa30e68629123c5590183a`，與日誌裝機、逐項、撤銷和清理逐一相符。0/3 整組通過、3/3 未達標；整張清單維持 27 通過／6 未達標／36 待驗。未驗 Android 9、原生 ARM 實機與海信。

### 2026-12-19 00:35（台北）：合成外掛 SRT 整個使用流程通過

- [#50334459638](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50334459638)／job `155270461570`／`29130f65` 第 1 次，實際開機 Android 11 API 30 x86_64＋`libndk_translation`。普通未加入診斷投影 ARM64 TV 試包 114,872,521 B；臨時組裝簽試和裝機同 SHA-256 `efe025bd9f0ca8353f700daf1de3eaf5dd8b099f10fc03d5e94d17906358c6a7`。ARMv7 只組裝試簽。
- ✅ 外掛 SRT 子項 8/8：正常遙控從第一集切第二集，收到相符外掛字幕回應、同集位置前進；時窗前空白、時窗內有可見字形、時窗後又空白，普通 Back 放開播放。不是辨識字幕語義、線上翻譯或正式發版。
- ❌ 彈幕 3/5：正常 Load／Auto、第一集實播且扣住舊查詢、第二集切換實播後釋放前一查詢均有證據。停在 `P09_STALE_OR_UNSCOPED_COLOUR`，該碼不區分真正舊色與新色幾何不符；不宣稱產品保留舊彈幕或已顯示正確新彈幕。
- ❌ A05/A07 3/8：拒絕未變、允許選檔、取消保留再次證明；第一個站點冷開後新 JSON 回應確已送出，沒有完整卡片讀回（`STORAGE_COLD_SITE_CARD_UNWITNESSED`），未到備份／還原。正常系統 UI 撤銷有實證。
- ✅ 試包移除。[唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50334459638/artifacts/17244887997)，765 B ZIP、單一 1,060 B JSON，JSON SHA-256 `86bb7068f9f4ed14fcb8f2a016f4df1095f162b305f6008948e1262149824ca8`；與該輪簽裝、開始／終止、撤銷和卸載一致。三組 1 組通過、2 組未達；69 列仍 27 通過／6 未達標／36 待驗。Android 9、原生 ARM 和海信目前未驗。

### 2026-12-19 01:16（台北）：兩站冷啟與建立備份已在模擬器驗到，彈幕字形仍未證

- [#50342167985](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50342167985)／job `155297318129`／`dac92b03` 第 1 次，Android 11 API 30 x86_64＋`libndk_translation` 實際開機。未加入診斷投影的 ARM64 TV 試包 114,872,521 B；試簽和實際安裝同 SHA-256 `8c2a318315a3f3ced304e57bdf09adc88a555fd67dc2778d1f299235769ef6a2`。ARMv7 只組裝試簽。
- ❌ P09 3/5：正常 Load／Auto、第一集實播時扣住查詢，第二集正常切換實播後放出前一查詢。影像只見綠色像素，未達可辨識字形門檻；同時未收到舊集 XML 請求。沒有正確彈幕或舊彈幕出畫的完整證據，普通退出／釋放階段未執行。
- ❌ A05 3/5：兩站各經全新程序冷啟，核對實際新站點內容並保留身份；從 TV 正常產生合成資料的有效備份、核對檔案完整性。285 秒測試窗用完，正常備份及損壞備份的完整還原均未驗；系統授權經正常可見設定介面撤銷，試包已卸載。
- ✅ [唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50342167985/artifacts/17249668072) 為 644 B ZIP、單一 816 B JSON，JSON SHA-256 `17bca9f98a4c57bebc31ca5db084138b2f9a508c98d0ed958f334b370d5736b4`。兩組均有實測但不完整；不重算 P08／A07。69 列仍 27 通過／6 未達標／36 待驗。Android 9、原生 ARM、海信實機未驗。

### 2026-12-19 01:59（台北）：跨集彈幕與來源備份還原窄批雙通過

- [#50350139634](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50350139634)／job `155324965516`／`63011b13` 第 1 次，Android 11 API 30 x86_64＋`libndk_translation` 實際開機。未加入診斷投影的 ARM64 TV 試包 114,872,521 B；試簽和實裝同 SHA-256 `b5834a47b3acb4076af09d77879a8907047ca0bd8e3e21b0eedefa9ae75acf72`。ARMv7 只組裝試簽。
- ✅ P09 合成跨集 5/5：正常 Load／Auto、第一集在舊查詢扣住時實播，第二集正常切換後才放回舊查詢。同一個播放畫面與進度時計驗得前段無色、到時僅見屬於新集的彈幕字形、尾段清空，普通返回與釋放成立。未逐字辨識彈幕內容，也不涵蓋彈幕密度或所有搜尋情境。
- ✅ A05 合成備份／還原 5/5：兩個站各用新程序冷啟並核對實際內容；TV 產生有效備份且雜湊穩定；從正常備份還原後冷啟讀到原站，選擇損壞檔後收到失敗通知，重開仍維持剛還原的站點。系統授權從正常設定畫面撤銷，試包已卸載。
- ✅ [唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50350139634/artifacts/17251174513) 是 683 B ZIP、單一 946 B JSON，JSON SHA-256 `8588f9d84a868df36d10f0f14d505f0f6bcad5a9b80b0944b0bfae7709c28840`。校對了原 job、第一次執行、簽裝相同、實際分項與卸載；本輪兩組通過、沒有未過／未跑測項。A05 與 P09 都只驗完整子項，不擴張整列，69 列仍 27 通過／6 未達標／36 待驗。Android 9、原生 ARM、海信實機未驗。

### 2026-12-19 02:30（台北）：五次點播與正常釋放有證；備援線未見可用控制面板

- [#50357992180](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50357992180)／job `155352302084`／`6271086c` 第 1 次，Android 11 API 30 x86_64＋`libndk_translation` 實際開機。未加入診斷投影 ARM64 TV 試包 114,872,521 B；試簽和實裝 SHA-256 同為 `5835e6809cd2180e107465e3a5c4edd076c2d515c0c0b1f584682d1ebe00b5a1`。ARMv7 只組裝試簽。
- ✅ N04 短循環合成子項 7/7：一次暖機及四次獨立點播，皆收到各自的合成媒體資料，確認同一 App 程序、當次標題與實際進度，再從正常 Back 回原首頁並證實工作階段釋放。完成按次安定採樣，本輪未見超出限定門檻的上升趨勢；未證更長時段、FD／執行緒、背景往返或實機。
- ❌ L04 1/5：在正常主線上同台持續播放且進度確有前進。讀取線路控制面板未達標，沒有確認切備援線的動作，也未證備援片段、畫面或本項退出。不能從此推論產品備援線有故障。
- ✅ [唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50357992180/artifacts/17253884689) 為 647 B ZIP、單一 868 B JSON，JSON SHA-256 `846e02510cc72f017abbe4e094bf047516d32bd607689d886ae5ac06cc8c1b6c`；已核原 job、第一次執行、簽裝同雜湊、逐項證據及卸載。本窄批一組通過、一組未達，無未執行組；69 列仍 27 通過／6 未達標／36 待驗。Android 9、原生 ARM、海信實機未驗。

### 2026-12-19 02:33（台北）：字幕偏移尚未上機，固定依賴下載遇限流

- [#50361711113](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50361711113)／job `155365171042`／`39cc9774` 第 1 次。第 8 步取既定編譯依賴 `okhttp-dnsoverhttps-5.5.1.jar` 時收到 HTTP 429，沒有 `Retry-After`；該輪立即停，未重試或改來源。沒有組裝、試簽、安裝或開啟 Android。
- ⬜ P08 偏移的歸零／延後／提前／還原與正常退出均未執行。尚無 Android 驗收結果，舊輪已驗的字幕出畫不受影響。
- ✅ [唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50361711113/artifacts/17255713717) 為 461 B ZIP、單一 427 B JSON，JSON SHA-256 `81e9c0c114602f2f17130d547337276f35819421f72582f907728008ab1bfe02`。狀態 `RUNNER_READY / NOT_RUN / PRIOR_STEP_FAILED`，沒有 APK 雜湊或裝置驗收證據。整表仍 27 通過／6 未達標／36 待驗。

### 2026-12-19 03:23（台北）：字幕偏移已上機，播放器表面測具有缺證

- [#50367332008](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50367332008)／job `155384804474`／`980541f5` 第 1 次。官方 DoH 原檔 21,659 B 和兩道既有校驗相符，已將原檔、授權與來源註記納入 CI checkout，鎖定版本和 App 不變。這輪編譯輸入 122 項與 835 項 Maven 鏡像均通過；兩 ABI 試簽組包。Android 11 API 30 實際開機（x86_64 ARM 轉譯），只安裝驗收 ARM64。
- ⬜ P08 偏移 0/5：正常選第二集後已核完整合成媒體回應、同集播放、全螢幕與 EXO 前置；後續回報 `OFFSET_PLAYER_SURFACE_NOT_WITNESSED`。未證設定階段或歸零／延後／提前／還原及正常 Back；舊錯碼不能分辨發生於開控制條、設定退出或重播。不是字幕產品故障的結論，無法替前次外掛 SRT 或內封字幕通過加分。
- ✅ [同一作業的唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50367332008/artifacts/17260331328)：521 B ZIP、單一 525 B JSON，JSON SHA-256 `7c92fb98369a3d9ff604fa75e1d83f1cc298986b65d08be2028ec4c528cd0e67`；`ANDROID_READY / INCOMPLETE`，安裝 `VERIFIED`，ARM64 APK SHA-256 `fd6993f422a1e026bab2862ce35a80a3d525c5e691a6aee9db288e1f69a8fadc`，該項無已記階段。未上傳 APK、未驗 Android 9 或海信。整表仍 27 通過／6 未達標／36 待驗。


### 2026-12-19 03:53（台北）：字幕偏移重驗在測試助手封裝前置中止

- [#50373659466](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50373659466)／job `155406832230`／`fc4b4999` 第 1 次。測具、鎖定依賴、App 編譯均通過，兩 ABI 的主測試 APK 已作一次性 v2 試簽；第 14 步新 UI helper 簽後校驗回報 `Synthetic helper changed when signing`。舊錯碼未區分成員位元不一致或超出固定大小，沒有證據指向產品或字幕問題。
- ⬜ 第 17／18 步均跳過：無 AVD 開機、安裝或偏移階段，P08 此輪未執行。不同於上輪曾進入 Android 播放；Android 9、海信仍未驗。沒有上傳 APK。
- ✅ [唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50373659466/artifacts/17261422753)：460 B ZIP、單一 427 B JSON，JSON SHA-256 `3688b348092578714f0a6f36a506cf99d8676e506fb3c3014087d7f4caa9cf8b`，`RUNNER_READY / NOT_RUN / PRIOR_STEP_FAILED`，ARM64 安裝 `NOT_RUN`、APK SHA 為空、無已記分項。整表仍 27 通過／6 未達標／36 待驗。


### 2026-12-19 04:04（台北）：字幕偏移新版包尚未試簽，固定 FriBidi 上游下載中斷

- [#50377622340](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50377622340)／job `155420809373`／`edcaa9be` 第 1 次。P08 離線測具、編譯鎖及原碼模組前置通過；第 12 步建置固定 MPV 依賴時，下載官方 `fribidi-1.0.18.tar.xz` 的 GitHub HTTPS 連線未建立（curl 7，非 HTTP 429）。沒有更換依賴版本或重送這一輪。
- ⬜ 第 13／14／17／18 步跳過，未試簽新版 UI helper、未開 AVD、未安裝、未測 P08，不是產品字幕故障。
- ✅ [唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50377622340/artifacts/17263755789)：459 B ZIP、單一 427 B JSON，JSON SHA-256 `83b1fbe0d10b465a220cdeb8b4d570f8f990f15058b14252e9e61feea6d508d4`，`RUNNER_READY / NOT_RUN / PRIOR_STEP_FAILED`，ARM64 安裝未執行、APK SHA 為空。整表仍 27 通過／6 未達標／36 待驗，沒有上傳 APK。


### 2026-12-19 04:39（台北）：Android 11 字幕偏移已實裝，未證字幕選單焦點

- [#50378747179](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50378747179)／job `155425095054`／`0369f47e` 第 1 次。已核固定 FriBidi 原樣 source checkout 的長度、雜湊；兩 ABI 一次性試簽；正常 UI helper 簽後內容、對齊和大小驗證通過（65,740 B，小於 131,072 B）。API30 x86_64 ARM 轉譯實際開機，ARM64 APK 安裝 SHA 與同輪簽章吻合；ARMv7 只有建包。
- ❌ P08 偏移 0/5：已完成合成點播、同集播放／EXO 全螢幕前置，從正常控制條按字幕鍵後，測具未能核出選單結構或焦點（`OFFSET_TRACK_NOT_WITNESSED`）。未證歸零、延後、提前、還原與此項正常遙控退出；看不出是選單沒出現還是讀法不符，不能判為產品字幕故障。
- ✅ [同一作業唯一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50378747179/artifacts/17264528085)：520 B ZIP、單一 525 B JSON，SHA-256 `4c7342790d6ac9fca15db55369488a4f0ceeaaac516ab785ae5febb8b684beba`。回執安裝 VERIFIED、該項 ASSERTION_NOT_MET、已記階段空；作業清除測試包，未上傳 APK。正式矩陣仍 27 通過／6 未達標／36 待驗，Android 9／海信未驗。

### 2026-12-19：外部播放器返回與雙站搜尋（台北 05:07–05:10）

- ✅ `578f17f` [#50385090518](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50385090518)：同次 Actions 真冷組裝及一次性簽包；Android 11／API 30 官方 x86_64 轉譯啟動，ARM64 實裝 APK SHA-256 `9b98962d182a285ff7b4ab07e0338844b20892054d403cbb0fa43f91ffff02bc` 與簽包相同。ARMv7 只組包及簽署，未上機。
- ❌ P10 外部播放 2/7：見自製測件和同集完整回應／實播。隨後正常選擇器流程遇 `ADB_SHELL_TIMEOUT`，未證已見選擇器、按取消、無進度、明確 6200ms／0 或返回同集／釋放。
- ❌ V09 跨站搜尋 0/5：兩合成來源的搜尋應答已送完，結果畫面第一筆雙卡回讀未成立（`V09_FIRST_FRAME`）；延遲詳情、跨站重開與取消舊搜尋均未執行。這是測具失證，並非已驗產品混站。離線已確認 Android 11 的監聽器為 null 時仍可能回報 `clickable=true`，舊測具誤拒「全部」分頁；此輪無原始 UI 不能認定唯一原因。
- ⬜ [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50385090518/artifacts/17266663078) 已按同次 commit、run、attempt、job、APK 雜湊核讀：ZIP 567 B，JSON 633 B，`ANDROID_READY / INCOMPLETE_BATCH`。試簽 APK／協作測具／暫存金鑰已清，未上傳 APK。正式整體清單仍為 **27 通過／6 未達標／36 待驗**，未測 Android 9、投放、畫中畫或海信實體電視。

### 2026-12-19：同台直播線路與本機 STRM（台北 05:37–05:39）

- ✅ `658bc0d` [#50391239259](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50391239259)：同輪在 Android 11／API30 官方 x86_64 轉譯開機，試簽與實裝 ARM64 SHA-256 均為 `eb48c1dfaba91f44731f9d71d7b9df46f7f7afaaa6ddaf58d8c4838339d106ef`。不把前置主機假裝置的 PASS 算進 Android。
- ❌ 同站備援線 **1/5**：主線收到本輪新資料、同台播放位置前進；長按 OK 已送出，但後續沒有證實可操作的線路控制，沒有實際選備援、取備援媒體或確認備援播放。
- ❌ 本機 STRM **0/3**：標準 VIEW 的 resolver 已核到本 App 入口，但 `am start -W` 未提供測具要求的前置確認；未驗普通檔、UTF-8 BOM、權限及兩次實播。這不是證明 STRM 解碼失敗。
- ⬜ [唯一回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50391239259/artifacts/17269077152) ZIP 558 B，單一 608 B JSON，已核同輪/首次/commit/ARM64，`ANDROID_READY / INCOMPLETE_BATCH`。試簽安裝物、助手與暫存簽章已清。正式 **27 通過／6 未達標／36 待驗**，沒有 Android 9、實體電視或私人來源驗收。

### 2026-12-19：來源匯入及空白清單失敗保護（台北 06:05）

- ✅ `4326b66` [#50395106443](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50395106443)：TV 端已試簽並在 Android 11／API30 x86_64 轉譯啟動，ARM64 實裝與同次簽包 SHA-256 `661e9baf4dcf0239a57cd229c929b087adb32d410b2e71bbf6fae4d3c5e06fa4` 相同。只驗本輪正當直播來源路徑。
- ❌ L04_IMPORT **0/4**：第一項證據之前測具回 `L04_IMPORT_PROOF_REFUSED`，沒有更細的現場原因；不能確認已送出 TXT 或 M3U 匯入，未驗固定標頭、拒絕與歷史重選。非零空白分案 `NOT_RUN`，沒有 Android 生效證據。另一本機真 Java／loopback 正反對照顯示舊版會把純 ASCII 空白回應當空的成功清單；TV 新版把它交原錯誤路徑，15/15（舊 11/15），明確清空與宣告為空的有效清單不變。此為本機產品行為證據，不是裝置通過。
- ⬜ [單一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50395106443/artifacts/17271522980) ZIP 536 B、JSON 550 B，核同次 commit／首次嘗試／job／APK，`ANDROID_READY / INCOMPLETE_BATCH`；試簽 APK 與金鑰已清，未上傳 APK。**27 通過／6 未達標／36 待驗**不變。

### 2026-12-18：Android 11 本機 STRM 與同台切線（v50）

- 實際在 Android 11（API 30、AOSP x86\_64 轉譯 ARM64）模擬測試：[Actions #50398875588](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50398875588)，來源 `bb37e17`、attempt 1。試簽包與 A01 安裝回讀的 SHA-256 完全一致。
- ✓ 本機 `.strm` 正常檔及 UTF-8 BOM 檔均從正常 Android VIEW 路徑開啟同一合成 MP4，各自核對新完整媒體資料、正確影片標題與同一程序的播放位置前進，並從標準 Back 返回、釋放播放；測試檔與轉發關閉，Android 的本回合測試權限已撤銷（3/3）。
- ✗ 同台切線：主線完整媒體已實播且位置前進（1/5）。已辨認自有全螢幕播放器，但單次長按 OK 後未證控制列可用；沒有送出切線選擇、未收到備線媒體，不能判定切線功能壞或通過。這次未執行直播匯入。
- [唯一 728 B 合成 JSON](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50398875588/artifacts/17272877148) 與本回合日誌身分吻合，整輪為 `INCOMPLETE`；L04 仍部分完成，正式矩陣 **27 通過／6 未達標／36 待驗** 不變。並非 Android 9 或海信實機驗收。

### 2026-12-19 台北：Android 11 同台備援線實播（v40）

- [Actions #50405310604](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50405310604)，commit `76319802`、attempt 1。Android 11 API 30，AOSP x86_64 模擬器轉譯 ARM64；同輪試簽與實裝 SHA-256 `78f2680dd1abc3e24b92e3f3f21a3d30adc1745f530430e2a9fcc25f95cc3218` 完全一致。
- ✓ 同台備援線 5/5：主線新完整媒體且進度前進 → 確認正常遙控啟動切線 → 備線在切線後收到新完整媒體、同台保持且進度前進 → 讀回精確備線標籤 → 普通 Back 退出並釋放。這輪沒有重跑 STRM、匯入或其他功能。
- ✓ [唯一 695 B 合成 JSON](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50405310604/artifacts/17274294089) 與實際日誌的版本、run、包雜湊及五階段一致；job 成功且本次測試包／試簽工作目錄已清理。這不是 Android 9、原生 ARM 或海信實機驗收。
- 另：`4e72199` 已修正 TV 長按修改既有直播來源時，尚未驗證就改掉重啟預設的問題。精確 JVM 方法、合成 loopback/H.264 對照 14/18→18/18，Room 表結構的 SQLite 5/5；本輪沒有操作長按修改、錯誤與冷啟動回復，這項 Android 仍未驗。

### 2026-12-19 07:33–07:38（台北）：外部播放器返回與雙站搜尋（v55）

- [#50408931811](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50408931811)／job `155530155768`／`ae058f55`／attempt 1。Android 11 API 30（AOSP x86_64 轉譯 ARM64）已開機。同次試簽與實裝 SHA-256 `5cab335946f374e9640934541bf26d1d57dd74775bc0a9b36763b22246f25469` 相同。
- ❌ **P10 2/7**：合成點播完整媒體、正確片名與播放進度成立。Android 的 UIAutomator 等不到空閒（`P10_STRIP_DUMP_IDLE_UNWITNESSED`），未證外部選擇器、四種返回與正常退出，不等同產品執行外部返回失敗。
- ❌ **V09 3/5**：同名同原始 ID 的雙站卡片皆可見；舊詳情的合成回應送完後，新站詳情沒有被覆蓋；原站重開得到新回應。B→C 已見 C 的新回應及同窗結果，但未能驗舊 B 延遲送完（`V09_LATE_BODY_NOT_ARMED`）與正常退出。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50408931811/artifacts/17278060120) 608 B ZIP、單一 721 B JSON，SHA-256 `2748111673d6ba8970159a05ca6230cc6df0e9ea19ff4ed265ae2dd4d23c78e3`。與同 run、首次嘗試、job、commit、實裝雜湊及實際階段一致；本次試簽 APK 和暫存已清，未上傳 APK。

### 2026-12-19 08:16–08:20（台北）：外部選擇器與快速搜尋尾段（v41）

- [#50414719082](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50414719082)／job `155549695723`／`f042df00`／attempt 1。Android 11 API 30（AOSP x86_64 轉譯 ARM64）實際啟動，ARM64 試簽與實裝 SHA-256 `34371fbd6b00c1cbaa40518bc9f8fca1336d90b9aeaa56b4259eb2b20794e3e4` 完全相同；ARMv7 不在本輪實裝範圍。
- ❌ **P10 2/7**：同集完整資料和實播成立；新版活動視窗讀法越過播放畫面的空閒限制，已核正常引擎選單與「Other」按鍵送出。未確認系統選擇器畫面（`P10_CHOOSER_UI_UNWITNESSED`），未驗取消、無回傳時間、明確 6200 ms／0 返回及正常釋放。尚不能分系統視窗未出現與測具沒有辨認。
- ❌ **V09 尾段 0/2**：不重跑上一輪三個已證階段。此次確定舊 B 合成回應的 25 秒測具期限已過（`V09_OLD_BODY_FIXTURE_EXPIRED`），未證 B 晚送後 C 結果不混入，也未執行最終正常退出。這不是驗到應用程式把結果串站，上一輪 **3/5** 證據保留。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50414719082/artifacts/17280625160) 568 B ZIP、單一 636 B JSON，SHA-256 `af89f025805d4cf8b6793d75b9ae133eaf0677d64a6fae9db6b167fba7812090`。與同 run、首次嘗試、job、來源、實裝雜湊及實際完成階段一致；`ANDROID_READY / INCOMPLETE_BATCH`，測試包和一次性金鑰已清。正式仍 **27 通過／6 未達標／36 待驗**；沒有 Android 9、投放、畫中畫、私人來源或海信實機驗收。

### 外部播放器選擇器及跨站搜尋接續驗收（Android 11 ARM64，2026-12-19）

- [#50419291647](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50419291647)／job `155565253425`／`360f7e18`／attempt 1。Android 11 API 30 在 AOSP x86_64 開機，以 ARM64 轉譯執行。一次性試簽與實際安裝 593 APK 的 SHA-256 完全一致：`0f9b65c581e68040ffebe1940f2ad7dee1e64f6d1eb353859a951ed1750e4dbf`。
- ✅ `V09_SEARCH_RECENT` **2／2**。先以 TV 鍵盤正常建立 C，再從 TV 搜尋歷史切回 C；兩個站的新回應先完成並出現在 C。隨後 B 的刻意延遲回應確實送出而未覆蓋 C，已證正常退出。上一輪跨來源同卡、延遲詳情與重開的 3／5 不重跑。
- ⬜ `P10_EXTERNAL` **2／7**。正確合成片目照常播放；發送 Other 後，測具已讀到即時且有焦點的 Android 系統選擇器與兩個合成標籤，但回 `P10_CHOOSER_TARGET_SHAPE_UNWITNESSED`。沒有向該選擇器送鍵，取消、無進度、6200ms／明確 0ms、正常返回與釋放均未證；這不是已證的產品返回故障。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50419291647/artifacts/17281849096) 593 B ZIP，內含單一 685 B JSON（SHA-256 `bbe251e4711770fe269e0e133168b03d8955ba840fe75d24250dbf7ebc1cbc0a`），已核 run、attempt、job、來源、實裝雜湊及各步，終態 `INCOMPLETE / ANDROID_READY / INCOMPLETE_BATCH`。試簽 APK 和金鑰已清，未上傳 APK。正式仍 **27 通過／6 未達標／36 待驗**；Android 9、投放、畫中畫、真實來源及海信均未驗。

### 一般設定的遙控寫入及保存（Android 11 ARM64，2026-12-19）

- [#50422689623](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50422689623)／job `155576609146`／`db440416`／attempt 1。API 30 的 Android 11 AOSP x86_64 轉譯 ARM64 真正開機；同次試簽與裝機雜湊 `09a4e546b9fedd6ca36a511af2dd70be8bda838e29e29c5a7ea02dbd9881dbfe` 完全相同。
- ⬜ `A06_PREFS` **0／4**。進行普通遙控設定測試時首次觀測未能證明焦點前進（`STORAGE_FOCUS_NO_PROGRESSION`），沒有任何完成階段。未證進到設定並讀回預設值，也未完成任何觀測可證的值更改、暖／冷保存或還原。前置主機合成的 `VERIFIED` 不是 Android 結果。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50422689623/artifacts/17283132467) 519 B ZIP、唯一 523 B JSON（SHA-256 `f604b88d47133f574b1f860f18fa5fd8e13862a3242ec6c1146dd858af04ab4e`）。已核 run／attempt／job／來源、裝機 SHA 與無完成步驟的收據，`INCOMPLETE / ANDROID_READY / INCOMPLETE_BATCH`。本輪簽件與金鑰已清，沒有發布或上傳 APK。正式 **27 通過／6 未達標／36 待驗**，不延伸為 Android 9、實體海信或一般設定已整體測完。

### 單獨外部播放器選擇器驗收（Android 11 ARM64，2026-12-19）

- [#50424646199](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50424646199)／job `155583100151`／`e28535a5`／attempt 1。API 30 AOSP x86_64 轉譯 ARM64 實際開機；同次試簽與實際裝機 SHA-256 `6502efe3635b7881f3aa3cc2186cd40b46b0c0064e0178539cdc4dab407ebc57` 相同。
- ⬜ `P10_EXTERNAL` **2／7**。同一集的完整合成素材與實播已確認。到系統選擇器後，測具識別兩個合成標籤，但未證明可操作格的幾何關係（`P10_CHOOSER_GEOMETRY_UNWITNESSED`）。未證取消、無進度、6200ms、明確 0ms 或播放工作階段正常釋放；並非查到播放器返回故障。此輪不重跑 V09 或 A06。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50424646199/artifacts/17284650189) 556 B ZIP、單一 598 B JSON（SHA-256 `b9fbe106280c46f6d78e40ba6e5429abd9ef7988fd74a2aaca703a010ca302af`）；已與 run／attempt／job／來源、裝機 SHA、兩個實際通過階段核對。`INCOMPLETE / ANDROID_READY / INCOMPLETE_BATCH`，試簽 APK、暫存助手檔與金鑰的作業目錄已清，未上傳 APK。正式 **27 通過／6 未達標／36 待驗**，Android 9、投放、畫中畫、私人來源、海信未驗。

### 修正空片庫仍可使用篩選（Android 11 ARM64，2026-12-19）

- [#50427233227](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50427233227)／job `155591697085`／`a009d0af`／attempt 1。Android 11 API 30 AOSP x86_64 轉譯 ARM64 實際開機，同次試簽與實裝 SHA-256 `68d40fad784e91ab5bc7c8a8a874ce991b4fddcd1ae1080d67f333d17cfbbec3` 相同。產品只改 TV `TypeFragment`，沒有改手機版或播放器核心。
- ✅ `V02_FILTER` **6／6**：首次開空清單可辨空狀態；分類有合法篩選時可用遙控選取，讀到該次成功回應的新卡；正常重新整理確實取回另一筆新內容；清除最後條件回到空清單；切換到另一合成站後讀到該站自己的分類與卡，最後正常退出。前批已通過的分頁未重跑。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50427233227/artifacts/17285077080) 559 B ZIP 內單一 629 B JSON（SHA-256 `ca6c8b9dcebf4bfd670e3c91ed5efa812c0a97964395ff5a5907f4ee5546194e`），已核 run／attempt／job／來源、實裝雜湊與六個 Android 階段的收據。試簽 APK 和金鑰已清，未上傳 APK。V02 與既有分頁證據合計覆蓋該列；正式 **28 通過／6 未達標／35 待驗**，不等同 Android 9、真實來源或海信驗收。

### 2026-12-19 10:20–10:24：無痕與卡片大小的普通冷啟驗收（A06）

- [#50429429134](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50429429134)／job `155598890115`／`42238fa9`／attempt 1。Android 11 API 30 AOSP x86_64 轉譯 ARM64 實際開機；同次試簽和裝機 SHA-256 `c68e3982baa993c91e046283e61e5c3bfb625dd404d5ed2ffaada4e6f35ac231` 相同。
- ✅ 4／4：從純淨預設以 TV 遙控變更無痕與卡片大小，原程序重進設定確認；結束程序再正常開啟仍保留兩值；還原後第二次冷啟仍是原值，正常回到首頁。此輪不含其他偏好、升級遷移或一般設定整列。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50429429134/artifacts/17286336918) 564 B ZIP 內單一 668 B JSON（SHA-256 `e2f1017fe38620f56fad43809e7b862565b12d4b1fe02ad818f8c8738334493f`）；已核對 run、attempt、來源、裝入 APK 與四階段。臨時簽包／金鑰已清，未上傳 APK；正式 **28 通過／6 未達標／35 待驗**，不等同 Android 9 或實體海信驗收。

### 2026-12-19 10:44–10:46：外部播放器的系統候選格與焦點判據（P10）

- [#50431673777](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50431673777)／job `155606444828`／`acede15f`／attempt 1。Android 11 API 30 AOSP x86_64 轉譯 ARM64 開機、同次試簽及實裝 SHA-256 `cb2be46fed219a92be2c38b50d8e8213d5e090044b3bd920eb26f7e4ac5ce7ab` 相同。原片目與同窗實播再確認。
- **2／7**：本輪走到系統標題焦點，兩個合成標籤與格形已辨認；鄰近可操作分支仍未通過測具守門（`P10_CHOOSER_HEADER_EXCLUSIVITY_UNWITNESSED`）。普通取消、無回傳時間、6200 ms、明確零與最終 Back 的驗收未執行；不能據此判定 593 外部播放器返回故障。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50431673777/artifacts/17286912402) 555 B ZIP 內單一 598 B JSON（SHA-256 `d66772f615b7a2a83449ae12f6ef9619df6f1b21705a609cc891b2eb5efab669`）。已核 run、attempt、來源、裝入 APK 與兩個真實階段；試簽包、伴隨測具與金鑰已清，未上傳 APK。正式 **28 通過／6 未達標／35 待驗**；投放、畫中畫、Android 9、實體海信未經本輪驗收。

### 2026-12-19 10:49：字幕偏移僅跑前置檢查（P08）

- [#50433740068](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50433740068)／job `155613222108`／`a51f8555`／attempt 1。20 個字幕介面主機測項完成；第 11 步的工作流測具把「字幕偏移選項必須排在最後」誤列為條件，早於組包、簽章或 Android 開機就中止。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50433740068/artifacts/17287705349) 458 B ZIP 內單一 427 B JSON（SHA-256 `e4df513faca5ab89b1b9f6b309eeb24ef189413b463a54a5e0e2e086eb7f8c45`）；身分及狀態已核，`NOT_RUN / RUNNER_READY / PRIOR_STEP_FAILED`，沒有 APK 雜湊，也沒有執行任何 P08 裝置階段。正式 **28 通過／6 未達標／35 待驗**。

### 2026-12-19 11:10–11:12：字幕偏移的設定畫面未獲證據（P08）

- [#50434420084](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50434420084)／job `155615457203`／`453e691a`／attempt 1。工作流第 11 步原誤判已排除，Android 11 API 30 AOSP x86_64 轉譯 ARM64 真開機；同次一次性試簽與實裝 SHA-256 `f7237fbabc5c14c28d2ef9003bf42121cde14e5052a9555236b1b798b2188a01` 一致。
- **0／5**：測具停於 `OFFSET_SETTINGS_NOT_WITNESSED`；沒有字幕偏移數值或對應畫面的合格證據。這不判定產品功能故障，也不影響此前外掛字幕已通過的子項。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50434420084/artifacts/17288821346) 517 B ZIP 內單一 525 B JSON（SHA-256 `ec05b431242a01d530773295f0e5b81f881f18c69dcde10fa94e43723c193d26`）；驗身分、安裝、`ASSERTION_NOT_MET` 與無證據階段。未上傳 APK。正式 **28 通過／6 未達標／35 待驗**。

### 2026-12-19 11:19：跨設定檔測試停在依賴下載（V06）

- [#50436848249](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50436848249)／job `155623427604`／`de9174c4`／attempt 1。第 8 步下載雙鎖固定的 `logging-interceptor-5.5.1.jar` 收到 HTTP 429，未提供 `Retry-After`，沒有重試。未進組包、試簽或 Android，也未測收藏／歷史／續播；不視為產品未達標。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50436848249/artifacts/17289160001) 459 B ZIP、單一 424 B JSON（SHA-256 `876e104172fafef819bb5df1b8b2299199a8438eddd8a7cc2fd82883514c6985`）；同一 run／attempt／提交，`NOT_RUN / RUNNER_READY / PRIOR_STEP_FAILED`；未上傳 APK。正式 **28 通過／6 未達標／35 待驗**。

### 2026-12-19 11:36：直播清單失敗回應不得覆寫舊來源（L04 主機驗證）

- 精確現行 TV 載入、設定與儲存方法搭配 localhost、固定 Gson 和合成影片：未修時 17／22；HTTP 503 有有效外觀 TXT、JSON 或 HTML，以及 HTTP 404 仍帶 M3U，都可能被當成功並替換下次啟動來源。原地編輯也能重現。
- TV 生成層拒絕非成功 HTTP 回應後 22／22；仍接受真正的 2xx 空目錄、保留來源回覆的明確錯誤提示，也不讓換站後遲到的舊失敗覆寫新台。可用 `python3 -I -B scripts/media-source/test-tv-live-http-status.py` 重跑 10 個獨立狀態檢查。這是主機驗證，**未跑 Android 或實體 TV**，正式總表不加分。

### 2026-12-19：跨設定檔測試停在 Okio 前置（V06）

- [#50473781634](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50473781634)／job `155740524337`／`7d7ebc3`／attempt 1。原 logging-interceptor 缺口已跨過；第 8 步雙鎖的 `okio-jvm-3.18.1.jar` 收到 HTTP 429、未提供 `Retry-After`，沒有重試。未組包、試簽或執行 Android，V06 不是產品失敗。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50473781634/artifacts/17304345965) 459 B ZIP，單一 424 B JSON（SHA-256 `f74136d7a6d5aea491ef1ca59867bb34147a5419e424da2ed39519e99d98a4db`）；`NOT_RUN / RUNNER_READY / PRIOR_STEP_FAILED`，無 APK 雜湊或裝置階段。

### 2026-12-19 19:46：跨設定檔初次上機，停在第一站返回（V06）

- [#50481708918](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50481708918)／job `155765005574`／`6bb83752`／attempt 1。第 8 步全部 122 個編譯輸入驗過；其後完成組包及一次性試簽。Android 11 API 30 x86_64＋`libndk_translation` 真開機，ARM64 APK 114,872,521 B，同次試簽與裝入 SHA-256 `82f84773c099da5cd7da2935099fc0b36c58680f6a1cb0bf70897ae3a5df4670` 一致。
- **0／6 正式階段**：A 合成媒體回應（可能為 206 分段）、同集播放位置前進及返回原首頁可從失證碼前的固定執行順序確認，但第 18 步停於 `V06_PROFILE_EXIT_RELEASE_UNWITNESSED`。沒有足以分類當時播放器釋放的 MediaSession 樣本，不判真實產品故障。A 的歷史讀回、B 播放、兩個來源收藏及回 A 續播均未驗。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50481708918/artifacts/17307668497) 515 B ZIP，單一 523 B JSON（SHA-256 `a1688c900f3b0e039b68acd228a5e394a8798b78504d7f64dc92e98a17f9d59b`）；同一 run／attempt／提交、`ANDROID_READY / INCOMPLETE`、實裝 `VERIFIED`、V06 `ASSERTION_NOT_MET`，階段無記錄。專用工作目錄清理成功，未上傳 APK。正式仍 **28 通過／6 未達標／35 待驗**；Android 9 與海信實機未驗。

### 2026-12-19 21:18：V06 退出失證已區分系統結構與仍播（V06）

- [#50490300825](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50490300825)／job `155791288433`／`848147c4`／attempt 1。Android 11 API 30 x86_64＋`libndk_translation` 真開機；同次正常試簽／實裝 ARM64 114,872,521 B，SHA-256 `c69372bdad670760340bdbe7ac02b20072d997a03d397e755a7be0fe38f15174` 一致。
- 實證 A 的指定合成媒體起播並前進、普通返回原首頁。原釋放守門停在 `STACK_OWNER`，涉及 MediaSession 的全域優先或使用者區塊，不是查到 App 正在播放；同窗的 App PlaybackService 在系統查詢未列出，沒有回首頁後時鐘前進證據。不足以分類 App 是否仍有 MediaSession，也不能把後續 B、收藏與切回 A 算過。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50490300825/artifacts/17311322334) 515 B ZIP、523 B JSON（SHA-256 `6dbd44fb0e195185bec7a1bcd33e38de0987396b42ae0423800dc1c25636f2e8`）；同一 run／attempt／提交和試包已核，`ANDROID_READY / INCOMPLETE`、實裝 `VERIFIED`、本案 `ASSERTION_NOT_MET`，0／6。已清理，不上傳 APK。正式仍 **28 通過／6 未達標／35 待驗**。

### 2026-12-19：片頭／尾模式辨識（V10 主機驗證）

- 593 TV 原本把有來源標記的「自動」與手動關閉畫成相同文字，兩者的起播與片尾行為卻不同。僅 Leanback 顯示分別標為「片頭／尾 · 自動／關」，不改模式預設、手動時間、播放、歷史與預載；563 僅作行為對照。
- 真 TV 上下鍵處理及長按回呼、既有標記判定和三語資源在主機候選 27／27，舊模式歧義以 9／9 對照重現。這一節未上 Android 或海信、不構成 V10 整列通過。

### 2026-12-19 21:49：跨設定檔播放與收藏有真證，回 A 選卡待驗（V06）

- [#50492847083](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50492847083)／job `155799118611`／`c53f76fb`／attempt 1。122 個編譯輸入全過，完成組包、一次性試簽、Android 11 API 30 x86_64＋`libndk_translation` 開機，ARM64 實際裝入 SHA‑256 `267faf23de436050b443a82e8a2ded5bdb593f55266913b93ef7122281e619ce`。
- **4／6 真通過**：A 播點保存、B 獨立正常起播、B 不沿用 A 播點且歷史可分、兩設定檔收藏同時可辨。A／B 前兩次普通 Back 到原首頁後，都有兩次完整同 App 的 MediaSession 與 PlaybackService 釋放證據。
- **未驗**：切回 A 已到原首頁與歷史卡可見，但預期下鍵未相符於歷史卡焦點（`V06_PROFILE_HISTORY_FOCUS_NOT_MOVED`），未按確認鍵開片。回 A 續播與最後一段正常退出沒跑，不能據此判產品續播壞。Android 9、實體海信、真實來源未驗。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50492847083/artifacts/17312661728) 578 B ZIP、單一 635 B JSON（SHA‑256 `a05df910740bb36c131b6848069d9ff8cd2e016aca2f9163dfca7b5d8884cc2d`）。run／attempt／來源／實裝皆相符，`ANDROID_READY / INCOMPLETE`，恰上述四個證據階段；清理成功，沒有 APK 工件。正式仍 **28 通過／6 未達標／35 待驗**。

### 2026-12-19：跨設定檔 V06，定位到歷史列焦點判據

- [#50495634255](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50495634255)／job `155807665337`／`9049ea37`／attempt 1。122 個編譯輸入鎖定驗證、試簽、Android 11 API 30 x86_64＋`libndk_translation` 都已完成；ARM64 裝入 SHA‑256 `f2028181b3e8abff013055766979825af106ec0505befc49a5b185b629122905`。這是模擬器，不是海信實機。
- **通過 4／6**：A 播點保存；B 正常播放；B 的獨立歷史及不同位置；兩設定檔收藏。兩次普通返回都已驗同 App 的工作階段釋放。
- **未達測具判據**：往歷史列移焦後，測具報 `PROFILE_CARD_GEOMETRY_CHANGED`。TV 原始碼的首頁在離開首列時會收起工具列，進而改變列表的可視範圍；用這種版面可在主機重現同一拒絕，不能把它判成產品不會續播。
- **未跑 2／6**：未向歷史卡送出確認鍵，未驗從 A 歷史續播或續播後的普通退出。正式仍 **28 通過／6 未達標／35 待驗**。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50495634255/artifacts/17313960833) 為 576 B ZIP、單一 635 B JSON（SHA‑256 `f742517aa527e58e4d0410171f1511eb4baf1b9247e6ca0e257d15150cf90b58`），run／attempt／來源和實裝均已核；`ANDROID_READY / INCOMPLETE`，四項證據與執行日誌相同。試簽物清理成功，沒有 APK 工件。

### 2026-12-19：跨設定檔 V06，從歷史單按續播與正常退出

- [#50498925823](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50498925823)／job `155817702190`／`d669df58`／attempt 1。122 個編譯輸入全過；完成組包，一次性試簽，Android 11 API 30 x86_64＋`libndk_translation` 開機，ARM64 實際裝入 SHA‑256 `845f294060240fa4b5eef4614d4f283785f2be51c9fb7ddd8cc63c35925e1e18`。
- **6／6**：A 先實播並保存位置，B 實播並有獨立位置和歷史，能分辨兩個設定檔的收藏。正常遙控往下、同首頁工具列確實收起，見到唯一同片歷史卡焦點後只按一次。A 從已保存位置續播，讀到新影片與播放位置前進，不把遲到的零點起播當成續播。普通 Back 後確認同 App 工作階段釋放，回功能列再核收藏。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50498925823/artifacts/17315375390) 為 580 B ZIP／單一 666 B JSON，JSON SHA‑256 `cd8315281124638a9b0d2616d35e9ef449e328c504f403f111a912ae020d6839`。已下載核對 run／attempt／來源、實裝和六項證據；`ANDROID_READY / VERIFIED_TV_ARM64_VOD_PROFILES`，清場成功，不包含 APK。
- 正式清單 **29 通過／6 未達標／34 待驗**。本輪沒有驗 Android 9、真實海信 TV、使用者片源或 Xray。

### 2026-12-19：V10 自動片頭／片尾，正常 TV 入口

- [#50501688759](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50501688759)／job `155826244980`／`6ca25340`／attempt 1。122 個固定編譯輸入全過；一次性試簽後在 Android 11 API 30 x86_64＋`libndk_translation` 實際裝入 ARM64，APK SHA‑256 `98b1b07cd8bfc2ad75d911192019c3d4f82e2c5617cef09b7594a080920d9004`。
- **自動片頭／片尾子項 3／3**：普通 TV 來源→片庫→同一劇集。第一集是 76 秒自製 H.264，起播後由同播放器的同集位置排除零點起播，證實 12 秒片頭跳過；約 56 秒的片尾標記觸發提前進第二集，有正確新片名、合成媒體完整回應和新的播放位置前進；普通 Back 後確認播放器釋放。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50501688759/artifacts/17315771935) 為 568B ZIP、單一 637B JSON（SHA‑256 `43fc662239a4dac4fc2f4632d3e9ea915ded7cd8d2f012d45b49490c6fd4314c`），已下載核對了 run／attempt／提交、安裝包和三階段，終態 `VERIFIED_TV_ARM64_VOD_AUTO_MARKERS`。清理完成，沒有 APK 工件。
- 這不當作 V10 整列通過：手動模式、回到同集循環、分集重繪及真預載還沒完整驗收。正式仍 **29 通過／6 未達標／34 待驗**，未驗 Android 9／海信。

### 2026-12-19 23:24：V10 手動片頭／片尾的暫停與同集續播

- [#50504610001](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50504610001)／job `155835259516`／`d706791d`／attempt 1，23:46 結案。固定依賴、TV App、一次性簽署、UI 助手 78,028B 和 Android 11 API 30 開機通過；在官方 x86_64 AVD＋`libndk_translation` 實際安裝 ARM64 APK，SHA-256 `df8f07280294f49828ddc919c4fd6d1b8ab1552b71c367a74445aed8d8383b40`。
- **手動子項 1／4**：正常 TV 片庫起播、同片全螢幕暫停並核對位置。第一個片頭 OFF 階段 `V10_MANUAL_MODE_OP_OFF_OWNER_CHANGED` 未取得完整證據。舊碼同時涵蓋焦點／畫面讀取與視窗換主，不能單由此斷言是否已按鍵或產品改值。手動片頭／片尾讀回、同片原位續播、普通 Back 釋放未驗。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50504610001/artifacts/17317735626) 為 546B ZIP、單一 579B JSON；已核對 ZIP SHA-256 `8540101026554a927e42b592e18d5ef613af32b716cf0dc2415d77b0771c0c4e`、JSON SHA-256 `00a1b1200b89531a86836d425e925aa794c6a703ff7b977e7c844b1a0c1ffc2f`、run／attempt／提交／實裝 APK。唯一階段是 `PAUSED_STOCK_VIDEO_OWNED`，終態 `INCOMPLETE`。工作清理完成，不等於普通 Back 放行；無 APK 上傳或發布。
- 正式仍 **29 通過／6 未達標／34 待驗**。上一輪自動片頭／片尾 3／3 不變；Android 9、物理海信、真實片源及聲音仍未驗收。

### 2026-12-20 00:08：V10 下一集預載、單集循環

- [#50507511354](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50507511354)／job `155844247438`／`d3101790`／attempt 1。固定依賴、一次性試簽與官方 Android 11 API 30 開機；x86_64 AVD ＋ `libndk_translation` 實裝 ARM64 APK，SHA-256 `9183a436cc9da75b1b438941fac45c31f5595b302824868ceb3a6062108ca6f2`。
- **下一集預載 5／5。** 開啟 EXO 與預載；E01 仍在播放時，第二集已解析並完成合成媒體 HTTP 傳輸。普通遙控下一集後證實新集名、同一播放程序、進度前進、無第二次解析，普通 Back 釋放。這證明下載／接續播放，不證明提前開始解碼或實際音訊輸出。
- **單集循環 1／4。** 同包全新資料只證實 EXO 與預載關閉。在 `V10_REPEAT_RUNTIME_REPEAT_UI_NOT_WITNESSED` 停止，未證實按鈕選中、同集回到片頭復播或普通 Back 釋放。舊收據沒有足夠觀測判定該輪產品故障或特定 UI 根因。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50507511354/artifacts/17318600918) 為 628B ZIP／779B JSON；已核對 APK、提交、run、job 及 attempt，JSON SHA-256 `8058f09b21b4c1e0114c1e4979f5b8e78b24987eb9b98c3fbbaf2bd6f25d2006`，終態 `INCOMPLETE`。工作流程另在暫存目錄清理步驟收到 `L04_STAGE_SCOPE`；不聲稱此輪主機目錄有經工作流程刪除。未上傳 APK 或發布。正式 69 項維持 **29 通過／6 未達標／34 待驗**；不屬 Android 9 或海信實機驗收。

### 2026-12-20 00:36：V10 手動設定、分集重繪、單集循環

- [#50510434209](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50510434209)／job `155853291171`／`68dc0407`／attempt 1。鎖定依賴與一次性試簽通過；API 30 官方 x86_64 AVD ＋ `libndk_translation` 開機，同輪實裝 ARM64 TV APK SHA-256 `1b59e8e05943d5096a3d657ca9890aad40420848e56f9fc00523d34fecbc94f2`，三個分案各用乾淨 App 資料。不是 ARM 實體設備或 Android 9。
- **手動片頭／片尾 0／4。** 在第一階段 `V10_MANUAL_PAUSE_EDGE` 未取得同片暫停位置邊界；本次沒有手動模式讀回、同片恢復或正常返回釋放證據。先前1／4不計入同一次，本次失證不能單獨判定產品暫停功能有故障。
- **分集重繪 2／5。** EXO／預載關閉、普通片庫詳情確實只有原本一集。後續於 `V10_REDRAW_RUNTIME_ROW_DUMP_UNWITNESSED` 停止；即時分集列未取得合格視窗觀測，沒有新分集選擇、播放或正常釋放證據。錯碼不區分樹未就緒、輸出格式或內容沒更新，不能據此判定 App 未重繪。
- **單集循環 4／4。** EXO／預載關閉，正常遙控選中循環並讀回；同一集回到自己的片頭且播放時鐘再次前進，普通 Back 驗證工作階段釋放。沒有接續到另集充當循環。
- **臨時包／簽章工作區已由這次流程清除。** [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50510434209/artifacts/17319068629) 為 641B ZIP、單一 814B JSON，已逐位元核身份與測項；JSON SHA-256 `7d5bdf36ef23d5b2c52aaf9f5f6b4beac1d6078337d5752b31258a5939abe797`。整批終態 `INCOMPLETE`，沒有 APK 上傳或發布，正式仍 **29 通過／6 未達標／34 待驗（69 項）**。

### 2026-12-20 01:02：直播匯入與來源拒絕補驗

- [#50512854772](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50512854772)／job `155860792289`／`08617f65`／attempt 1。官方 Android 11 API 30 AVD 經 x86_64／`libndk_translation` 開機，ARM64 TV APK 已驗安裝，SHA-256 `de856550036057f085c068c21e30821cba0f2002443aeb6c754e60a804142323`。
- **普通匯入 0／4。** 在 `L04_IMPORT_STORAGE_FOCUS_NO_PROGRESSION` 停止：測具未證實設定焦點按預期移動，沒有 TXT 播放、自訂 M3U 標頭、錯誤拒絕或手動重選的合格證據。未區別是哪個設定列阻擋，不能推成播放器、片源或標頭功能已測失敗。**非零空白分案 NOT_RUN**，本機替身的通過不列為 Android。
- 工作區和一次性簽章清理步驟成功，沒有 APK 上傳。[唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50512854772/artifacts/17320985466) 為 535B ZIP／550B JSON，已核同 run、attempt、提交、job 與實裝 APK；JSON SHA-256 `d28cb81c62c7c88e326fe0ab8bbbe4b18a876c3d05d04554b776be689be3c040`，終態 `INCOMPLETE`，沒有播放階段。69 項維持 **29 通過／6 未達標／34 待驗**。

### 2026-12-20 01:23：手動片頭／片尾與動態分集的定向補驗

- [#50515066921](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50515066921)／job `155867613835`／`ff7fa449`／attempt 1。一次性試簽與 Android 11 API 30 官方 x86_64 AVD＋`libndk_translation`；實裝 ARM64 TV APK SHA-256 `26b5531935fd5789ec278e993d7a945b42500ba71ffb22c04c538f6c9e181fc7`。同 APK 分開清除資料後只跑以下兩項，沒有重跑循環或預載。
- **手動片頭／片尾 1／4。** 同片原工作階段暫停並核到位置。本次越過上輪暫停位置門檻；首次片頭操作之後，`V10_MANUAL_MODE_OP_OFF_POST_KEY_VIEW_UNWITNESSED`。未證實切換成功、同集續播或正常返回釋放；錯碼沒有分出是控制列開啟還是後續遙控動作的讀回。
- **動態重繪 2／5。** EXO／預載關閉，更新前只有原本一集。已進到新分集即時觀測，`V10_REDRAW_RUNTIME_LIVE_ROW_ACCESSIBILITY_WINDOW_CHANGED` 阻止後續按鍵。官方 Android 11 的無障礙連線重註冊可取到新的 ID；這輪只證實觀測 ID 不同，不能單憑此推定 App 換頁或未重繪。新分集選取、播放和正常釋放未驗。
- 工作區和一次性簽章清理成功；[唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50515066921/artifacts/17321203195) 604B ZIP／單一 696B JSON，已核 run、attempt、job、提交與實裝 APK；JSON SHA-256 `9afc338247c3da579dfd27985f3dfc0bdf27bdeec5bca5b489d8a08cd690e250`，終態 `INCOMPLETE`。無 APK 上傳／發版，正式仍 **29 通過／6 未達標／34 待驗（69 項）**，不屬 Android 9 或海信實機驗收。

### 2026-12-20 01:46：正常首頁移焦後的直播匯入補驗

- [#50517559776](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50517559776)／job `155875414559`／`e6f72dbd`／attempt 1。Android 11 API 30 官方 x86_64 AVD＋`libndk_translation`；只實裝一次性試簽 ARM64 TV APK，SHA-256 `513f546a3e4df0c2a0ffda264d85ca109563987ffaf7729f754accbf3863f9c7`。
- **TXT 合成匯入、同台實播與 Back 釋放已通過（本輪 1／4）。** 後續 M3U 在 `L04_IMPORT_URL_SCOPE` 停止，尚未送給 App。舊測具只接受檔名小寫字母與點，但其固定檔名 `atlas.m3u` 含數字；對照同次嚴格合成路徑的本機測試確實重現，這不是 M3U 產品解析或實播失敗。
- M3U 標頭、拒絕及手動重選、非零空白仍未驗到。工作區與一次性簽章清理成功。[單一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50517559776/artifacts/17321524866) 為 560B ZIP／595B JSON，已核當次身份、實裝 APK 及唯一階段；JSON SHA-256 `823988a2054af518204f299060645aa69ce0d65b1ea798b9bed2c21d7568b7b5`，整批 `INCOMPLETE`。無 APK 上傳或發版；正式仍 **29 通過／6 未達標／34 待驗（69 項）**。

### 2026-12-20 02:11：M3U 自訂標頭與來源拒絕補驗

- [#50520307418](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50520307418)／job `155883964354`／`7c388894`／attempt 1。Android 11 API 30 官方 x86_64 AVD 經 `libndk_translation`；ARM64 試簽 TV APK 確認實裝 SHA-256 `4604a1290f2fc74c8f928a24e62b99e5b970a458399e37781d084e211ed05acf`，未重跑已驗 TXT、STRM 或切線。
- **M3U 子項 1／3。** 從原 TV 設定匯入合成 M3U，伺服端驗必要自訂標頭及按鍵後完整媒體，同一台的播放位置向前，正常 Back 已釋放。後續 `L04_IMPORT_ERROR_NOT_WITNESSED` 沒把收到完整錯誤回應與提示入佇列分開，不能據此判產品是否提示；未證手動重選來源或重新播放。非零空白分案 **NOT_RUN**。
- 臨時試簽工作區清理成功。[唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50520307418/artifacts/17323611064) 是 568B ZIP／607B JSON，已核同 run、attempt、job、commit、已裝 APK 及 M3U 階段；JSON SHA-256 `017cf73ada39ecf9406b7c4f4092cec45410ae008d977787384af05d061abca6`。整批 `INCOMPLETE`，沒有 APK 上傳或發版；正式仍 **29 通過／6 未達標／34 待驗（69 項）**，Android 9／海信未驗。

### 2026-12-20 02:39：正常手動片頭／片尾與動態分集重繪

- [#50522598437](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50522598437)／job `155891064215`／`6d82baa7`／attempt 1。Android 11 API 30 官方 x86_64 AVD＋`libndk_translation`，一次性試簽 ARM64 APK 的實裝 SHA-256 `880e3220e552e183d1fc2e50587e111064fb73ff5ad8df536d93e13bab11f1da`。分開清資料，只跑兩個未補齊子項，沒有重跑預載、循環或直播。
- **動態分集 5／5：** EXO、預載關閉；同原視窗先只有一集，原播放來源更新後出現新分集，普通遙控選新集後有本次完整新媒體、指定標題及位置前進，正常 Back 退出並釋放。兩次不同無障礙連線的 ID 不再誤判換頁；真視窗、App PID 與每次的根節點檢查仍在。
- **手動片頭／片尾 1／4：** 原集暫停有證；首個片頭「關」操作前測具報 `V10_MANUAL_MODE_OP_OFF_INITIAL_NOT_STABLE`，未證成功調整、續播或正常釋放。不能以此判定片頭／片尾功能故障。
- 本次簽章與 APK 暫存已清理。[唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50522598437/artifacts/17324462688) 是 652B ZIP／778B JSON，已核同 run、attempt、job、commit 與實裝 APK，JSON SHA-256 `d45635a0c1c5cf34e79b288b291aa55f0543c9c68c34f643dd4e2acfdccdb00e`。整批 `INCOMPLETE`，沒有 APK 上傳或發版；正式仍 **29 通過／6 未達標／34 待驗（69 項）**，Android 9 和海信未驗。

### 2026-12-20 02:59：直播來源拒絕與手動歷史復原

- [#50525455359](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50525455359)／job `155899971647`／`a98cdba6`／attempt 1。官方 Android 11 API 30 x86_64 模擬器＋`libndk_translation`，實裝一次性試簽 ARM64 TV APK SHA-256 `0531f39627aa8c1c83fc271541cd108895ea33a310ebb29f9bc969630d604f45`。只補兩個未驗階段，不重跑已驗普通 M3U／TXT、STRM 或同台切線。
- **錯誤來源 2／2。** 按鍵後取得完整帶錯誤資訊的合成回應，同一 TV 程序提示入列。從正常歷史重選舊來源，重新取到指定資料和完整媒體，同台位置前進；普通 Back 停止並釋放。未把提示入列或手動重選推成已看到提示像素或自動回復。
- **非零空白 2／2。** 收到非零空白回應後有同程序的拒絕提示入列；手動重選舊來源後重新取資料／實播，最後正常 Back。取消、現有來源長按修改後重啟、真來源、Android 9 及海信實機不計入這輪。
- 簽章與 APK 工作區清理成功，[唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50525455359/artifacts/17324918367) 579B ZIP／768B JSON，已核身份、實裝 APK、兩案和各階段；JSON SHA-256 `7e7efffd77b60f19e70f58846cbd966c8714fce0d04868b3d8a574004a622052`，終態 `VERIFIED_TV_ARM64_LIVE_SOURCE_RECOVERY`。無 APK 上傳／發版，正式仍 **29 通過／6 未達標／34 待驗（69 項）**。

### 2026-12-20 03:25：手動片頭／片尾只測未完子項

- [#50527589630](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50527589630)／job `155906594491`／`eec1a4bb`／attempt 1。Android 11 API 30 官方 x86_64 AVD／`libndk_translation`，實裝 ARM64 試簽 TV APK SHA-256 `824fa97472b6a662675a17036b36c2e58e58e14a574509607bf6ed097c3fb60c`。只有手動設定，未重跑重繪、預載、循環或直播。
- **手動仍 1／4。** 同集暫停確認；已越過上輪初始畫面失證，打開了控制列及送出方向鍵。但 `V10_MANUAL_MODE_OP_OFF_POST_FOCUS_MOVE_VIEW_UNWITNESSED` 阻止後續確認按鍵，這段讀取還不能分出焦點位置、裁切或角色識別。未驗到改值、續播或正常 Back 釋放。不等於產品已發生設定錯誤。
- 工作區／試簽清理成功，[唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50527589630/artifacts/17326346887) 是 548B ZIP／579B JSON，已核身份、實裝 APK 與階段；JSON SHA-256 `7680c64b4dc67323cca84d562281f19b84c2bd8b43bc9543e5ca8b9c5f1646c8`。整批 `INCOMPLETE`，無 APK 上傳或發版；正式仍 **29 通過／6 未達標／34 待驗（69 項）**。

### 2026-12-20 03:44：既有直播來源長按修改與冷預設

- [#50530022218](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50530022218)／job `155914238396`／`eb53738c`／attempt 1。Android 11 API 30 官方 x86_64 AVD＋`libndk_translation`，一次性試簽 ARM64 APK 已裝且 SHA-256 `200437d906aca2fb4d70ae74e75d4fd0eb85288da158566cc227f403bc1fb7a7`。本輪只跑既有來源長按，沒有重跑已驗匯入、手動重選或非零空白。
| 2026-12-20 | `378d1672` [#50533705339](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50533705339) | Android 11 ARM64 同次安裝原件已驗；既有直播來源長按子項 0／4，系統介面樹主機讀取仍逾時，沒有正式階段。試簽包與工作區已清；唯一合成 v54 JSON 542 B、身份及工件雜湊已驗。不影響既有 TXT／M3U／錯誤後手動復原的證據。 |
| 2026-12-20 | `93c5d102` [#50535936204](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50535936204) | V10 手動標記 1／4：Android 11 ARM64 全螢幕同集暫停持位已核；片頭改自動後的控制回讀未見，沒有證明片尾、同集復播或 Back 釋放。Android 安裝雜湊、試簽包清理及唯一合成回執 579 B 已核；正式 29／69 不變。 |
| 2026-12-20 | `f742cfa9` [#50538182422](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50538182422) | V10 手動 1／4：一次真正按住 OK 的測具已越過片頭自動的讀回，後一步片尾關閉焦點未證。只把同集暫停持位列為正式階段。Android 11 ARM64 同次安裝、試簽清理及唯一合成回執 579 B 已驗。 |
| 2026-12-20 | `d4b3d05c` [#50540599773](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50540599773) | ✅ Android 11 ARM64 V10 手動標記 4／4：暫停持位、六種設定讀回、同集按鍵續播前進、正常 Back 釋放；同工作階段自然前進到較接近片尾才使用短上鍵，沒有用猜焦點替代。整體清單增為 30／69；非 Android 9、實體 TV 或來源驗收。 |
- **既有來源 0／4：** 介面採樣停止於 `L04_IMPORT_UI_DUMP_HOST_TIMEOUT`，缺失在長按前或對話框內仍無法分辨。草稿取消、長按提交後拒絕、重啟保留上次來源、冷開取得新媒體和普通退出均未驗。不是產品已證持久化失敗；已過的 L04 子項原樣保留。
- 簽章／APK 工作區清理成功。[唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50530022218/artifacts/17327406296) 530B ZIP／542B JSON，已核身份、實裝 APK、無通過階段；JSON SHA-256 `0b010caef6995f0f94cd63d4138ec5ca3d454e5adadf669dc32a4cdfe71c0587`，終態 `INCOMPLETE`。沒有 APK 上傳或發版，正式仍 **29 通過／6 未達標／34 待驗（69 項）**。

### 2026-12-20 04:02：手動片頭／片尾改走正常短按上鍵的驗收

- [#50531921297](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50531921297)／job `155920143319`／`90052c6a`／attempt 1。官方 Android 11 API 30 x86_64 AVD＋`libndk_translation`，已裝一次性試簽 ARM64 TV APK，SHA-256 `bc5648bf9ef122bc4e375e6baec9cbd4abb7b2bb623e396eaedeb1bff5393976`。
- **手動 0／4。** 這次停在 `V10_MANUAL_PAUSE_EDGE_TIME_OR_POSITION_NOT_CONSISTENT`，短上鍵尚未送出；沒有改值、續播或本項正式釋放證據。不能判定新的產品入口不動，也不回溯否定上一輪同集暫停或動態分集 5／5。未重跑已驗重繪、循環、預載或直播。
- 暫存 APK 與試簽工作區清理成功。[唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50531921297/artifacts/17327364031) 為 526B ZIP／533B JSON，已核 run、attempt、job、commit 與已裝 APK；JSON SHA-256 `92c192bdbf7f6ffa393bb22157e49476c95c99a9ed0b5afaba6a3038fb0a4568`，終態 `INCOMPLETE`。無 APK 上傳或發版；正式仍 **29 通過／6 未達標／34 待驗（69 項）**。

### 2026-12-20 05:29–05:31：V10 手動標記閉環

- [#50540599773](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50540599773)／job `155947357808`／attempt 1。官方 Android 11 API 30 的 x86_64 AVD＋ARM64 轉譯，裝入當次試簽 593 TV 封包，SHA-256 `5a9c11bbcef84ea1febc53eff759f6ea46cb532c4cbed31dbe22524ed969b4f7`。
- ✅ 手動 **4／4**：原集暫停持位；片頭／片尾各三種設定都讀回；同一集編輯後續播並取得前進位置；普通 Back 返回並驗到工作階段與服務釋放。保留上一輪片尾焦點失證，不將它寫成已確認的產品故障。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50540599773/artifacts/17331930259) 為 586 B ZIP／670 B JSON，SHA-256 `3509c438c6881b0de6e84939ac356b661e14532eef6c3603e2f159a719698f97`，已校驗身份、APK、四項與 `VERIFIED_TV_ARM64_VOD_MANUAL_MARKERS`。清除當次包和簽章工作區，沒有 APK 上傳／發版。正式 **30 通過／6 未達標／33 待驗**，Android 9 與海信仍未驗。

### 2026-12-20 05:48–05:51：P10 取消選擇器後原集續播尚未證實

- [#50542557535](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50542557535)／job `155953449491`／`c94f708b`／attempt 1。官方 Android 11 API 30 x86_64＋`libndk_translation`，實裝一次性 ARM64 TV APK，SHA-256 `5a0098d437ca9c7bf52f419010d506631fbdde4804948070fb2b05a093a34f23`。
- **2／7**：試簽包與素材準備、原集實播均有證據。已在真正的 Android 選擇器送出一般 Back，未開測試外部播放器；回到原集後的續播條件沒有通過（`P10_CANCEL_CONTINUATION_UNWITNESSED`），尚不能判產品沒續播。無時間、6200 ms、0 ms 返回，以及最後正常退回釋放，這輪沒有驗到。
- [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50542557535/artifacts/17331819962) 為 555 B ZIP／598 B JSON，SHA-256 `aebb6d627e35785a8d715aaa95736b38a7c04f189c607dad3459e8849a75adb5`，驗身份、試簽 APK 和兩階段；`INCOMPLETE`。試簽工作區已清，未上傳 APK。
- 本機使用原樣 MediaSession 解析器和合成裝置，重現舊測具在正常開選單耗時超過 12 秒時，拿開選單前舊位置誤拒 Back／無時間返回。新版改取同集同 owner 的操作前真正位置，仍需兩次新發布、時間與位置前進；跳到零、停住、錯窗／owner 不算過。本機 38＋4 通過（含伴隨程式 15 個類型／一般 Intent 契約）；測具結果不算 Android 結果。正式 **30 通過／6 未達標／33 待驗（69 項）**，Android 9／海信未驗。

### 2026-12-20 06:15–06:17：P10 回到原集，畫面是否持續前進仍未證實

- [#50545049192](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50545049192)／job `155961272038`／`7a9abd02`／attempt 1。官方 Android 11 API 30 x86_64＋`libndk_translation` 實際開機；同輪試簽 ARM64 593 TV APK 實裝 SHA-256 `01068a5219b9262c41f332027c81d1202d3a7dec705c4ff9e59bab201c6a1e16`。
- **2／7**：實裝與原集實播有證據。取消系統選擇器之後，已觀測原視窗、原程序、同集新發布的 PLAYING，且第一筆位置在正常返回區間；第二筆可證時鐘繼續前進的資料未出現（或不滿足位置／時間對照），回 `P10_CANCEL_FORWARD_PROGRESS_UNWITNESSED`。不能判定畫面真的停住，也不能把單一狀態當成續播。外部伴隨播放器無回傳時間、6200 ms、0 ms 和最後退出未跑。
- [Android 11 原始碼](https://android.googlesource.com/platform/frameworks/base/+/android-11.0.0_r1/services/core/java/com/android/server/media/MediaSessionRecord.java) 的 dumpsys 讀儲存的 PlaybackState，控制器推估位置是另一條路徑；不以推估時間充當真實前進。產品取消／同集／不帶位置／0／6200 的 Java 方法投影本機 12／12，這也不是 Android 實測。
- 已清同次試簽工作區，無 APK 上傳。GitHub 確認 [唯一合成回執工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50545049192/artifacts/17332783598) 為 555 B ZIP，metadata SHA-256 `60783906010694ee0e766ce7eb5a35d7fc553d4da2a54d6ee521ad597dfbf8e6`。官方 ZIP API 未交付內容，工件頁下載逾時；此次判定依可核 job 日誌，未聲稱回讀 ZIP 內 JSON。正式 **30 通過／6 未達標／33 待驗（69 項）**，投放、畫中畫、Android 9 與海信仍未驗。

### 2026-12-20 06:41–06:43：P10 取消系統選擇器後原集畫面繼續前進

- [#50547735303](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50547735303)／job `155969632724`／`4f700dc4`／attempt 1。官方 Android 11 API 30 已開機，x86_64 AVD＋`libndk_translation`；同輪一次性試簽 ARM64 TV APK 已實裝且核對 SHA-256 `b31f7ebe1845c31f684f386c8820e58c1d32fd59d5ce11032a06bbeb9e069fed`。
- ✅ **3／7**：試簽包和固定合成素材就緒；原集實播；從 Android 系統選擇器正常 Back、未啟動伴隨播放器，同一窗／程序／同集的播放畫面時碼再次前進。只讀合成畫面時間碼，沒有上傳影像。
- ❌ 再次開啟選擇器時停在 `P10_CHOOSER_INPUT_FOCUS_UNWITNESSED`；不把測具失證當成外部播放器產品故障。⬜ 無回傳時間、明確 6200 ms、明確 0 ms 和最後的正常退出釋放均未驗；投放及畫中畫未跑。
- 試簽暫存、APK 和金鑰已清；未上傳 APK。GitHub 顯示 [唯一去識別合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50547735303/artifacts/17333758630) 為 577 B ZIP，metadata SHA-256 `45c7f31a98b1c377c80f614db7648400de5c09dc4add6151ea1809a31147fa63`；官方工件下載未交付送驗位元，結果以實際 job 日誌為據，不聲稱已回讀內部 JSON。正式仍 **30 通過／6 未達標／33 待驗（69 項）**；Android 9、原生 ARM、海信實機未驗。

### 2026-12-20 07:01：L06 已驗 Android 開機與安裝，節目表案例未執行

- [#50549794792](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50549794792)／job `155976092840`／`e032e7cb`／attempt 1。官方 Android 11 API 30 x86_64＋`libndk_translation` 確實啟動，裝入同輪 ARM64 593 TV 試簽包 SHA-256 `428eaae2ff23b80b87485396fbbf7b3c63f9de22e1e886b4a8944d7e550b7e41`。
- ⬜ 跨午夜、冷啟快取、晚到節目回應全部未執行。Android job 在測具讀固定合成影片後出 `ValueError`。本機以同一 checkout 檔和真正回執流程重現：舊讀檔器把一般 0644 素材視作必須 0600 的回執，驗裝後零案例。修正後只接受固定檔案、正確型別與擁有者以及完整已鎖 SHA，壞位元、連結、錯權限仍拒，私有回執契約不變；11／11 本機（含兩個假裝置分派），不是 Android 通過。
- 已清當輪試簽、APK 與金鑰工作區。唯一 [去識別工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50549794792/artifacts/17335545195) 498 B ZIP，metadata SHA-256 `07a29a16064c495eae6e20c99b308c36878b92221243fb181a71a65cea8e4229`；以上採已核的實際 job 日誌。正式 **30 通過／6 未達標／33 待驗** 不變。

### 2026-12-20 08:13–08:15：Android 11 空節目、回看快轉與備線切回直播

- [#50556081087](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50556081087)／job `155995675767`／`ebefa975`／attempt 1。Android 11 API 30 x86_64＋`libndk_translation` 已真的開機；同輪試簽 ARM64 TV 593 APK 裝入 SHA-256 `aeafc611387e3fd9de4ea2d8097617abbf4fd1a60f8147c05d250ec9611e4744`。
- ✅ **空節目表 3／3**：收到空 XML、原台持續實播；普通 Right 維持頻道清單和同台進度，未換線；正常 Back 返回並釋放。
- ✅ **回看、快轉與備線 4／4**：含不同節目來源時區的合成 XML 對到指定 UTC 回看片段，完整新回看內容且同台時鐘前進；只送一次正常快轉、仍是同回看；遙控切換後取得備線新的直播內容，線名及時鐘匹配；正常退出及釋放。沒有改 Android 時區設定；不是 Android 9、原生 ARM 或海信實機。
- 已清同輪暫存 APK 和試簽工作區。僅上傳 [合成文字回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50556081087/artifacts/17338070878)，GitHub metadata 顯示 656 B ZIP 和 SHA-256 `2a7c8e44f0a1860eaea64cce5dab8dc412a111ae0500b3bc612b5f24719fd235`；一次官方工件取回逾時，未讀內部 JSON，以實際 job 日誌的 7 個階段及卸載為據。
- 本窄批 2 組通過、0 未過、0 未跑。與先前已核真機模擬的普通回看結束自動回直播 5／5 合看，L07 從待驗升為通過；首兩個正式清單區塊現為 **31 通過／6 未達標／32 待驗（69 列）**。不回填歷史各輪舊總分。

### 2026-12-20 08:33–08:34：P10 選擇器列表新辨識仍未在 Android 命中

- [#50558524985](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50558524985)／job `156003448166`／`506a31ae`／attempt 1。Android 11 API 30 x86_64＋`libndk_translation` 真正開機及驗裝；ARM64 593 TV 試包 SHA-256 `03f375850f36443b44f91eccdc94c34746366a0b2d67c57d6b59ea41c004a4fa`。
- ✅ **2／6**：同輪固定試包與合成素材、同集同窗正式實播。❌ 真 Android 停在 `P10_CHOOSER_NONCANONICAL_INPUT_FOCUS`，沒有機上 Tab 或啟動伴隨 App；建置前 50 個本機測試的 Tab 訊息不是機上操作。⬜ 無回傳時間、指定 6200 ms、指定 0 ms、最終普通 Back 釋放未驗。上一輪獨立取消通過仍有效；投放與畫中畫未跑。
- 試簽工作區已清。[唯一去識別合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50558524985/artifacts/17339081067) GitHub metadata 為 559 B ZIP、SHA-256 `c5a31687ef0540b85dca4cfcd47dbf83b1593360ed4b0941da169c870921b7ce`，未能在唯讀工作環境載入並解出 JSON；判定只依實際 job 日誌。正式仍 **31 通過／6 未達標／32 待驗（共 69 列）**。

### 2026-12-20 08:53–08:55：L06 冷啟新媒體與節目表快取已驗，慢回覆仍待驗

- [#50560383617](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50560383617)／job `156009364371`／`ac26b43b`／attempt 1。Android 11 API 30 x86_64＋`libndk_translation` 開機並實裝同輪試簽 ARM64 TV 593 SHA-256 `0c087972c8e27fe6e0aacf163494fb4cd1ab4c815310e6708410b3763b1f1197`。
- ✅ **冷快取 2／2**：跨午夜合成節目列、正常播放和 Back；全新程序正常開回同台，實收完整新媒體並再次見節目列，沒有試送或重取 XML。先前「冷啟 XML 和媒體」合併失證已不能代表快取壞；此次確實通過新媒體及冷查 XML 的核對，不宣稱先前具體是哪個輸入失證。
- ❌ **慢回覆 0／1**：照這次的實際分支，本來已確認 B 節目列及 B 實播位置前進，較後再讀節目列停在 `GUIDE_LATE_LG_SECOND_ROWS_UNWITNESSED`。日誌沒有證實是在明確放出舊回應之前或之後失證，也不以清理期間結束連線充當產品驗收。未驗成舊回覆送達且 B 節目表持續不變，沒有新增整列通過。
- 已清試簽工作區，未上傳 APK。僅有 [一次性去識別文字工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50560383617/artifacts/17339601593)（GitHub metadata：585 B ZIP，SHA-256 `7aedf28065ec552c1622cc776b85f7704a0d9d5c536e1cd9d7bc26595f885cfa`）。上面按實際 job 日誌記錄，不當 ZIP 內 JSON 已回讀。正式 **31 通過／6 未達標／32 待驗，共 69 列**；Android 9、原生 ARM 或海信實機未驗。

## 2026-12-21 — Android 11 點播線與彈幕管理（ARM64 轉譯、合成媒體）

正式清單暫維持 **32 通過／6 未達標／31 待驗（69 列）**。以下是同一 TV 產品樹的細項，不算 Android 9、海信實機、真實來源或完整聲音驗收。

### V04 點播換線

- [#50705739940](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50705739940)（`573a75f7`）**1/4**：正常片庫同集取得完整合成 H.264，實際 EXO 播放，兩段畫面及獨立播放器時計吻合。返回詳情後未證可操作的分線列，尚未送切線鍵。
- [#50709278851](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50709278851)（`52c88157`）**尾段 0/3**：新 APK 真開機與安裝；起播主線同集／完整新片段／時計只作前置、不重計首畫面。讀分線列無有效回執（`V04_FLAG_READ_WIRE_UNWITNESSED`），正常換線和備援未驗。
- [#50712343209](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50712343209)（`a2453e2b`）**尾段 0/3**：只更正測具中 API 30 不支援的 Java 呼叫。真 Android 11、原集 EXO、主線新完整片段與時計再確認，但不重計。這次回來的是有效拒絕 `V04_FLAG_READ_ROOT`，詳情畫面根節點未獲證實，沒有送切線鍵。換線、失效轉備援、最後正常退出仍未證；此碼不是產品換線故障的證據。[單一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50712343209/artifacts/17400994979)（ZIP 519 B），測試 APK 與工作區清理成功。

- [#50718958019](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50718958019)（`16c0233b`）真 Android 11 ARM64 尾段 **3/3**：只修唯讀驗證器的根視圖等待與失證分類，未改播放器。正常遙控換線後驗到同集、另一線的完整合成媒體、前進時計與實際畫面；下一條 HTTP 404 後自動轉到備援，同集實播，沒有再送第二個換線鍵。普通返回、工作階段／服務釋放，以及 APK 與工作區清理均完成。[單一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50718958019/artifacts/17404038761)（ZIP 591 B）。與先前主線畫面合讀為合成換線路徑 **4/4**，是同產品樹不同輪的證據，不是同一試簽 APK 的全表結果；真實來源、聲音實出、一般斷線恢復、Android 9 與海信未驗，69 列總表不變。

### P09 同集彈幕密度與顯示開關

- [#50715045719](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50715045719)（`34925291`）實際 Android 11 ARM64 轉譯開機、正式 TV 測試 APK 與唯讀測具的同次試簽／安裝核對均通過。正常同集開始播放，測具要求的完整合成影片、當輪彈幕查詢與 XML，以及同集時計向前的兩筆無字影格前置已跨過。
- 管理細項 **0/6**：首個預設「三行頂部＋獨立底部」的正面影格未證（`P09_MGMT_OPTICAL_FULL`），未操作一行、關上部、重開或復原。單一失證碼未區分文字未出、實際幾何／顏色不符、或擷取時間窗不合，不能說產品功能故障。舊跨集 [#50350139634](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50350139634) 的 **5/5** 不變、未重跑。
- 例行清理與回執校驗／上傳成功。[單一去識別回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50715045719/artifacts/17402713937)（ZIP 521 B），沒有上傳 APK、畫面或配置。

- [#50721366796](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50721366796)（`0cb5d896`）在同一產品樹的 Android 11 ARM64，仍用同一合成影片，測件給不同次正常到期的出字時段，維持「同次＋同窗＋播放時計」門檻。實際看到一筆同窗、同集且獨立播放時計吻合的「三行頂部＋底部」字形（`FULL_CORRELATED_SINGLE`）；沒有形成合格的第二筆配對，管理細項正式仍 **0/6**。此結果不是彈幕沒畫或產品故障，也不等於完整密度已過；一行、關頂部、重開尚未跑到。試簽包與工作區已清理，[單一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50721366796/artifacts/17405401276) 的 ZIP 為 521 B，未上傳畫面、APK 或設定。

- [#50723773709](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50723773709)（`cd205b70`）實際 Android 11 ARM64 正常開機、一次性試簽和裝機已核對。測具在同一次唯讀連線內取兩筆畫面分類，至少一筆符合「三行頂部＋底部」、同集和獨立時計，但仍未形成可計分的同次配對（`FULL_CORRELATED_SINGLE`）。管理驗收仍 **0/6**，並非沒畫彈幕；密度與開關按鍵、重開讀回仍未跑到。普通測具清理與[單一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50723773709/artifacts/17405249613)（ZIP 520 B）成功，沒有上傳 APK 或畫面。

- [#50727239216](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50727239216)（`49a8f72a`）Android 11 ARM64 轉譯真開機、同次試簽與 SHA 核裝。以同集播放器時計指定第一筆擷取的短時間窗，仍要求兩張實際畫面同一段、同視窗與時計向前。此次精確分因 `FULL_CORRELATED_SINGLE_OUTSIDE_CUE`：一張符合「三行頂部＋底部」及同集時計，另一張同類字形的影片時段未落在可計分的同次彈幕取樣窗，並非沒出畫。因此管理仍 **0/6**；一行、關頂部、重開與復原均未執行，不判為產品故障、不重跑已過的跨集。試簽工作區清理完成，唯一 [合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50727239216/artifacts/17407483802) 為 522 B ZIP；沒有 APK 或畫面工件。總表 **32 通過／6 未達標／31 待驗**維持。

### A08 模組頁與缺少選配模組

- [#50729573842](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50729573842)（`d7a26420`）Android 11 ARM64 轉譯真開機、組包、一次性試簽和同版 APK 的安裝 SHA 核對完成。從正常首頁進入設定，已確認進到本程序的模組活動；清單結構／焦點判據未獲證（`A08_MODULE_LIST_NOT_WITNESSED`），所以整段子案 **0/3**，尚未選 BD-J 或核對其缺模組對話框、返回與原首頁。沒有點 Check、下載、測試、移除或載入模組，不據此判產品故障。已清本輪試簽與暫存，唯一 [合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50729573842/artifacts/17408602217) 為 520 B ZIP，未上傳畫面、APK 或設定。正式表仍 **32 通過／6 未達標／31 待驗**。

- [#50732762628](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50732762628)（`496c479a`）Android 11 ARM64 轉譯真開機、一次性試簽與安裝 SHA-256 `4ef19dc47ada5cee1ebc047d37b646e9da5206ba1ecbcc25415ca5857d828635` 一致。普通遙控已跨過前輪：同窗口真顯示有序的 MPV／OCR／BD-J 行且讀到真焦點。下一個 `A08_MODULE_ABSENT_STATE_NOT_WITNESSED` 未證 BD-J 缺少狀態（現有回執未能區分可見狀態與套件核對），故正式子項維持 **0/3**。沒確認 BD-J 或執行 Check、下載、測試、安裝與更新，缺模組對話及普通返回尚未執行；不是產品故障證據。試簽及工作區已清，唯一 [520 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50732762628/artifacts/17410496084)，無 APK 或畫面上傳。
- [#50739330865](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50739330865)（`e7933bc0`）**NOT_RUN**。既有 Android 流程已核對標記、合成收據及隔離 runner，但正式伴隨編譯前置 `istack-commons-runtime-3.0.8.jar` 回 HTTP 429，沒有 Retry-After，未重試。沒有組包、開機或執行任何模組動作；前一輪實機缺模組判據仍未證。本輪測具的唯讀等待和負例通過主機，不能視為 Android 通過。僅上傳 [459 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50739330865/artifacts/17411633145)。
- ✅ [#50741244077](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50741244077)（`71aef0e2`）Android 11 ARM64 轉譯，模組缺件子項 **3/3**。原 IstacK 由固定 checkout 命中，完整編譯前置 122/122，未重試；本輪試簽與實裝 593 SHA-256 一致（`398e60f6…16c5`）。普通遙控打開模組列表，同窗驗到 MPV／OCR／BD-J 三列與實際輸入焦點；進入未裝 BD-J 的資訊對話框，沒有可執行的測試，普通 Back 經原模組列表、設定回到同一首頁。沒有按 Check、下載、測試、安裝或更新；實際模組載入、停用與故障恢復未驗，不把子項升成整列。試簽和工作區清除，唯一 [556 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50741244077/artifacts/17413481080)，未上傳 APK 或畫面。

### A06 無痕模式對實際觀看歷史

- [#50979872408](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50979872408)，`15f3025f886c6be7355db0be5595ab5e1a5e06a5`，job `157385132717`，attempt 1。Android 11 API 30／KVM x86_64，ARM64 轉譯，05:33:48 UTC 真開機；05:33:56 UTC 核對同輪試簽 TV 593 與實裝 SHA-256 `200b4ae40f94130ef1499e62bcd238cfb30ef08d52e50b97885b9e35f86f4799`。只跑已安裝的 stock TV APK。
- **3／3**（2026-12-22 UTC）：05:35:07 關閉無痕、正常播兩部合成片後可見 A／B 歷史；05:37:07 開啟無痕後重看 A／另看 C，正常退出並換新程序，歷史只移除該次重看的 A、未寫入 C、既有 B 仍在；05:39:04 停用無痕並再看同一 C，普通退出與第二次冷啟動後，B／C 可見、A 不復出。五次各取新的完整合成影片、同片播放工作階段前進；以普通 Back 回首頁及 MediaSession／播放服務釋放核對，不讀產品私有資料庫。
- 測得的是同一合成來源的冷啟歷史契約，不宣稱暖首頁立即更新、帳戶或多設定檔同步、真來源、Android 9 或海信實機。主機另有精確 593 歷史方法 JVM 14／14、真 SQLite 合成資料落點和兩個負對照；主機結果不替代 Android。本輪維持整表 **32 通過／6 未達標／31 待驗（69）**。
- 已移除本輪反向路由，正常卸載、清試簽工作區。唯一 [561 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50979872408/artifacts/17514778266)，ZIP SHA-256 `2420afbe3e14ada773c83772de832004aefe2309729966f3e7c7ff72244517dc`；688 B 單一 v96 JSON SHA-256 `3c4b263a14cd34804cc177fa158899326ad4a03edf011d175930fa248e0c0031`，核對相同 run／attempt／提交／APK 與三條正式日誌，沒有上傳 APK、畫面或音訊。

### P07 專用媒體鍵（與時間條導航分開）

- [#50983773735](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50983773735)，`6b1708aa27256ad5675763dfcdb31279f6393077`，job `157397826970`，attempt 1。2026-12-22 06:03:27 UTC Android 11 API 30／KVM x86_64 真開機，ARM64 轉譯；06:03:39 核同輪試簽 TV 593 與實裝 SHA-256 `62614a5d0fa9955c247cf1e1bce33152dece2253c479bd5f1c1b13ad00f0f706`。切到既有單 stock 封裝，未建／簽／裝舊助手；未改產品。
- 專用 Pause、快轉、倒轉、Play／退出 **0／4**。正常 VIEW 開啟指令已回執，06:04:13 UTC 在完整合成媒體、同窗焦點與 Android 指定 MediaSession 的複合入場判據 `P07_DEDICATED_BODY_OR_FOCUS` 停止；這輪不足以分辨其中哪一層。未發任何媒體鍵，不證播放器定位失效、跳兩次或正常 Back；舊時間條 4／4 不變。原 67 秒合成 H.264/AAC 在主機真可解碼，不能替代這一輪 Android 播放。
- 試簽工作區已清。[唯一 524 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50983773735/artifacts/17517610367)，ZIP SHA-256 `53243d3af425f23da2ad59a17123ce27c21d7927c4af0d310571ff84642bbdad`；544 B 單一 v97 JSON SHA-256 `d8509727e2c5d5b37af527b8307c58f889241aa4a6fba3b055742333310b994d`，同 run／attempt／提交／裝機 SHA、`ANDROID_READY／INCOMPLETE` 與 0 個階段均核對。沒有 APK 或圖像輸出。正式總表仍為 **32／6／31（69）**；Android 9 與海信未測。

### A03 公開 Launcher 入口與同任務重建

- [#50987255331](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50987255331)，`7f926b4faea5ca55a82fa0657b65f6b7f7144cff`，job `157409111123`，attempt 1。2026-12-22 06:22:32 UTC Android 11 API 30／KVM x86_64 真開機，ARM64 轉譯；06:22:40 核同輪一次性試簽與實裝 TV 593 SHA-256 `ce30af412ae752269875beb10eca80f5909b4cb2f63a6a8396f4cf0562bc922d`。
- **3／3**：06:22:48 普通 Home 已保存原 App 任務狀態，Android 回收已停止的測試程序後，舊 PID 不在、原任務仍保留。06:22:52 以 App 已公開的正常 Launcher Intent 重進，系統以新 PID 重建並回到**同一任務**；06:22:53 核對首頁與輸入焦點復原，兩次確認無播放工作階段／播放服務殘留。本案無新助手、無改產品；不以 Intent 開啟回執充當重建證據。
- 測的是已公開入口，沒有宣稱在系統 Apps／Overview 上按到 App 卡片。一般升級時保留資料、Android 9 與海信仍未測，A03 不整列升級，總表 **32 通過／6 未達標／31 待驗（69）**不變。
- 同輪試簽工作區清理成功。[唯一 562 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50987255331/artifacts/17517298299)，ZIP SHA-256 `ed71c571b8179dad8cf70b109497c482397d46a2c30267c3a42359822e34e0a2`；689 B 單一 v98 JSON SHA-256 `08f254cd5a4efc40e11c820ab99fba1407ad3525f7f2f8096df565e954a3adc6`。已核對 run／attempt／提交／實裝 SHA、Step 19 三個判據和成功狀態；未上傳 APK、畫面或聲音。

#### 2026-12-22 06:43 UTC：專用媒體鍵入口已分因，沒有按鍵證據

- [#50990375627](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50990375627)，`03f0b3466fb1d7ecc1634063ad662715d9947b75`，job `157419273079`，attempt 1。06:43:13 UTC 真開機 Android 11 API 30／KVM x86_64，ARM64 轉譯；06:43:22 核同輪一次性試簽與實裝 TV 593 SHA-256 `e2f7ff803daa127b0f8cff3e7743e7011b1b3d98606aba9e4c12e83aa5516faf`，沒有助手 APK 或產品改動。
- **0／4**。06:43:54 的 `P07_DEDICATED_FIRST_BUTTON_ROUTE_UNWITNESSED` 依同提交判據排除了組合入場的前幾層：已有新合成影片完整回應、同窗同 PID 與指定片名之 active MediaSession 的合格取樣（只證 PLAYING 或 PAUSED 之一）。本輪仍不足以判斷 Android 當時沒有指定接收者、指向別的接收者，還是測具沒讀懂路由輸出。未送 Pause／快轉／倒轉／Play，未證播放位置、是否多跳一次或普通 Back 的自然釋放。舊時間條 4／4 保留，不能拿小項 0／4 判產品故障。
- 同輪試簽工作區清理成功；[唯一 525 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50990375627/artifacts/17518369478) ZIP SHA-256 `a10fd0d105eef88ea17193245b19c46f497c5b2213ce3b96f665a2ca69c49536`、內單一 544 B v97 JSON SHA-256 `cf125d26eb7ba8156f0ad84c1616850de12167510db19942e955d5801cc48063`，核 run／attempt／提交／實裝／真 Step 19 與零階段。沒有上傳 APK、畫面或音訊。正式表 **32 通過／6 未達標／31 待驗**不變。Android 9、海信與真遙控未驗。

#### 2026-12-22 07:40 UTC：自訂桌布修正可建可裝，Android 保存驗收尚未立證

- [#50999825092](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50999825092)，`b277a65bff8d35e1a7d9d075fc250d42201d4889`，job `157449974179`，attempt 1。07:39:19 UTC KVM x86_64 的 Android 11 API30 真開機，ARM64 透過轉譯；07:39:29 同輪一次性試簽與實裝 TV SHA-256 `05eae6fa7a1a7a0bf2dd7b619afe353e0cc4f290cfec49bcd8608dd4aa9ff88a`。Step 19 **0／3**：07:40:42 報 `A06_WALL_OWNED_SAVE_NOT_WITNESSED`，程式在一般確認流程返回後的複合證據門檻停止，沒有核實完整 HTTP、原 GIF 動畫、錯檔後保留畫面或有效換圖。當輪未保留分支計時，不判 App 故障；Step 11 的假裝置 3／3 不計 Android。
- 原 TV 桌布在一般 HTTP 200 非圖片回覆後可先覆寫已選動畫檔並鎖成靜態，真合成 GIF／本機 JVM 舊版重現 8／8；候選只改 Leanback 生成的 `WallConfig`，在同次資料驗證解碼／預覽及 owner 後才替換，正常與拒絕分支本機 22／22，Android 型別檢查與組包成功。不是實機已修的證明；不涵蓋另一路長按編輯、全機重啟、Android 9 或海信。
- 同輪清理成功，唯一 [522 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/50999825092/artifacts/17522717892) ZIP SHA-256 `da513562531a2d104365829d1b45de33abeaf08427c71b2d8044d7bc860ae716`，單一 540 B v99 JSON SHA-256 `4623ac593983b7f135bbc7340b5ab001accb475dfbdd5176338de4352507e6b4`；已核同次、真安裝雜湊、0 個完成事實與 `INCOMPLETE`。沒有 APK、圖像、聲音或真資料外傳。正式仍 32／6／31（69）。

#### 2026-12-22 08:04 UTC：桌布接收已越過上一輪門檻，畫面擷取仍失證

- [#51003249748](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51003249748)，`e27dfe50ae57ca38a4f6c6e16a46957fc875b30e`，job `157461186347`，attempt 1。只有既有 TV 測具的確認時序、PNG 後置解碼及本機測試更動，TV 產品與試簽准入不變。08:03:09 UTC API30／KVM x86_64 真開機、ARM64 轉譯；08:03:21 同輪一次性試簽與實裝雜湊 `39f245669f510bfc9414cbdf4a87e8d6a58bf2105c823f4b2df75ab53097b9d4` 與實際日誌一致。
- 真 Step 19 **0／3**。08:04:44 UTC 的 `A06_WALL_FRAME_TIME` 發自首段私有畫面擷取：同窗正常確認、確認後該輪合成 GIF 完整 HTTP 回應、普通 Back 回同程序 Home 的安全前置均已走過；完整接收不代表畫面動畫已驗。未取得合格成對畫面，未驗後續錯檔保留原動畫／有效替代，不能判產品畫面故障，也未保存子程序內的各分支耗時。未原樣再跑。
- 工作區清理完成，唯一 [523 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51003249748/artifacts/17524347924) ZIP SHA-256 `75e2fd55b61d3b2c9045f838a25dd9f03b7118aff4146df73d91dc36fe6b2dc0`，單一 540 B v99 JSON SHA-256 `da8b459ebeea42b31581de6ca3c0983345a9d2ccf4a4fa3b6ec899d1c517a0f8`，已核 run／attempt／提交／同輪裝機及 0 個完成階段。沒有 APK、畫面、聲音或真實來源上傳，Android 9／海信未驗，整表仍 32／6／31（69）。

#### 2026-12-22 10:58 UTC：P05 冷啟比例補驗在 Android 開機前停止

- [#51037196268](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51037196268)，`f429973724fc4fc2dba5639e33db67c1d291c12a`，job `157575914563`、attempt 1。Step 15 真組裝與一次性試簽成功，Step 18 API30 AVD 準備成功；Step 19 尚未開機或安裝，在隔離測具 `P05_COLD_HOST_JDK21_UNTRUSTED` 提前拒絕。三階段完全未執行，不能判 App 失敗。
- Step 22 清理成功。唯一 [453 B 合成收據](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51037196268/artifacts/17539595566) ZIP SHA-256 `c57c0e8bac5bce58b4bee4c93461812e20582f973391d3fb8f60b8c306e9cce7`，回讀 419 B v100 JSON 的同 run、commit、attempt、job 與 ARM64 預期身分；`AVD_READY / NOT_RUN`，安裝、三測項皆未執行。正式清單不加分。

#### 2026-12-22 11:19 UTC：L06 真台標接線已裝包，測具身分門檻先停止

- [#51041116541](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51041116541)，`0b4760925fcb7252e11ced48594b41f914689fd9`／job `157589246498`／attempt 1。Android 11 x86_64 ARM64 轉譯，確認實裝 SHA-256 `ef2004d3815bc690bc07d8cbba922b6ac44b499794907d9efe014cb5856ce40d`。`L06_LOGO_NAMED_STOCK_ADMISSION` 於進正常直播前拒絕；雙台台標、焦點移動保持原台與正常釋放均未驗。不是台標或播流產品故障。
- [唯一 526 B 合成 ZIP](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51041116541/artifacts/17540267433) SHA-256 `02c68df92b97e5e0dd313691636ae98d446be74dd555e8f9ca716a289c409d55`；回讀 532 B v101 JSON，確認同 run/commit/attempt/ABI/實裝雜湊、`ANDROID_READY / INCOMPLETE / ASSERTION_NOT_MET`、0 正式證據。試簽工作區清理成功，無 APK 或畫面輸出。
- 本機精確舊路徑重現 Python 重複載入造成測具型別不同；新路徑在同一次測試內共用原本受限的類別與解析器，正反 14／14 與既有實際前置檢查 8／8。仍拒不同類別、來源、attempt、工作或隔離網路，未放寬 Android 及簽章守門。本機結果不算 Android 結果。

#### 2026-12-22 11:23 UTC：L06 複驗被 JavaPoet 前置限流擋住

- [#51044952477](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51044952477)，`ab29fb826360247386af81eb3e3d10982b81a3b7`／job `157602251306`／attempt 1。11:23:39 UTC，Step 8 的已鎖編譯輸入遇 `javapoet-1.13.0.jar HTTP 429`，未提供 Retry-After、未重試；APK 未建，Android 未執行。上一輪真實開機與實裝結果不撤銷，也不將這輪歸咎 App。
- 回讀唯一 [459 B 合成 ZIP](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51044952477/artifacts/17540013653)，ZIP SHA-256 `ca7a0009917433443c0959c065c2e663d855b57be467f30b08ad9c5eae39d72d`；423 B v101 JSON 同 run/commit/attempt/job，`RUNNER_READY / NOT_RUN / PRIOR_STEP_FAILED`，APK 與個案均未執行。正式表仍 32／6／31（共 69 列）。

### 2026-12-22：JavaPoet 已鎖原件與 L06 台標起播分因

- [#51065121283](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51065121283)，`4942aa454b123bb55b85196a7ee8d2d00d3c5344`／job `157671106427`／attempt 1，13:28:06 UTC 結案。Step 8 於 13:07:06 UTC 讀取 Git checkout 的 JavaPoet 1.13.0：106,068 B、SHA-256 `4c7517e848a71b36d069d12bb3bf46a70fd4cda3105d822b0ed2e19c00b69291`，兩鎖一致，122 個編譯輸入通過、無下載重試。保留官方 Apache-2.0 原文，未重新封裝 JAR。
- ARM64 私有試簽後在 Android 11 API 30 x86_64 ARM 轉譯真裝入 `e0fe6b6f922b4d2e921bca5f6eafad09a0734b1dcb3479cd66e32a9276567f9f`，合成清單及片段 GET、同台播放時計前進均已見。雙台標真畫面判據 **0／1**：正常抽屜後首次嚴格媒體身分檢查 `L06_DUAL_STOCK_OWNER` 未達標，未進畫面取證或對照焦點鍵；不能判台標不顯示、App 壞掉或正常退出已驗。真原碼確認既有媒體驗證器會固定拒絕不是其名單內的 `Fixture0`；本機對照已重現，不能用舊結果替代修正後實測。
- [唯一 526 B 合成 ZIP](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51065121283/artifacts/17550942816) SHA-256 `2640dd4972a100991f8f3ab9ac932284f171f0bc1fe39baad8f9158d4c1ba989`，讀回唯一 532 B v101 JSON：同 run／commit／attempt／ABI／裝入 APK 雜湊，`ANDROID_READY / INCOMPLETE / ASSERTION_NOT_MET`、零項完成證據。試簽目錄和測資收尾成功；未上傳 APK 或畫面。正式清單仍 **32 通過／6 未達標／31 待驗**。

### 2026-12-22：L06 修正後仍需分辨顯示尺寸守門

- [#51070478271](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51070478271)，`c2458e4a624f2046a564644921014047ba86ceee`／job `157689474997`／attempt 1，14:05:31 UTC 結案。JavaPoet 1.13.0 再由 Git checkout 讀取同雙鎖 106,068 B；第 8 步 122／122 核對完成。實際 Android 11 API 30 ARM64 轉譯安裝 SHA-256 `847698e7c749c6f3ffbe93e59176353bb48bf287073f71bc5c1353645318c568`，再見同台合成清單與媒體 GET、播放進度確實前進。
- 本案跨過先前的媒體身分白名單，後停於 `L06_STOCK_LOGICAL_DISPLAY_UNWITNESSED`。顯示大小、視窗幾何及截止條件共用此碼，不能據此判定是哪一個、或是否取得未獲證的快門。雙台標真畫面仍 **0／1**，沒有普通 Back／釋放的完成證據；不作產品故障結論，不原樣重跑。
- [唯一 526 B 合成 ZIP](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51070478271/artifacts/17554337134) SHA-256 `c88f6d01336a81a9915d26e396a5b16d895693c0a744fd589584cb2c833e1874`，逐位元回讀單一 532 B v101 JSON，核同 run／attempt／提交／ABI／裝入 SHA、`ANDROID_READY / INCOMPLETE / ASSERTION_NOT_MET` 與零完成證據。試簽工作區已清理；沒有 APK 或畫面上傳。正式總表維持 **32 通過／6 未達標／31 待驗**，仍非同產物 Android 9 或海信實機驗收。

### 2026-12-22：P05 冷重開跨過隔離 Java 守門，控制列仍未證

- [#51078458638](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51078458638)，`be76b82a282c4c2ae2aa8a469b361c9558af6cce`／job `157716989344`／attempt 1，14:30:01 UTC 結案。Android 11 API 30、KVM x86_64 ARM64 轉譯真開機及實裝 `4878d9cf10f5a24c9596d175593bd1c02b7ef8715a3561248e74155b553e23d3`；不用隔離環境的主機 Java 讀取器後，已達同片 EXO／暫停同窗前置。JavaPoet 原件也再由 Git checkout 的雙鎖命中。
- 冷重開 **0／3**：正常比例控制列或其可操作角色未證（`P05_COLD_ACTION_ROLE`），未取得比例切換、冷重開讀回或本案退出釋放的完成證據。舊測具把「沒有／重複控制列」和「角色不可用」合用一碼，不能由此次日誌判定 App 未顯示控制列或忘了設定。保留先前四種畫面比例及其獨立正常退出證據，不把跨輪結果當同一 APK 完全驗收。
- [唯一 524 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51078458638/artifacts/17557307298)，ZIP SHA-256 `aca1f70216d7bda65f0b1a064c8ca1eff1f73bd27e20ed5296254c51ca2cb85f`，逐位元核單一 539 B v100 JSON、同 run／提交／attempt／安裝 SHA、`ANDROID_READY / INCOMPLETE / ASSERTION_NOT_MET`、0／3。清理試簽暫存成功，沒有 APK 或畫面工件。正式表維持 **32 通過／6 未達標／31 待驗**；Android 9 與海信實機不在本輪。

### 2026-12-22 15:50 UTC：L06 雙路依賴讀入、真起播；雙台標尚未證

- [#51097070707](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51097070707)／job `157781961437`／attempt 1，提交 `de606e7a`。`juniversalchardet-1.0.3.jar` 原件為 220,813 B，固定 SHA-256 `757bfe906193b8b651e79dc26cd67d6b55d0770a2cdfb0381591504f779d4a76`；實際 stdout 在 15:33:15／15:33:50 UTC 各確認 COMPILER／MAVEN 均從 Git checkout 命中，原件未重新連 Maven 下載。本輪 TV 產品樹、依賴版本與簽章准入未改。
- Android 11 API30／KVM x86_64 的 ARM64 轉譯真開機，物理顯示配置 640×1280／320 dpi 與既定計畫一致；同輪試簽及實裝 `8b93a91320f63dab48f876ac02122789b86e9634e6337995ff95973c3521eca0` 吻合。15:50:22 UTC 已正常進同台，看到合成清單與片段請求、同片時鐘進位；不重算 D07，也未出現切台證據。
- 15:50:29 UTC 停在 `L06_LOGO_STAGE_UNWITNESSED`，此固定碼涵蓋測具尚未精確分類的讀取或執行錯誤，不能倒推哪張台標未載入或哪次按鍵失敗。正式雙台標 **0／1**；沒驗到兩列各自台標、完整 EPG 旅程或正常退出時的播放釋放。APK／試簽工作區清理成功，不等同本案正常退出驗收。
- 唯一 [526 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51097070707/artifacts/17566140762)：ZIP SHA-256 `5ec15c91950b428a16aae116b5330d1ad668b2d8826f73b459d5b14a2af88f27`；單一 532 B v101 JSON SHA-256 `d899f8be9c30349cee2feb6ec6b6b8c9df51a81545b3af579f17bade13260fd4`，已核同次、實裝 SHA、`ANDROID_READY／INCOMPLETE／INCOMPLETE_BATCH` 及零正式標記。未上傳 APK、影像或真實片源。總表仍為 32／6／31（69）；Android 9／海信未驗。

### 2026-12-22 15:54 UTC：P05 冷重開只遇到共享主機顯示驗收漂移

- [#51101607008](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51101607008)／job `157797949026`／attempt 1／`218f6f02`。真 COMPILER/MAVEN 兩路 checkout 命中，原 `juniversalchardet-1.0.3.jar` 未被 429 阻擋。普通遙控的新播放中取證尚未得到 Android 結果。
- Step 11 的共用顯示測具仍只允許舊旗標集合，實際新版透過已驗的 L06 腳位，報 `0 != 1 : expected current stock physical display guard`。沒有建置 APK、裝入或啟動 Android；試簽暫存清理步驟成功。同 runner 的本機原樣前置先重現此拒絕；同步共享顯示正負對照（納入現有 P05 冷啟與 L06，未改實際 runner）後，完整 P05 主機前置通過，含顯示 8／8、封包回執 16／16。仍以實際 Android 取證為準，不把主機測具修改當作裝置通過。
- [唯一 458 B 合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51101607008/artifacts/17564682744) ZIP SHA-256 `c7ed58b36b3a7e86dbbd22dd16901cce35c3f6acfedf75553b24240fdb175029`；單一 424 B v100 JSON SHA-256 `960a45ac06792bd901b888e630a41627e12c460c70a11751cb1f3f173836af41`，核對同次身分、`NOT_RUN` 與零裝機／零正式階段。沒有 APK、畫面或音訊上傳；總表 32／6／31（69），Android 9 與海信未驗。

### 2026-12-22 16:26 UTC：P05 共用前置已過，真正 Android 的 XML 觀測仍不足

- [#51104898854](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51104898854)／job `157809555224`／attempt 1／`d3d898b8`。原先 Step 11 共用顯示前置失證已跨過；編譯與組包都從 checkout 讀入已鎖的 juniversalchardet，正常 TV 型別檢查、一次性試簽、Android 11 API30／KVM x86_64 ARM64 轉譯真開機均成功。
- 同次 stock 593 實裝 SHA-256 `b17d22272873b83b57ecf1e728476bf036595d345df7b65a46092f0bd0fdd492`；原助手、反向通道及 640×1280 物理顯示符合預期。16:26:27 UTC 報 `P05_RAIL_XML_UNWITNESSED`；原測具相同代碼涵蓋暫停視口／播放中控制列的 XML dump 回執與後續讀檔，不確知該次首阻。冷重開比例正式 **0／3**：未證普通變更、重啟保留或本案正常 Back 釋放，不能推論產品保存失敗。
- 試簽／APK 工作區清理成功。唯一 [525 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51104898854/artifacts/17569475206) ZIP SHA-256 `e1ddd12eb7e4b56f8b606ee9ba2cd4de0399f25cb135e90060d7da25a9459f0a`；單一 539 B v100 JSON SHA-256 `4ec37afc55d35457333d5b8f7822d921178c032c35160215df9471aa44fb4249`，已核同次、`ANDROID_READY／INCOMPLETE` 與 0／3。沒有 APK、真實片源、畫面或音訊上傳。既有 Android 比例與退出分項不重計；總表維持 32／6／31（69），Android 9／海信未驗。

#### 2026-12-22 17:27 UTC：冷啟比例取得暖機實播證據，停於退場門檻

- [#51118415205](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51118415205)，`2eec8f1e`，job `157857210868`，attempt 1，GitHub 於 17:27:51 UTC 標記完成。Step 19 在 17:24:36 UTC 實際啟動 KVM x86_64 Android 11 API 30，ARM64 透過轉譯；同次 TV 實裝 SHA-256 `96784cdf84f0d2b54581df3e2f5cf1df0e6fbbb7d42eaa9708338b97f2246b11`。
- **0／3**：17:27:45 UTC 停於 `P05_RETURN_CATALOG_SCOPE`。同提交的控制路徑已越過暫停／續播、讀取 Original、一次改成 Fill，以及同一集的兩種畫面與獨立時計門檻；正式暖機階段還要求原首頁與釋放，未成立。兩個退場前置共用本拒絕碼，沒有資料區分是剩餘時間門檻或片庫視窗／程序交接。冷啟及第二次退出未執行；不是 App 已證退場故障，也不以暖機觀測計完整通過。
- 工作區清理及 [唯一合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51118415205/artifacts/17574328318) 完成。524 B ZIP SHA-256 `1bdbef7879a2c4fe8fb6f83b61545967454137bb4ba490cccea5e8c6d707cb4e`；單一 539 B v100 JSON 的同 run、attempt、提交與實裝 SHA、零完成階段均核對。沒上傳 APK 或畫面。整表 32 通過、6 未達標、31 待驗（69），Android 9 與實體海信不計。

#### 2026-12-22 17:59 UTC：快速退場判據已修，Android 暖機視窗先未達標

- [#51124696628](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51124696628)，`798a2897`，job `157879246676`，attempt 1，GitHub 於 17:59:33 UTC 標記完成。真 KVM Android 11 API30 於 17:56:23 UTC 開機，x86_64 環境轉譯 ARM64，試簽與實裝 TV SHA-256 `82a6e4f93dc39809aceb0a9539fd1da59cfea42c075df90fbb2be810bcee6949` 核對。
- **0／3**：17:59:26 UTC 停在 `P05_COLD_COMPACT_UNWITNESSED_HIDDEN_OWNER_UNWITNESSED`。暖機某次讀取既未見完整可操作控制條，亦未證隱藏的同一播放器視窗；助手未為該次開控制條送鍵。未記錄是哪一次暖機讀取或哪個視窗子條件。正式暖機階段、正常返回修正、冷啟同片保留及釋放均沒有新合格證據。不可把拒絕碼中的 `COLD` 當作已到冷開機，也不能判 App 出問題。前輪的暖機畫面／時計證據維持。
- 修的是測具：用正式舊返回方法在本機重現，外層 35 秒預算下的正常快速返回還剩 33.92／34.04 秒，舊內層反因超過 30 秒拒絕；新版把內層裁到原 30 秒，不延長、不增加按鍵或放寬所有權。真 Android 此輪未到可核的修正位置，沒有原樣再跑。
- 試簽工作區清除，[唯一 524 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51124696628/artifacts/17577156772)，ZIP SHA-256 `0e92d6b60349f485fe3cb6fc96a1e35c161755809fb7efb4a0e0d853f1d28d3a`；單一 539 B v100 JSON，已與同 run／attempt／提交／實裝 SHA／零階段匹配。沒上傳 APK 或畫面。總表維持 32 通過／6 未達標／31 待驗（69）。

#### 2026-12-22 18:34 UTC：TV 來源錯序已修，既有來源編輯仍未過遙控取證

- TV 專屬修正 [`fe2cfd73`](https://github.com/rileyaaa/FingMi-Xray/commit/fe2cfd73e7d34c0a9ff6ccde928bf494ad34bc3f)：阻止舊 VOD 載入晚到後覆蓋較新同列的來源和重啟預設；普通多站目錄也不能在失去所有權後換到舊子站或刪除舊來源歷史。同次有效載入仍保留原本順序。只改 TV 生成程式，不改 Mobile、依賴或保護連線。可重跑 `python3 -I -B scripts/media-source/a05-source-owner/test-tv-owner.py`：16 個 JVM 排程對照、14 筆 SQLite 冷讀驗證、10 個實際合成 localhost 回覆對照（原版重現錯序，修正版擋住）。這些是主機測試，不是裝置競態全量回歸。
- [#51132832537](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51132832537)（`5668bb45`，job `157907806146`，attempt 1）全量型別檢查與試包完成；18:33:17 UTC 真 KVM x86_64 Android 11 API30 開機，ARM64 經轉譯，同次實裝 SHA-256 `459f8ef8e8101041888aa5d3991107232255a24886895f336b8e10fd3a1bcd56` 匹配。18:34:35 正常保存並取得原合成目錄 A，**1／3**；18:34:48 的 `A05_EDIT_HELD_PRECHECK_ROW_ROLE` 表示助手未取得合格設定列／來源文字識別，沒送長按、沒提交變更。無錯誤提示或冷啟保持 A 的新證據，不能據此判產品壞。正式總表 32／6／31 不變。
- 工作區清除，[唯一 547 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51132832537/artifacts/17581390698)，ZIP SHA-256 `a0de23eb97f4bd482516a05e2e90f2f037111ddc2e4f741fe64c6a03e0273d9f`，單一 589 B v87 JSON 的 run／attempt／提交／實裝 SHA 與原 A 保存階段匹配。沒有上傳 APK 或畫面。
- [#51140491142](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51140491142)（`b5fa6f23`，job `157934638064`，attempt 1，2026-12-22 19:04:03 UTC 結案）：全量型別檢查、一次性試簽、19:02:31 KVM x86_64／Android 11 API30 ARM64 轉譯開機與同次 APK SHA-256 `7a516702e8f940db7ceca5e8bf46e91822e57f393938df78c896f87ea5114935` 已核。原合成點播來源 A 正常保存且有目錄證據，**1／3**。新測具辨認同設定窗的來源列及雙重實焦後只送一組長按，系統回覆 Down 與取消式 Up；最終 `A05_EDIT_HELD_EDIT_WINDOW_UNWITNESSED`，沒有合格編輯視窗證據，不說 App 未收到或未開窗。未提交錯誤來源、未核錯誤提示及冷啟保留；不是前次「長按前列未見」，也不改整列分數。
- 試簽與暫存清理成功；[唯一 546 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51140491142/artifacts/17581534675)，ZIP SHA-256 `31aa193560a7a6b998b6cf5067b9e61edbcb997e41cec3a394f1a63ebe256bc9`，單一 589 B v87 JSON `a5c7fbfd…ae3f` 已比對 run、attempt、提交、裝機、實際日誌一階段：`ANDROID_READY／INCOMPLETE／ASSERTION_NOT_MET`。僅文字收據，沒有 APK、圖像、真資料；正式 32／6／31（69）不變。

### A06 卡片尺寸的實際佈局，普通設定入口
- [#51145819637](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51145819637)（`b86027a4`，job `157953125778`，attempt 1，2026-12-22 19:29:50 UTC 結案）：依賴、全 App 型別檢查、一次性試簽及標準 Android 準備通過；19:28:33 KVM x86_64 Android 11 API30 開機、ARM64 轉譯實裝 SHA-256 `8a5e3377a80f428b661480dabc03bd51f7140a479834d4d229a3fbf9a30b3c0d`。按所執行測具的順序，已完成正常輸入合成來源並取得新目錄回應；19:29:45 在第一組卡片取證前止於 `A06_LAYOUT_DISPLAY_CONTEXT`，**0／4**。此碼未區分有效顯示資料、視窗一致性或採樣截止，不判實際卡片尺寸錯；未執行尺寸變更、暖變更／兩次冷啟／還原證明，不影響先前設定保存與桌布結果。
- 本輪只跑卡片設定，不需要額外助手 APK，既有試簽暫存清理已過。[唯一 530 B 合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51145819637/artifacts/17586001472) ZIP SHA-256 `b585febe64d41ee8b8e50a10054497a5d2d9a4b815362bef36a52d905d9a10f1`；單一 543 B v102 JSON SHA-256 `8f9b4f68f1cdd71b0c21c5b1a22dbc9b0c6e94c0d440b8845b106ddcea1c007a`，run／attempt／提交／實裝／零證據一致，`ANDROID_READY／INCOMPLETE／ASSERTION_NOT_MET`。沒有 APK、影像或真資料。仍未核 Android 9 或海信；正式 32 通過／6 未達標／31 待驗（69）。

### 2026-12-23 00:31 UTC：同址直播／點播 Depot 歷史（L04，stock ARM64）

- [#51204850288](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51204850288)（`b32f07cb`，job `158156641615`，attempt 1）：既有依賴、TV 型別檢查、試簽及 SDK 前置成功。Android 11 API 30 KVM x86_64／ARM64 轉譯於 00:27:55 UTC 真開機，00:28:07 驗明本輪試簽包安裝 SHA-256 `2d27427c34458324340681f3c687cab1134167f49602149ca47d37f37be0e5f9`。沒有安裝額外測試助手。
- **1/4**：00:30:17，從正常 TV 設定輸入同一合成網址的直播端；收到完整新媒體、同一工作階段時間前進、按普通 Back 並雙讀確認停止和服務釋放。點播端已取得該網址的 Depot、子設定與片庫完整回覆，且同程序首頁取得正確子站標題；00:31:43 停在 `DEPOT_TV_DEVICE_HOME_VOD_CARD`，未取得指定推薦卡可見證據。無法據此判定畫面一定沒有卡片或判為產品故障。冷啟兩類來源各自讀回、冷啟後直播實播與釋放均**未執行**。
- 清理成功。[唯一合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51204850288/artifacts/17611695964) ZIP 541 B、SHA-256 `a8abb97d515c4c9f57d35d8badf2a4ad9ee796b5c8ae40832c672af5cb17b3b7`；本機重讀單一 598 B v104 JSON 已核對同 run／attempt／APK 及 1 筆事實，結論 `INCOMPLETE`。L04 仍未整列通過；正式總表 32 通過／6 未達標／31 待驗。Android 9、海信、真實來源及聲音實出未驗。

### 2026-12-23 01:02 UTC：L04 同址兩類來源冷啟續驗（stock ARM64，3/3）

- [#51211188948](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51211188948)（`fa5e30bc`，job `158177970045`，attempt 1）真 Android 11 API 30 KVM x86_64／ARM64 轉譯：00:58:29 UTC 開機，00:58:39 驗 stock 試驗包 SHA-256 `ab513107cde2827ea6d9a5f8b62e8513f2106803a299a1f3843b5c601aed5df7`；無額外助手、正式簽章或 APK 工件。
- **通過 3/3**：01:01:37 經正常方式核到正確 Depot 子站片目／可見影片卡；01:02:10，新程序以原選擇冷開、不重新輸入來源，於開直播前已取到原直播完整清單及獨立的點播子設定／片庫；01:02:38，再由正常直播入口播放，同台新媒體完整返回、同一工作階段時計實際前進、普通 Back、服務／播放工作階段與測具清理均過。沒有重跑上一輪已過的暖播，暖播與冷啟來自兩次不同的試驗包；不冒稱是哪一種片目觀測支線、畫面像素或實際聲音已驗。
- [唯一合成工件](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51211188948/artifacts/17613795440) ZIP 558 B、SHA-256 `e52f426c76318c8300864aaed1605033d96337281f8385aec3c0823a74816e59`；本機重讀 666 B 單一 v105 JSON，SHA-256 `2f8a75510f00c82b05ed2fe90e91c0030e0f3ea75dc3efc30f9db18012c36253`，同 run／attempt／APK 與三個官方步驟一致。這只補足 L04 同址分型的暖播至冷啟子功能；L04 其餘驗收、Android 9、海信與真實來源未驗，正式總表仍 32 通過／6 未達標／31 待驗。

### 2026-12-23 01:28 UTC：A06 初始兩張 Large 重新實測，暖機 Extra 仍未到卡片見證

- [#51215102849](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51215102849)（`bdfad8c9`，job `158191049976`，attempt 1）：TV 編譯、既有試驗包組裝與 SDK 前置成功；01:25:52 UTC 真的啟動 Android 11 API30 KVM x86_64／ARM64 轉譯，物理顯示回讀 1080×1920／320dpi，01:26:05 驗同輪試驗包 SHA-256 `e803a83efca186efecd5b7b6bcaa5a7595af1d7a7582a939956404dd9ce91204`。
- **1/4**：01:27:23 兩張初始未聚焦 Large 的相同幾何通過；正常設定 Extra 的前置後，01:28:16 暖機首頁停在 `A06_CARD_LABEL`，未取得暖機卡片大小；冷啟 Extra 與還原 Large 未執行。未見本輪新加入的慢讀／同窗整列位移補讀標記，不能逆推舊穩定守門的原因，也不能判定位移、商品圖卡或尺寸保存有產品故障。
- 唯一 [合成回執](https://github.com/rileyaaa/FingMi-Xray/actions/runs/51215102849/artifacts/17615430831) ZIP 549 B／SHA-256 `8f8f29f81e0c8b9b9e4fb5bcad2535ad5ff717068b7c9c4eb2172fffe33b2ab1`；本機重讀單一 605 B JSON／SHA-256 `ab630b95c89b7b037c1e64ac73ed72930436e96f91fd1a0f67e280e5f8d157ea`，v102、同 run／attempt／APK、1 項事實、`INCOMPLETE`。本輪受控清理已過；正式總表仍 32／6／31。Android 9、海信、暖機後的幾何與冷啟設定未認定通過。
