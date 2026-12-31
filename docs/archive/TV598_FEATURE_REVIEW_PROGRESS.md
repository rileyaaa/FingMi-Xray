# 历史过程记录，不是当前结论

此文件保留至 f769e517 的逐轮说明；其中“待编译”“待测”和旧包身份是当时状态。当前结论以 [FEATURE_PARITY.md](../FEATURE_PARITY.md) 与 [TESTING.md](../TESTING.md) 为准。

# TV 5.9.8 自訂功能對照

**狀態：盤點與遷移中，尚未完成；不是驗收通過清單。**

新分支以官方 FongMi/TV `230763ca99d8f99d25f7674d6845210d01cbd397`（5.9.8）完整 Git tree 起步。初始提交 `34de5c3d83f21a4064195ab4ca707eb4d94c39d7` 的 tree `06ccec80ca8262dbbcbd19646a0460597d013206` 與官方完全一致。2026-12-30 查得官方 fongmi 與 release 分支的 app 版本均為 5.9.8，未以 APK 版本冒充公開源碼基線。

## 來源與範圍

| 世代 | 唯讀自訂來源 | 對應官方基線 |
| --- | --- | --- |
| 563 | `1b90f57f1c97e3cf498d3eae4f114cae4be6d868` | `c616c0aa3613e87529791587a9f71b78c278c991` |
| 590 | `bec0bf49f7564df65e52f69f41e9c3c511cf4c43` | `d3a0b84b24cf6628d72a4dbc2be453875b005536` |
| 593 | `8d50133253ad856672bff0b656a3a4b7ffdea421` | `cdc311120b03c310f8b475ae89108b6e178a052d` |

- 比較各世代自己的官方基線，不能把所有版本差異都當成我方功能。
- 593 的實際 TV 編譯輸入還包含 `scripts/media-source/tv-source.py` 的 source projection；只比較 `app/src` 會漏掉行為。盤點工具會先物化此投影再與 598 比較。
- `migration/tv598/` 僅是待審候選與衝突紀錄，不是已接入產品的 source set。三方合併乾淨也不代表語意相容或功能驗證。
- 563/590 已有而 593 未保留的自訂行為，仍須獨立核對，不以 593 現況自動刪除需求。
- 上游已有功能、上游新增/取消及歷史一般 bug 修補，與我方必保新增分開。未證明等價的項目不能標為「上游原生已涵蓋」。
- 手機版來源不改；TV 需要的共用類差異採隔離 TV 建置輸入，不把 TV 新邏輯灌進 Mobile。
- 舊分支唯讀、Freestyle 暫停、不建立 Release/Tag、不替換既有發版 ZIP。

## 我方必保功能初始索引

這是由歷史產品契約與源碼入口整理的**初始索引**，仍待逐路徑交叉核對，不宣稱零漏項完成。表內「待遷移/未驗證」均指新 598，不沿用舊分支的測試成績。

| ID | 自訂行為／邊界 | 來源或入口 | 598 狀態 |
| --- | --- | --- | --- |
| F-X01 | 僅目前播放可選 Xray；預設直連；無 VPN、全機代理、其他 App 或普通首頁/API 代理 | 563 PROJECT；593 TvPlaybackProxy/TvXrayService | 對應代碼已接入並編譯；普通直連播放已測，Xray 原生轉譯初始化卡住，端到端未驗證 |
| F-X02 | v2rayN 標準單節點 VLESS、VMess、Trojan、SS/SIP002、Hy2；傳輸/Reality/TLS/UDP/fragment/ForceIP 不丟欄位 | 563 xray；590 相容資料；593 native-bridge | 分享表單與 Core schema 的 host 檢查通過，當前 bridge 雙 ABI 編譯；各協議真連線未驗證 |
| F-X03 | 編輯、離線驗證、保存、測速分離；失敗不污染已保存內容 | TvDraftVerifier、DraftInput、SettingWrites | 雙 ABI/API28 入口、錯誤拒絕及取消不保存已測；有效草稿卡在原生轉譯初始化，保存未通過 |
| F-X04 | Keystore 保護節點；區分未設定、損壞、清除；錯誤去敏 | TvXrayStore、TvRestorePreferences | 對應代碼已編譯；清除/還原政策 host 已測，真 Android 加密保存與損壞恢復未驗證 |
| F-X05 | TLS/Hy2 信任及 pin 明示確認；pin 變更拒絕；不可靜默 allowInsecure 或信任降級 | TvXraySettings；native-bridge | 已決定以管理者核對後的手動確認替代首次觀測信任；行為差異明列，Android 待驗證 |
| F-X06 | 手動測速只在明確點擊執行；獨立 process/取消權，不替換播放與保存內容 | TvLatencyService、TvLatencyCheck | 獨立服務與取消代碼已編譯；不借用使用者節點，真連線測速未驗證 |
| F-X07 | 手機 QR 傳送單節點與直播規則只回填草稿；一次性短時 token、TV 確認、取消/過期/退後台失效 | PhoneDraft、TvPhoneInput、PhoneTransfer | 評估保留短時 QR 做法；673 項 host 檢查通過；4ff雙ABI普通QR就緒、返回/桌面/睡眠/到期關閉已通過；手機到 Android 真實傳送未驗證 |
| F-X08 | 直播分組/台名 OR；中英文逗號、換行、星號；手動 OFF 只覆蓋目前台，換台再判斷 | ChannelRules、PlaybackOwnership | 現政策與三代規則 host 已測；Android Xray 自動啟停未驗證 |
| F-X09 | 港澳台台名/別名內建清單預設關；自訂規則取聯集、不覆蓋輸入；不套用回看/VOD | BuiltInStations；LiveActivity | 三代 300 別名逐字一致；現政策 2711 項 host 通過；Android 路由未驗證 |
| F-X10 | 切集/線/源/台/引擎與離頁收口；同一邏輯播放的解析/redirect/CDN 不是新身份 | PlaybackOwnership、TvPlaybackProxy | 對應 owner 代碼已編譯；普通點播真入口已測，代理身份整鏈未驗證 |
| F-X11 | SOCKS client/dispatcher/pool 與普通直連隔離；舊回調不可操作新 owner；私有 service 不保活 | TvXrayService、TvPlaybackPipe | 對應隔離/收口代碼已編譯；原生轉譯初始化受阻，真服務重用與退出仍未驗證 |
| F-X12 | proxy 目的地址與 DNS 防護；私網/保留地址拒絕；不支持路徑 fail-closed；本地資源仍本地 | RemoteMediaAddress、ScopedHttpRequests、native-bridge | 現 HTTP/STRM/來源政策 host 通過；真代理目的地/DNS 路由未驗證 |
| F-X13 | DRM、RTSP/RTSPT、字幕/彈幕/封面/EPG 跟隨播放網路身份，不能暗中回直連 | TvRtspLease、PlaybackNetworkScope、播放器接線 | 對應 scoped 接線已編譯；RTSP/字幕/EPG 的局部 host 已測，真代理側請求未驗證 |
| F-X14 | 關閉 Xray 後真實播放進度與會話恢復；重建後不得誤採舊進度或舊 owner | PlaybackActivity/Service 的 593 TV 投影 | 對應目前會話/進度代碼已編譯；Android 真 Xray 關閉接續未驗證 |
| F-N01 | TV 待機/長後台恢復普通網路；有意義的網路代際、DNS/DoH/Spider 舊資源收口；不誤殺可續播媒體 | 563 tv-recovery；593 TvNetworkRecovery、NetworkObservation/WarmResume | 保留逐畫面觀察；目前方法host與有界清理通過；eaa成品API30 ARM64長待機後真HTTP失敗重試、三次停止保留卡片、下次喚醒恢復實測通過；換WiFi/DNS/Spider/海信未驗證 |
| F-N02 | Home/Renderer/DLNA 前景與 owner 生命周期；延遲重試有界；不加開機 receiver/常駐保活 | TvRendererLifecycle、TvCastLaunch、ScreenWake | 評估保留；目前生命週期方法 API24/33/37 夾具 44/44/49 項通過，真 Android/DLNA 未驗證 |
| F-A05 | 我方本機來源匯入與備份/還原的完整性、失敗回復、來源歷史所有權 | TvSourceArchive、TvImportedFile、TvBackupSelection、593 投影 | 備份列24、型別603、回滾50項host通過；4ff API30 ARM64本機導入、兩站冷啟讀回、備份及成功/失敗還原普通介面通過；USB/海信未測 |
| F-U01 | TV 名稱 FongMi-Xray；禁止上游 App 自更新覆蓋 fork；與使用者確認的 runtime module 安裝區分 | leanback resources、Updater、Home/Setting | 來源核對及整包編譯通過：TV 更新開始/確認/成功入口拒絕，模組檢查獨立保留；真安裝更新流程未測 |
| F-O01 | 外部播放回覆只交原項目；連續重建保存已接受結果；首頁轉交只歸目前請求 | 593 TvExternalResultOwner/TvForwardedPlaybackOwner 與 Video/Home hooks | 16+58+21 項現碼 host 通過；Android 外部播放器未驗證 |
| F-O02 | 同內容首頁刷新保留列與焦點身份，過期回覆不能改新目錄 | 593 TvRecommendationUpdate/Home 與 TvHomeFocus | 22 項現碼 host 通過；Android 焦點未驗證 |
| F-O03 | 跨站同名/同 ID 結果仍分站；重開、目錄替換與延遲搜尋/詳情不能污染新畫面 | 593 Collect/Video owner 與 ViewModel 世代檢查 | 現碼 20 項與兩負對照通過；4ff 成品 API30 ARM64 普通入口：同名卡片、延遲詳情、重開、舊搜尋慢回覆不得蓋新搜尋均實測通過；045 ARM64空頁後手動重試另在 #52749324450 實跑通過 |
| F-L01 | 回看模板兼容：UTC/開始結束/時長、混合寫法與原網址參數不丟失 | 593 LiveParser/LiveApi/Catchup 自訂差異，上游回看功能仍跟 598 | 評估保留；27 項現碼解析/網址和本機 HTTP 通過；Android 回看播放未驗證 |
| F-O04 | 收藏/歷史/搜尋紀錄/來源選單不可誤用改綁舊列；刪除/無痕後舊排隊寫入不能復活紀錄；分類/篩選保留當前選擇 | 593 adapters、presenters、TypeFragment 等自訂 owner | 評估保留；目前來源 29＋32＋17＋25 項 host 通過；Android 待測 |
| F-O05 | 投放命令只歸目前選擇；同網址的新投放、晚到/取消命令和服務重連不覆蓋新項目 | 593 TvCastLaunch、CastActivity、DLNAAvTransportImpl/Renderer | 評估保留，跟隨598前景啟動限制；現碼37項 host通過；真投放未驗證 |
| F-S01 | 播放設定與預載視窗只改目前選項；返回原欄位；字幕翻譯服務排序/焦點不誤落舊列 | 593 settings、dialog owner、TranslationServices/Adapter | 評估保留每個畫面與列的所有權做法；36＋17＋18 項現碼 host 通過，Android 未驗證 |
| F-A07 | 本機檔案/掛載點、MIME/URI與權限；插拔/重建按同磁碟同檔案回位；清快取保留匯入來源；STRM不可偷換路徑 | 593 TvImportedFile/TvStorageRoots/FileChooser/ProtectedStrmLoader | 保留最小來源權限與當前列；檔案/URI及受控STRM host通過；4ff API30 ARM64普通本機來源導入與權限授予/撤回已過；USB/本機媒體未測 |
| F-E01 | EPG 同節目不重複刷新、舊台/舊日回覆不污染新選擇；保留598多日能力 | 593 Epg/EpgData/LiveApi 自訂差異 | 評估保留精確播出身份；現碼35項JSON/快取/HTTP host通過；4ff雙ABI普通雙台精確重疊節目、單一選中、當日重開快取通過；跨日/回看/代理未測 |
| F-P01 | 遙控按住/放開、拖曳、播放選單及章節只歸當前畫面；失焦/切項取消 | 593 LiveInput/VodInput/SeekInput、PlaybackActivity與TV內容lease | 評估保留目前動作租約與owner；局部現碼host通過；Android更多控制未收口 |
| F-P02 | 同名音軌/字幕加序號可分辨；重新綁定後不點到舊列 | 593 TrackAdapter/TrackDialog 自訂差異，598新版音軌模型 | 保留序號與列所屬並適配新版；17項host通過；4ff API30雙ABI的EXO及MPV重名音軌標示/切換/重開讀回均過 #52740447291；字幕與聲音實聽未測 |
| F-P03 | 字幕/翻譯/PCM擷取按播放身份取消；晚到結果不得貼到新影片 | 593 SubtitleResetScope/SubtitleTranslation/AudioSubtitleCaptureScope 等 | 評估保留精確請求/擷取owner；局部字幕16項與值/PCM測具通過；字幕呈現/翻譯服務未驗證 |
| F-P04 | 預載只歸預定分集；取消/改偏好/換源後舊請求不轉交 | 593 VodPreloader/ExoPreloadAdmission/ExoDiskPreload | 評估保留現有取消與精確交接，接上598 API；29項現碼host通過；Android連播/預載未測 |
| F-P05 | 清楚內容的光碟標題/章節及MPV輸入仍遵守取消、來源身份與範圍 | 593 TvOpticalInput/TvBlurayTitle/TvDvdTitle/MpvOwnedBridge | 評估保留合法明文媒體標題/章節與owner；已編譯；不把BD-J或加密光碟當作已支援；Android光碟未測 |
| F-R01 | 網頁遙控的seek/status只歸當前播放；過期HTTP回覆不得回寫新控制畫面 | 593 remote.js與server Action自訂差異 | 評估保留會話身份與有界重試；真腳本配合合成DOM/fetch通過；實際手機網頁未測 |
| F-D01 | 彈幕來源解析的有界輸入/取消與同播放身份；不把原有彈幕功能列成我方新增 | 593 DanmakuApi及播放器/來源相容碼 | 評估保留受控解析與owner；合成提供者資料host通過；真來源/Android未驗證 |
| F-I01 | 螢幕鍵盤移動/退格/選取替換不切開完整字元，長按退格清空；注音/英文切換不混入舊按鍵，長標題不被任意截短 | 593 CustomKeyboard；官方593/598未具此做法 | 評估保留；來源逐字保留且已編譯；Android ICU複合字元未驗證 |
| F-I02 | 語音/搜尋只回到仍有效的輸入框；改字、離頁、舊授權或晚到識別結果不覆寫新內容；失敗可再試 | 593 CustomMic/SearchActivity 自訂差異 | 評估保留；31項目前方法配惰性語音/Android邊界通過；真麥克風未測 |
| F-P06 | 字幕搜尋空頁可續、原始頁數/ID不丟失；重複頁停止，混合來源各記進度，不因過濾誤判末頁 | 593 SubtitleSearchPage/SubtitleApi/AssrtSource/Dialog | 保留規則並接新版回覆API，不恢復舊全域client；44項現碼分頁測試過，真供應商/Android待測 |
| F-S02 | 字幕樣式/雙字幕/偏移的重設按鈕保持固定焦點與當前播放範圍；舊列或延遲點擊不得重設新影片 | 593 SubtitleSettingPanel/OffsetPanel及TV布局 | 評估保留owner與固定按鈕、合併新上游布局；已編譯，實際雙字幕/重設待測 |
| F-O06 | 投放時音量/靜音與播放位置回報真實當前值；電視端改音量也回報，同值不反覆刷事件 | 593 DLNARenderingControlImpl/Renderer 自訂差異 | 評估保留；19項現碼狀態檢查及17綁定/29啟動檢查通過，音量服務/UPnP為惰性替身，非真投放通過 |
| F-O07 | 外部媒體瀏覽按目前直播目錄/節目表解析；同名分組可分辨，來源換代拒收舊選擇 | 593 BrowseTree/BrowsePlayback/LiveBrowse/LiveMetadata | 評估保留；70節目表＋26交接＋88同名分組＋7搜尋現碼檢查通過；系統媒體瀏覽實機未測 |
| F-P07 | MPV本機播放動作按鈕/啟動事件/命名綁定有界執行，取消後不作用於新會話 | 593實際TV投影MpvScripts/MpvScriptSession與本機動作語言 | 評估保留有限動作語言、接598生命週期；不是任意Lua；現碼host通過，Android按鈕待測 |
| F-P08 | 同原網址多個分集父列展開/收合與倒序、重載/歷史恢復不丟錯列或誤選相鄰集 | 593 VodEpisodeExpansion/Episode及controller自訂差異 | 原自訂類保留、合併新上游品質選擇；48項現碼分集/回覆/展開檢查過；045成品雙ABI EXO/MPV普通順/倒序與選第二集實測通過 #52750536707；同ID展開/自動連播未實測 |
| F-L02 | 無名直播台可獨立收藏；同名群組不冒充收藏群，刷新/換線保留正確台而非共享空名字 | 593 TvLiveFavoriteKey/Group/Channel/LiveConfig | 評估保留來源列身份；14項現碼＋4項實際SQLite查詢通過；Android收藏待測 |
| F-A08 | 內建瀏覽器選檔/另存只回原頁面與請求；舊頁/重建回覆不得上傳或保存到新請求 | 593 WebActivity/BrowserWebView/FileChooser 自訂差異 | 評估保留固定launcher舊結果排空及頁代際；24項現碼檢查通過；真瀏覽器上下載待測 |
| F-W01 | 自訂壁紙驗證成功才替換原檔/預設；失敗復原，內建選擇可取消舊下載；GIF/影片跟畫面暫停恢復 | 593 WallConfig/CustomWallView/Setting/ConfigDialog自訂差異，壁紙功能本身仍跟上游 | 保留原子替換/回滾與owner，採598圖片MIME與視窗布局；105項現碼host已在 #52753475122 通過；Android像素驗收執行中 |
| F-L03 | 一般直播來源驗證成功才換目錄；無效/空白/錯誤回覆不當成合法空清單，切源後舊開台/記台回覆失效 | 593 LiveConfig/LiveDialog/Adapter 的請求與目錄所有權 | 評估保留一般TXT/M3U/JSON與原子交接；45項真localhost HTTP/目錄形狀加8項VOD狀態/子目錄host已在 #52755020968 通過；普通雙台播放已測，Android錯誤目錄及原生插件整鏈未測 |
| F-O08 | 多層資料夾重建保留返回層級，一次只接一個跳轉；分類篩選按當前來源、同值別名只選一個，空列表仍可篩選 | 593 FolderFragment/TypeFragment/CustomVerticalGridView 自訂差異 | 評估保留；逐檔核對及編譯通過，host局部覆蓋；Android多層/篩選整輪待測 |
| F-S03 | 音訊/字幕偏移顯示真正接受的毫秒值，音效比較釋放復原；倍速/彈幕舊滑桿不能改到新影片 | 593 Audio/SubtitleOffset/Speed/Danmaku設定面板自訂owner | 評估保留精確讀回與會話範圍，不搬回已過時的播放器能力判斷；已編譯，Android面板待測 |
| F-C02 | 播放診斷不輸出完整網址/憑證/錯誤原文，只保留允許的格式、編碼族與語言資訊 | 593 PlaybackLog自訂去敏差異 | 評估保留；50項現碼合成資料通過；Android實際導出待測 |
| F-C01 | 我方新增代碼低版本 ART/JNI 相容與私有進程死亡可診斷；不對上游全面 API 改寫 | 歷代自訂 Java/native 邊界 | API30 雙 ABI/API28 ARMv7 安裝、啟動及普通播放通過；原生 Core 在 ARM 轉譯失敗，原生 x86 同源離線對照通過；海信未驗證 |

## 593 自訂範圍的分類原則與剩餘核對

音軌/字幕、投放、EPG、搜尋、檔案與播放本身是上游功能；我方新增的重名標示、來源隔離、晚回覆拒絕、取消/返回所有權和相容接線已另列 F-O/F-A/F-E/F-P/F-R/F-D，不能把整套上游功能算成我方新增。仍按「官方593 → 我方593真正TV輸入 → 官方598」核對來源；已列入功能索引不等於315個候選全部完成語意核對，更不等於Android通過。

### 新增檔案逐項去向

`tv/history/custom-addition-review.json` 列出87個新增輸入的歷史blob、目前指紋、功能ID、保留/調整理由及產品/測試/建置角色；沒有把測試檔當成額外使用者功能。原樣保留的部分以逐字來源相同為證，並不冒充每行重審或實機通過。

本組改掉的舊做法：跨站跳轉改用安全標頭允許清單；首頁恢復改成收到真正回覆才算成功；MPV不能提供的直接輸出明確關閉而非保留假選項。EDL/預載/媒體身份接線採598的新資料模型；播放器所屬DNS規則補回563/590契約。其他未改的新增檔案各自記錄保留理由與未測範圍。

## 已接入隔離 TV 編譯的移植證據（非 Android 通過）

- 機械盤點已完成一輪，593 實際 TV 投影改動 89 個 main Java 路徑，對 598 有 315 個 TV 差異；其中初始 69 個文字衝突檔案、308 個衝突區塊。完整來源清單見 `migration/tv598/inventory.json`。
- `tv/overrides/` 是隔離的 TV 輸入區；最初的245個機械候選不是目前待辦數。現有124個上游底稿未變檔案已逐一看過我方差異，34個無衝突合併有獨立審查紀錄，87個自訂新增輸入逐檔對到上表功能（74個產品、9個測試、4個建置輸入），69個衝突與1個自訂刪除另有處理紀錄。這些是來源完整性/決策證據，不等於315項功能測試或所有Android能力通過。
- 保留的新上游行為包括 EPG 歷史天數/逐日載入、完整日期、Exo 解碼器名稱選擇與新版音軌列模型。MPV 直接輸出在目前可重建後端不可用，見下方能力差異；不宣稱已保留實作。自訂所有權/取消/防直連的行為適配到新 API，而非直接換回整個舊類。
- L06 的 JSON/快取/受控 HTTP 部分已在 Actions #52716621203 通過 35 項 host 檢查；4ff成品另經 #52742935392 驗證雙ABI普通雙台的XML/節目表列/當日快取；跨日、回看及代理仍未驗證。
- 音軌/字幕重名標示及失效列防誤選已在相同 run 通過 17 項 inert-widget host 檢查；EXO/MPV 雙 ABI 普通音軌選擇/重開讀回已在 #52740447291 通過，不含字幕與音訊實聽。
- 134 項純政策與 44 組合成分享表單輸入通過，只能支持其各自的純邏輯，不代表 Core/JNI/服務或 F-X01–F-X14 整體已完成。
- TV 安全/恢復：保留平台 TLS 信任與 hostname 驗證、待機後普通 pool 更新；同時承接新上游 WebSocket interceptor。尚待整合與 Android 驗證。
- 舊版一般業務修補與我方新增仍未全部分類完成，不能把「已移植來源檔案數」替代零漏項功能對照。

## 組件策略與現況

- 598 的版本目錄、Gradle、AGP、Java/SDK 設定目前完整跟隨官方，未為追新更換。
- 官方 App 依賴未完整隨公開 tree 提供的客製 Media3/MPV/Libass AAR。舊 593 有自建 open-media 路徑，但不能視為官方等價實作或直接冒稱 598 編過。
- 是否沿用/調整此相容層將以來源、ABI、API、功能及執行證據逐項記錄；未評估前不以 stock Media3 偷換。
- Xray 是我方新增，另列與上游無對應的固定版本及相容性；不得僅為最新而升級。

## 完成門檻

1. 三代我方新增逐項有來源、598 實作位置及明確驗證狀態，未解釋差異為零。
2. 雙 ABI 可重複編譯、基礎啟動及所有可測 TV 流程收口。
3. 分清靜態/host、Android 轉譯、原生實機證據；海信實機差異明列。
4. APK 對應 commit、digest、簽名身份與安裝說明；不冒用正式發版。

## 來源衝突決策收口

`fbb806eef29656bc310e6177911ead0aae5a734f` 已處理原始 69 個文字衝突及 1 個 TV catalog Cache 刪除；Actions #52716621203 host 檢查成功。這不表示三代功能盤點零漏項完成，也不表示整包編譯或 Android 驗證通過。隔離建置與依賴診斷見 `docs/TV598-BUILD-INPUTS.md`。

## 三代來源核對新增發現

- **563**：`docs/PROJECT.md` 明確把我方業務新增界定為播放會話 Xray 與 TV 網路恢復，另有 fork 名稱、自更新隔離及建置接線。`docs/DEVELOPMENT.md` 登記的唯一一般上游補丁為 `OkProxySelector.Policy` 空 host 崩潰；這不是新增功能，598 應核對上游同一輸入，不能無差別搬回整套舊網路類。
- **590**：不是帶完整 app 工作樹的普通分支。其 `migration/recovery-port.json` 有 14 個恢復接線項及 51 個 host 接線項，另疊加 `xray-settings-overlay.json`、`foreground-recovery.py` 與後續相容投影。因此原始 tree 的 780 個 app 差異不能解讀為 780 個新增或已刪除功能。須連同投影核對。
- **590 新增細化**：預設網路首次採樣只建基準；背景變化留待下次前景；首頁本機/LAN/公開/opaque 來源的實際請求准入；安全資料跨 process 單一 owner；可持久恢復的清除意圖與回執。對應 598 已有 `TvNetworkRecovery` / `NetworkObservation` / `WarmResume` 與 `TvXrayStore` 清除記錄，但尚未完成逐行等價與 Android 驗證，不能直接標原生涵蓋。
- **明確行為調整 F-X05／舊 X06**：原先列為來源缺口；依使用者 2026-12-30 的獨立重評授權，現在決定不恢復「取得第一次看到的憑證就作為初始信任」的舊做法。563／590 的 `XrayShareLinkSecurity.prepare`／`PendingTrust.commit` 沒有在該層完成獨立身份核對，第一次連錯對象仍可能被記住。598 保留管理者核對後輸入 SHA-256、明示確認、綁定節點及變更前明確清除的做法；普通受信任證書照常處理。**使用者可感知差異：需要自簽憑證的舊節點，要另外取得指紋，少了自動初次取得的便利。** 這是明示重設計，不是冒稱舊旅程等價恢復；來源證據見 `tv/history/trust-review.json`，Android 旅程仍待實測。
- **編號分離**：上方 `F-*` 是 598 功能分類碼；下表保留 593 原驗收 ID。特別是舊 `X14` 指背景播放 OFF/返回，不是 `F-X14` 的 Xray 關閉接續，兩者都需驗證。

## 593 原 69 項驗收 ID 對照（全部保留，不沿用舊通過數）

此表是原測試範圍索引，不把 69 個混合測項冒稱 69 個我方新增功能。上游業務跟隨 598；我方擁有權、取消、來源隔離等接線另保留。未明列本次 598 實測結果的項目仍屬 **未驗證**；host 與轉譯環境子項分開標記，不沿用舊通過數。

| 舊 ID | 原驗收項目 | 分類／598 核對重點 | 598 狀態 |
| --- | --- | --- | --- |
| X01 | 設定入口與錯誤輸入 | 自訂：設定入口、無效草稿及不寫入 | 雙 ABI 轉譯環境：入口、錯誤輸入拒絕與取消不保存通過；後續流程未完成 |
| X02 | 有效草稿只做離線檢查（B03） | 自訂：離線原生檢查，不得啟網或崩潰 | API30 雙 ABI、API28 ARMv7 實測工作程序崩潰；主畫面存活，未通過 |
| X03 | 全新安裝後儲存最小設定（D09） | 自訂：原生檢查後原子保存 | 未驗證 |
| X04 | 永久儲存、重新開啟、清除與損毀恢復 | 自訂：Keystore、清除日誌、失敗回滾與舊資料 | 未驗證 |
| X05 | 單條分享、剪貼簿、UDP 與分段設定 | 自訂：單節點全部欄位與選項 | 未驗證 |
| X06 | 舊版首次使用的憑證指紋確認流程 | 自訂：明示捨棄自動初次信任，改為管理者核對後手動確認 | 已重評的行為差異；Android 未驗證 |
| X07 | 手動測速與取消 | 自訂：獨立測速 owner／取消 | 未驗證 |
| X08 | 手機傳送：顯示 QR 與關閉 | 自訂：TV QR、token 撤銷及草稿入口 | 4ff第五輪雙ABI QR就緒、確認禁用、返回/桌面/睡眠/三分鐘到期關閉通過；不是HTTP票據撤銷或手機上傳驗證 |
| X09 | 手機掃碼送出到電視儲存 | 自訂：兩端傳輸、TV 確認與另行保存 | 未驗證 |
| X10 | 內建清單、預設選單、自訂分組與頻道 | 自訂：內建與自訂聯集、原分組／別名 | 未驗證 |
| X11 | 直播、點播及回看的手動切換；清單強制代理 | 自訂：播放身份／手動切換／自動規則 | 未驗證 |
| X12 | 指定區網頻道、清單內相同台名與原始分組 | 自訂：本機與 LAN 保持本地，不誤套公網代理 | 未驗證 |
| X13 | RTSP／RTSPT 在指定代理模式的舊版對等性 | 自訂：RTSP owned SOCKS，不以拒絕當播放成功 | 未驗證 |
| X14 | 關閉背景播放後釋放，返回只恢復原項目 | 上游背景播放＋自訂停位/返回/owner 收口 | 8ad第五輪雙ABI EXO與ARMv7 MPV：OFF離頁停位、同項返回、續播及變動畫面通過；ARM64 MPV離頁暫停觀測未過，不稱整體通過 |
| X15 | 連續切台、切換服務與退出 | 自訂：Core 重用、身份推進與退出 | 未驗證 |
| X16 | 原生 ARM 與真實播放 | 自訂驗收：真 ARM 原生與真播放 | 未驗證 |
| X17 | 海信電視待機後網路晚到 | 自訂驗收：海信待機網路晚到 | 未驗證 |
| A01 | 雙 ABI 測試包組裝及安裝 | 交付：雙 ABI 組裝與安裝 | 雙 ABI 簽名包組裝及 API30 轉譯安裝通過；海信未測 |
| A02 | 冷啟動與焦點 | 上游入口＋TV 基礎啟動 | 雙 ABI API30 轉譯：冷啟動、首頁焦點與八秒穩定觀察通過；海信未測 |
| A03 | 暖啟動、背景、程序重建及升級 | 上游重建＋自訂恢復/資料遷移 | 雙 ABI 轉譯：返回／前後台／待機喚醒通過；程序重建和升級未測 |
| A04 | 首頁導覽與遙控 | 上游導覽＋自訂 held-key/焦點 owner | 未驗證 |
| A05 | 個人設定檔與站點配置 | 上游配置＋自訂本機匯入/完整備份/回滾 | 4ff API30 ARM64普通本機導入、兩站冷啟讀回、備份、成功及壞備份失敗保留資料通過；其他格式/海信未測 |
| A06 | 一般與進階設定 | 上游設定＋自訂 sheet owner/取消 | 未驗證 |
| A07 | 檔案管理、儲存權限與本機媒體 | 上游儲存＋自訂本機來源權限與保護讀取 | 當前檔案列10、導覽24、模擬掛載生命周期33、MIME篩選23、URI編碼34項 host 通過；4ff API30 ARM64管理檔案權限實際授予/撤回通過；USB/本機媒體播放未測 |
| A08 | 模組、擴充與入口限制 | 上游 runtime 模組；自訂禁止 APK 自更新不可誤擋模組 | 未驗證 |
| A09 | 背景播放設定保存 | 上游背景設定＋自訂返回行為 | d62與4ff雙ABI普通設定保存/恢復原值已過；4ff背景OFF播放返回3/4組過，ARMv7 EXO原始進度快照門檻待查；8ad第五輪雙ABI EXO與ARMv7 MPV過，ARM64 MPV離頁暫停觀測未過；續測 |
| A10 | 輸出及預載設定入口 | 上游輸出/預載＋TV 能力限制與 owner | 未驗證 |
| V01 | 合成點播配置與首頁 | 上游首頁/點播配置 | 4ff 成品 API30 雙 ABI、EXO/MPV：一般設定導入合成配置、首頁點播分類/卡片通過 |
| V02 | 片庫進階瀏覽 | 上游片庫＋自訂每畫面 filter 所有權 | 未驗證 |
| V03 | 合成片庫搜尋 | 上游搜尋 | 未驗證 |
| V04 | 點播完整路徑 | 上游點播＋自訂播放網路身份 | 4ff 成品 API30 雙 ABI、EXO/MPV：普通設定→首頁片庫→詳情→首集實播/控制/退出通過；代理/其他來源未測 |
| V05 | 順播／倒播與第二集（ARMv7） | 上游順倒播＋自訂 episode 身份 | 未驗證 |
| V06 | 歷史、收藏與續播的持久性 | 上游歷史收藏＋自訂來源 owner | 未驗證 |
| V07 | 合成片目詳情與首集起播 | 上游詳情首播 | 4ff 成品 API30 雙 ABI、EXO/MPV：一般詳情進入、首集真請求、變動畫面/進度/暫停續播退出通過 |
| V08 | 增加收藏與觀看歷史 | 上游收藏/歷史 | 未驗證 |
| V09 | 跨來源搜尋與詳情更新 | 上游跨源搜尋＋自訂失效回覆拒絕/空頁重試 | 4ff 成品 API30 ARM64：同名卡片、延遲詳情、重開及真實慢回覆搜尋實測通過；20 項 host／兩負對照通過；045 ARM64空頁手動重試已實跑通過 #52749324450 |
| V10 | 分集重繪、續集與預載 | 上游預載＋自訂精確請求、偏好改變及晚回覆 | 未驗證 |
| V11 | 順播／倒播與第二集（ARM64） | 上游順倒播＋自訂 episode 身份 | 未驗證 |
| L01 | 合成 M3U 匯入與開始播流 | 上游 M3U＋自訂安全匯入/STRM admission | 4ff 成品 API30 雙 ABI、EXO/MPV：普通 M3U 匯入、首頁直播、兩台真請求/畫面/進度及單次遙控換台通過；快速連切/備援另未測 |
| L02 | 遙控切台（D07，另加觀測） | 上游遙控＋自訂 channel/input owner | 4ff 成品雙 ABI、EXO/MPV 普通單次遙控換台及匹配站名/請求/畫面通過；不是舊 instrumented D07 或快速連切全項通過 |
| L03 | 遙控切台（D07，未加觀測，ARM64） | 上游遙控＋自訂 channel/input owner | 未驗證 |
| L04 | 直播來源、清單與備援線 | 上游清單/備援＋自訂 source/服務 owner | 未驗證 |
| L05 | 頻道管理與定位 | 上游頻道管理＋自訂原分組/收藏映射 | 未驗證 |
| L06 | 節目表（EPG）與台標 | 上游多日 EPG＋自訂 exact-airing/快取/transport | 4ff雙ABI普通雙台精確列、單一選中、重開當日快取及XML/台標回覆通過；台標像素/跨日/回看/代理未驗證 |
| L07 | 回看與直播互轉 | 上游回看＋自訂 timeshift park/route owner | 現碼回看模板/解析/受控網址 27 項 host 通過；Android 回看/直播互轉未測 |
| L08 | 遙控切台（D07，未加觀測，ARMv7） | 上游遙控＋自訂 channel/input owner | 未驗證 |
| P01 | 合成 MP4 播放控制（D08） | 上游播放控制 | 4ff 成品 API30 雙 ABI/API28 ARMv7：EXO＋MPV MP4 實播、出畫、暫停/續播/退出通過；更多控制未測 |
| P02 | Media3／ExoPlayer | 上游 Exo＋TV scoped transport/字幕/預載 | 4ff 成品 API30 雙 ABI/API28 ARMv7 的 EXO MP4/HLS/DASH/MKV 全過；代理、字幕/預載整合未驗證 |
| P03 | MPV 與跨核心切換 | 上游 MPV＋TV 能力/解碼/原生相容接線 | 4ff 成品 API30 雙 ABI/API28 ARMv7 的 MPV MP4/MKV 預設出畫及控制全過；正在播放中跨核心切換未測 |
| P04 | 其他串流、封裝與保護內容 | 上游格式/保護內容＋TV 光碟/網路擁有權 | 未驗證 |
| P05 | 視訊與顯示 | 上游顯示；TV 能力門與真機差異 | 未驗證 |
| P06 | 音訊與輸出 | 上游音訊；TV PCM capture/直通狀態 | 未驗證 |
| P07 | 播放控制與遙控 | 上游控制＋TV key/scrub/menu owner | 未驗證 |
| P08 | 字幕與翻譯 | 上游字幕/翻譯＋TV 重名標示/交易選擇/取消 | host 音字幕列 17 項局部通過；Android 未驗證 |
| P09 | 彈幕 | 上游彈幕＋TV scoped transport/畫面 owner | 未驗證 |
| P10 | 外部播放、投放與畫中畫 | 上游外部播放/投放＋TV 保留回覆/替換 owner | 現碼回覆/連續重建 74 項、首頁轉交 21 項 host 通過；Android 外部播放器/投放/畫中畫未測 |
| P11 | 選擇 MPV 後從外部 VIEW 入口播放 | 上游外部 VIEW/MPV 入口 | 4ff 成品 API30 雙 ABI/API28 ARMv7：正常設定選 MPV 後經外部 VIEW 播 MP4/MKV 通過 |
| P12 | MKV 多音軌及字幕切換 | 上游多音字幕＋TV 重名標示/列 owner | host 音字幕列 17 項局部通過；Android 未驗證 |
| P13 | 緩衝取消與恢復 | 上游緩衝＋TV 取消/恢復 owner | 未驗證 |
| P14 | 由外部 VIEW 入口播放獨立合成 MKV（ARMv7） | 上游外部 MKV 入口 | 4ff 成品 ARMv7 API30/API28 的外部 VIEW 合成 MKV 實播通過 |
| P15 | HLS 片段請求（ARMv7） | 上游 HLS＋TV 網路身份 | 4ff 成品 ARMv7 API30/API28：實際 HLS 清單與 TS 片段請求及出畫通過 |
| P16 | DASH 初始化與影音分片請求（ARMv7） | 上游 DASH＋TV 網路身份 | 4ff 成品 ARMv7 API30/API28：DASH 初始化與媒體分片請求及出畫通過 |
| P17 | 合成 HLS 實播證據 | 上游 HLS 實播 | 4ff 成品 API30 雙 ABI/API28 ARMv7：合成 HLS 出畫、進度、暫停/續播/退出通過 |
| P18 | 合成 DASH 實播證據（ARMv7） | 上游 DASH 實播 | 4ff 成品 ARMv7 API30/API28：合成 DASH 出畫、進度、暫停/續播/退出通過 |
| P19 | 獨立 MKV 暫停及進度核對（ARMv7） | 上游 MKV 暫停/進度 | 4ff 成品 ARMv7 API30/API28：EXO/MPV 合成 MKV 進度、暫停/續播、出畫及退出通過 |
| N01 | 網路切換與恢復 | 自訂：TV 網路恢復，不誤殺播放 owner | 未驗證 |
| N02 | HTTPS、憑證與錯誤提示 | 上游 TLS＋自訂 pin/錯誤去敏/不降級 | 未驗證 |
| N03 | 合成標記的日誌檢查 | 驗收：去敏與合成標記 | 未驗證 |
| N04 | 長時間穩定性與資源 | 驗收：有界工作/釋放/長時間穩定 | 未驗證 |

待收口：563/590 投影逐路徑審核、593 全部自訂新增分類、明示重設計的驗證、598 組件及實際入口驗證。沒有把來源編譯或舊 32/68 轉作本表通過數。

### 563／590 播放 DNS 路由核對

在 590 `XrayConfigFactory` 可見的專用 DNS tag、四個固定 resolver、拒絕保留地址回答與顯式 proxy routing，並未全部出現在 593 `native-bridge` 的輸出。598 已於 `tv/overrides/native-bridge/bridge/library.go` 補回這組歷史設定，且加上 SOCKS/HTTP 相同目的地守門與離線 Core schema 測試。離線 schema host CI 已通過，當前來源 bridge 已雙 ABI 編譯與連結通過並帶入隔離 TV 建置；實際 Core/DNS 流向、Android 與 APK 仍未通過。新來源產物詳見 TESTING.md，不能把舊相容 artifact 當成新修正證據。

## 實際後端能力差異（未完成，不隱藏）

目前使用可重建的公開／我方媒體後端接到官方 598 App 源碼，不把不存在的私有 API 造為空實作。以下明確列為能力差異與待驗證，不算自訂功能零漏項驗收：

- MPV script：沿用 593 實際 TV projection 的有界本機播放動作語言，支援其原有按鈕、啟動事件與命名綁定；不具備任意 Lua VM。598 的 client/receipt 生命週期已接入實際動作引擎，尚待本輪 host/Android 驗證。
- SABR／多段來源：目前後端沒有 MPV 多軌供應介面，經實際 Exo SABR／拼接來源處理，不聲稱 MPV 等價；上機及切核心驗證仍待完成。
- 光碟：現有後端提供未加密標題導航，不執行光碟 Java 選單。BD-J 套件檢查只驗簽名／內容／版本穩定性，介面明示「套件驗證，Java 選單不可用」，不是 VM 啟動通過。
- CMG：只保留來源分類／參考頁與 transport owner 的路由資訊。標準 HLS 和合法平台 DRM 仍走正常來源；未實作專有媒體處理，不能宣稱相關來源可播。
- 第三方彈幕：真實有界 parser 的 28 項合成資料 host 檢查通過；外部服務、字幕畫面和 Android 播放尚未驗證。

零漏項審核還須逐一對照 563／590／593 的動態 TV projection，而不只看原始檔差異。初始索引與 69 項驗收表不是完成證明。

- 補充後端差異：此 MPV 原生產物為 EGL，Vulkan／直接 MediaCodec surface／指定解碼器名稱及音訊解碼模式選擇不可用，不虛報套用。影片解碼模式仍呼叫實際 native session。RTSP 則保留官方 1.11.1 全部 transport 原始碼，以明示補丁恢復每項目的 UTC/NPT 回看 Range，新增 host 與 Android 驗證仍待通過。

### Upstream/custom boundary clarification

The mandatory parity target remains only our own 563→590→593 additions. Old upstream wrappers are not mandatory artifacts. Source-backed compatibility adapters are retained only where current official 598 callers need their behavior; replacements and actual backend limitations above remain explicit. Component versions continue to follow the current upstream baseline, not downgrade to accommodate old extensions. The separately named 1.11.1 cache helpers and compile-only official checker annotations follow this rule. Current build and custom-feature audit are still incomplete.

- Cache/preload: actual auth-partitioned downloader/cache wiring and live budget changes; MPV only byte warming, no native playlist/decoder equivalence claim.
- Timeout and decoder controls: actual request-owned no-progress timeout and selected codec candidates, host contract evidence only.
- Subtitle/artwork/screenshot compatibility: use public Media3/platform entry points; private retained-frame capture and unsupported bitmap types are not declared available.

### F-X09 三代完整別名核對

563 與 590 的 `XrayBuiltinLiveCatalog.java` 完全同 SHA-256 `13ad83e65471a2675410ba0dbe0b3d7fb361f237ee35f479f4f3f665579bf7e1`；593 `BuiltInStations.java` 改變封裝但三代全部 **300 個 literal 別名集合一致**。對目前 598 實際 `ChannelRules` 的逐別名驗證共 2711 項本地 host 檢查通過，涵蓋台名／顯示名、大小寫、Unicode 空白、593 BOM 修正、預設不啟用、不可把分組擴大為內建選台、回看排除、自訂聯集及精確名稱邊界。固定來源及資料見 `tv/history/live-rule-catalog.json`。這只收口此資料與純政策範圍，尚不等於 Android 自動路由／OFF 切台或全案零漏項通過。

- 整包編譯里程碑：`24109e35` / Actions `52724657066` 的 TV assemble 已通過，210 媒體來源真實型別檢查通過。這只更新編譯等級，並不把表內任何未驗證功能自動改為通過。可安裝雙 ABI 測試包保存、基礎啟動與轉譯測試接續處理。

- 雙 ABI 包裝里程碑：`1c543640` / Actions `52726294292` 已保存兩個簽名／ABI／原生來源／對齊檢查通過的獨立測試 APK，詳見 TESTING.md。Android 啟動、JNI 與功能尚待實測，未冒稱 A01 完整通過。

## 舊做法獨立重評

2026-12-30 使用者明確允許捨棄不良／多餘舊實作並重寫，不以舊碼原樣保存作為目標。使用者可感知行為的撤除必須另行點名，不能藏在相容層調整中。

| 決定 | 範圍與原因 | 目前證據／差異 |
| --- | --- | --- |
| 評估後保留 | 播放 owner／取消政策、獨立草稿保存與安全資料清除日誌；它們保護使用者實際選擇，非舊上游封裝 | 純政策與部分 host 已驗證；Android 接線待測 |
| 評估後保留 | 三代 300 台名別名；備份列身份、型別還原及失敗回滾不覆蓋更新的 UI 選擇 | 2711 別名、24 備份列、603 型別及 50 回滾 host 檢查；不冒稱 Room／Android |
| 捨棄／重寫 | 以舊 private Media3 API 或整個舊類降級遷就新 App 的做法；改接官方 1.11.1 公開 API 和單獨命名的必要擴展 | 210 媒體來源與整包編譯通過；實際媒體仍待測 |
| 捨棄／重寫 | 虛構 MPV 預解碼／playlist、無實際收據的輸出及截圖狀態；改為真正 byte warming、能力拒絕和平台 PixelCopy | 不把 byte warming 當預解碼；已列 MPV 後端可感知限制，未隱藏 |
| 捨棄舊做法，明示行為差異 | 不恢復自動初次憑證信任，保留向管理者核對後的手動確認；第一次看到對方憑證不等於已獨立確認身份 | F-X05／舊 X06 少了自動初次取得的便利，需點名匯報；Android 未驗證，沒有宣稱舊流程等價 |

這份表仍隨盤點補充；不是「全部舊實作都合理」或全案零漏項完成聲明。

## 重評後保留／改寫：受控來源與跨站轉址

- **保留原做法並補測**：STRM 只讀有界 UTF-8 第一行、拒絕私網/嵌套指標/不安全降級；直播來源票據必須仍屬目前畫面，舊回覆不能改新來源。這些限制符合「只處理目前播放、不暗中改走直連」的原目的，沒有理由換回普通全域 HTTP 請求。
- **捨棄舊做法**：跨站轉址只刪幾個常見認證標頭的黑名單，會漏掉服務自訂的 token 標頭。新增測試實際重現後，改為只帶一般播放格式／語言／範圍標頭；同站認證不變。
- **使用者可感知差異**：少數要求把自訂認證標頭直接轉送到另一網站的來源，現在可能拒播，不會默默外送 token 或回直連。這是明示安全收緊，不冒稱完全無差異。
- 目前 53 項本地 host 檢查通過；新版 APK 與 Android 端仍待驗證，不能因此把 F-X12／F-X13 全項標綠。來源與決策見 `tv/history/scoped-source-review.json`。

## 重評後保留：待機與網路恢復

563／590 用全應用的前後台監聽與恢復世代；593 已拆成「目前電視畫面」的有限恢復與獨立投放生命週期。598 經重評保留後者，不再加回第二套全域監聽：短暫切回桌面、網路沒有變時，不清掉仍能播放的連線；真正喚醒、長時間後台或網路身份變了才處理目前畫面。首頁才重整一般 API／來源載入，播放器不因此被全域取消。

保留理由是實際碼中已有明確畫面、節目和回調所屬關係，延遲重試有上限，退後台即失效；新測試對目前恢復控制器完成 276 情境／2240 斷言。這不是把 563 的每個內部步驟原樣搬回，而是保留使用者要的恢復目的，避免重複清理與舊畫面干擾新畫面。**仍未宣稱首頁載入整鏈、真斷網播放或海信待機已通過。** 來源證據見 `tv/history/recovery-review.json`。

## 重評後保留：手機傳送草稿

保留 593 的「先在電視開傳送畫面、掃新 QR、電視確認、再另按保存」；不恢復 563 共用網頁 `/action` 直接送節點／規則的做法。一次性票據、三分鐘總期限、編輯器關閉或換網即失效，能避免舊手機頁面晚到後改了另一份草稿。現有接收器使用真 NanoHTTPD 訊息、假 socket 跑過 673 項 host 檢查。

**使用者可感知差異：舊手機網頁不能沿用來送 Xray，必須在電視重開傳送畫面掃碼。** 這是 593 已有邊界在 598 經評估後保留；手機代輸入功能本身仍在，不代表手機到電視的真實流程已驗收。HTTP 沒有加密，只在信任的區域網路使用，不把 QR 票據說成手機身份驗證。見 `tv/history/phone-review.json`。

## 重評：外部播放回覆、首頁穩定刷新及自更新邊界

保留 593 新增的結果所有權與重建保存：舊外部播放器晚回覆不能推動新的一集；已經接受但尚未執行的續播／下一集，在連續畫面重建後只送一次。原路徑使用 UUID 和動作／時間，不保存私密 Intent 或網址。首頁同內容更新保留列與卡片位置，換站、換樣式或內容順序變動則正常重建，不為了「穩定焦點」錯保留舊內容。現碼 117 項 host 情境通過，沒有宣稱 Android 外部播放器或遙控實測；詳見 `tv/history/screen-owner-review.json`。

F-U01 保留 fork 防覆蓋；`Updater` 的 TV start/onConfirm/success 入口拒絕上游 APK 更新，Home 單獨調用模組目錄檢查，不直接安裝模組。三語 TV 名稱仍為 FongMi-Xray；本輪隔離測試 APK 另標 598 Test 以免覆蓋原版。未恢復 563 固定舊上游的全面停更策略。

### MPV 輸出做法重評

**捨棄舊做法**：目前可重建 MPV 不應仍提供未具首幀回報的 Surface 選項。實測相同 APK、相同媒體，Surface 黑屏而 Texture 雙 ABI 通過。改成 MPV 固定 Texture 並明示原因；EXO 仍保留原 Surface/Texture 偏好，不替使用者改值。這是使用者可見的選項限制，不冒稱私有上游後端的所有輸出能力已等價。版本完全不降級，新修正待編譯及預設輸出重驗。

輸出頁再審發現另一個舊接線問題：全域設定仍讓使用者打開目前後端不支援的 MPV 直接輸出／硬體 Vulkan 補幀，會造成設定看似有效但實際未啟用。已隱藏這些不可用入口，保留既存偏好、不假裝播放能力齊全。現碼輸出 Activity/設定的 21 項 host 契約通過，含返回 EXO 時保留原選擇；不是硬體輸出測試。


### 新成品 Android9 基本播放收口（非原生 Core／海信）

4ff6fd9 新成品在 #52734792866 通過 ARMv7 EXO 的 MP4/HLS/DASH/MKV、MPV 的 MP4/MKV；每項皆核對實際請求、變動畫面、進度、暫停/續播及退出。採正常設定讀回路徑，沒有強行在測具切 Texture。這只收口這些 API28 轉譯子情境，Xray 原生檢查仍屬另一個未解卡點，Android11 雙 ABI 同包實測續行。


4ff 新成品的 Android11 雙 ABI 預設 EXO/MPV 基本實播亦已全過（#52734792721）；對應紀錄與邊界見 `docs/TESTING.md`。外部 VIEW 的 12 項與 Android9 的 6 項分開，不當作 18 個新增功能或全路徑驗收。

## 候選來源是否真正進入新TV輸入的逐檔核對

`tv/history/source-retention-review.json` 對全部315個593 TV候選逐檔核對當前實際輸入：201個與舊自訂輸入逐byte相同、113個已適配、1個保留原自訂的全域分類Cache刪除。缺檔為零，host會檢查摘要漂移。**這只是候選檔案沒有被漏掉，不能替代563/590投影交叉核對、逐功能語意或Android驗收。**

另有1個新上游MPV專用的 `MpvSabrSource` 包裝未進入TV包：可重建MPV後端沒有其私有 `MpvTrackSource` 接口，當前引擎選擇明確把SABR交給EXO，而非悄悄直連或假裝MPV支援。這不是三代我方自訂功能，但屬於與新上游私有後端的可感知差異，必須公開：**即使偏好MPV，這類特殊來源仍由EXO處理；實際SABR播放尚未驗證。** 不因此拉低上游版本。

## 普通直播入口與節目表續測

4ff 成品在 Actions #52738847497 的 API30 雙 ABI、EXO/MPV 四組普通直播全部通過：從設定匯入 M3U、首頁直播、第一台真請求與變動畫面、一次遙控下鍵到第二台、暫停/續播/退出。前輪失敗來自腳本沒有先退出 Android 觸控模式；本輪先按普通 Tab 並核對焦點，沒有改 APK、暗中呼叫換台或取消斷言。快速連切、備援線與回看仍未測。

另新增普通節目表驗收入口（目前待 CI）：使用既有已固定摘要的自製 XML/台標夾具，透過中鍵/右鍵開表，核對兩台各自節目、重疊節目只能選中一列，以及當日重開不重抓 XML。此處不預報通過，也不把同日測試當跨日/回看或海信測試。

## 563/590 自有模組的逐輸入對照

`tv/history/older-module-crosswalk.json` 逐一記錄兩代 `xray` 與 `tv-recovery` 的全部正式 Java/AIDL/manifest 輸入，共 70 筆（563：32、590：38），各有舊 commit/摘要、9 個行為組別與目前實作摘要。另固定 590 的恢復、host、設定、前景與顯式停止投影來源，共 103 筆列記錄，其中手機列僅記錄而不匯入。歷史輸入集合及摘要已本機重讀核對；CI 只驗目前映射身份和結構，不把它當執行結果。

- **保留行為、改掉舊架構**：目前節點儲存只由 TV 設定/播放主程序讀寫，三個私有工作程序接收各自操作；因此不再搬回舊的跨程序儲存 Provider。保留損壞/未設定區分、清除意圖、回滾失敗封鎖與播放撤銷。源碼呼叫點及非公開程序邊界已核對；Android 真保存與清除仍未通過。
- **不還原舊模組外形**：播放、測速、草稿各自程序與訊息所有權，替代舊 AIDL/operation 類；逐畫面恢復取代舊全 App 協調器。保留的是使用者能力與邊界，不是原檔案名稱。
- **已有明示差異**：初次憑證信任改為管理者核對後手動確認；舊常駐網頁的節點/規則提交改為本次 TV 開啟的短時 QR 草稿，另需電視確認、另行保存。不得把這兩項說成舊流程完全一樣。
- **仍未閉合**：70 筆模組對照不是全部 103 筆 host 投影的逐列語意驗收，也不是 593 的 315 候選全部完成。這些後續差異、Android 可測流程與原生 ARM/海信結果仍各自記錄，不以檔案數取代功能通過。

## 590 投影逐入口對照及真實缺口

`tv/history/older-projection-review.json` 已把前述四個590投影的103筆來源記錄逐筆對到目前接線、取捨及來源摘要，含3筆手機排除。這是來源索引，不是103個功能通過。較明確的重寫包括：臨時QR取代常駐手機頁／EventBus、獨立播放用連線不繼承普通主機認證快取、598原生字幕檔讀取入口接回目前播放範圍，以及獨立保留模組通知的fork防覆蓋。

不能藏掉的三組缺口共涉及21筆舊投影：
- 舊590的「首頁真正收到成功回覆才完成恢復」與卡住來源清理的有界處理，目前不能由已通過的生命週期host測試證明。598目前啟動刷新後即結束該次恢復票據，後續回覆仍需接線核對與修正。
- 新接線對受保護的遠端STRM回看明確拒絕，不偷偷直連；與590舊解析器可接受的範圍仍須逐條核對，不能宣稱等價。
- 直播受保護時已抑制台標，但舊服務層圖片請求在切換Xray時的取消／阻止，與目前普通ArtworkBitmapLoader的點播和過渡狀態尚未證明等價。

這三組由主力續查處理，不需使用者補資料或拍板；不把「有來源檔／已編過」當成解決。其餘語意和Android狀態仍按各表保留，不以此索引宣稱三代零漏項收口。

### 服務圖片隔離缺口的本輪修正（尚待新APK）

前述第三組已完成來源修正：沒有直接搬回590綁在舊播放器鎖上的類，而是改為目前服務自己的圖片請求管理。換來源、切到受保護播放、取消或服務銷毀時取消舊遠端圖片；Xray範圍內不借普通直連補圖；一般本機圖示不受影響。來源切換發生在圖片載入回呼中也會拒絕晚登記。29項現碼host情境及3個故意去掉防護的負對照通過，接線先於來源發布；整包重編與新APK回歸仍待CI，尚未稱原生代理播放通過。其他兩組17筆投影仍明確開放。

A05本機來源與備份還原：4ff成品已在API30 ARM64由一般檔案選擇器／系統權限入口通過兩站切換冷啟讀回、備份、成功還原與壞備份失敗後保留既有設定。這是已完成的普通入口實測，不是所有備份格式、USB或海信結論；證據見TESTING。

## 首頁恢復成功回覆缺口已重接（本輪待整包與Android）

前述590投影的首頁部分已修正：不再「發出刷新就算恢復」，必須本次首頁請求真正成功、內容可解析、仍是原本來源和畫面，才完成恢復。舊回覆、錯誤網頁、空白回覆及換源後回覆都不能冒充成功；回覆丟失也只有固定次數和期限，不會無限重試。保留593逐畫面觀察方式，沒有搬回舊全App協調器，也沒有為舊寫法降低組件版本。

24組目前恢復類的host情境、3個故意拆掉防護的反例、真本機HTTP搭配目前解析方法的27項檢查及ViewModel回覆所屬檢查已通過；框架、來源物件和任務送達邊界仍有測試替身，**不是Android斷網或海信待機通過**。舊來源清理若卡住的有界處理仍開放，因此不把F-N01或兩組17筆投影一筆勾完。見 `tv/history/home-receipt-review.json`。

服務圖片隔離修正的e5f74dc5成品已在 #52744172351 重新雙ABI編譯成功；它與本次首頁修正仍需各自的新包驗證，4ff的普通播放結果不挪用。

本次首頁適配後，315候選仍完整在位：201個與593逐byte相同、113個已適配、1個保留自訂刪除；數字變化是兩個原樣輸入新增了回覆接線，不是功能刪除。

### 壞來源清理隔離的本輪重寫（仍待整包／Android）

舊590反覆排程收尾的做法不直接搬回。新TV把已換下來源的清理放到獨立、數量有上限的工作隊列，避免清理卡住占滿一般網頁請求工作池；舊來源立即不能再交出新結果，這一步也不等待它可能卡住的鎖。一般清理最多32個未完成來源，另外保留4個退出位置，不無限加執行緒或重試計時器。

**已知限制明示：** 外掛若永遠不返回，程式不能安全強殺那段碼；滿載時暫緩下一次整批來源重設、保留當前來源並記錄固定警告，首頁普通請求仍可繼續。上游外掛初始化和晚完成的自行收尾並未全部移到這個隊列，不宣稱已把任何壞外掛完全隔離。21項真JVM執行緒／合成外掛檢查及兩個拆掉防護的反例見 `tv/history/loader-retirement-review.json`。F-N01的Android斷網與海信待機仍未過，也不靠這次host把兩組17筆未收口來源全部勾掉。

### 受保護STRM回看不再一律拒絕（本輪待整包／Android）

前述第二組缺口已開始補回：選節目時先固定當次回看時間和模板，等Xray所屬的讀取流程真正解析出媒體網址後，才把回看時間套到媒體上；不拿STRM檔案網址直接改參數，也不為了查出網址偷偷先直連。模板若換到另一個網站，不把原網站的憑證或請求頭一起帶過去；私網、巢狀STRM及從HTTPS降回HTTP仍拒絕。

19項目前格式／來源准入與22項實際LiveActivity方法配合替身的檢查通過，普通回看27項仍通過，含去掉跨站清理及過期畫面拒絕的負對照。這只是補回對應源碼行為，不把原生Core卡點、Android代理回看或其他舊解析器範圍冒稱已完成。兩組17筆來源目前仍保留開放狀態，見 `tv/history/protected-catchup-review.json`。

## 590 特殊解析器邊界核對與重寫

已逐一核對舊投影的 Strm、Source、LivePlayRequest、LiveDataSource 四列。發現新接線雖會在安裝播放器時拒絕不受控結果，但部分特殊來源可能在那之前已呼叫普通解析器。現已補上「解析器執行前」的保護閘，連第二層分集都保留同一限制；普通直連及598原本的停止/取消/分集處理不改。44項實際分派方法的惰性解析器檢查與兩個負對照通過，仍待新整包與Android，見 `tv/history/resolver-gate-review.json`。

使用者可感知的限制：**選擇Xray時，不具備受保護傳輸的特殊解析器或內嵌網頁會明確拒絕，而不會偷偷用普通網路試一次。** 這不是聲稱所有此類來源都能代理播放。舊WebView自動回退直連不恢復；未選Xray時沿用上游行為。本機STRM仍在本機讀取，遠端STRM仍等所屬保護路由就緒後才讀。

045成品背景播放OFF的雙ABI EXO/MPV四組普通離頁暫停/回來續播已於 #52748565511 通過；不等於原生Core、程序死亡或海信待機通過。新增選集驗收仍卡測具焦點；首頁短待機未收見預期回覆，長待機路徑另驗，不合併冒充。

補充細項來源與決策見 `tv/history/expanded-feature-review.json`。新增索引不是新加產品功能，也未拿走使用者行為；是把原先被大類掩蓋的舊自訂行為拆清楚。381項本機檢查不等於381項真機驗收。

## 無衝突並非免審：34個自動合併項已逐份核對

`tv/history/nonconflict-review.json` 記錄34份「文字能自動合併、但上游有改」的完整舊TV投影→目前輸入差異、來源雜湊與逐檔理由。設定頁反向焦點、預載開關、字幕新API/圖片字幕類型、瀏覽器播放意圖、SMB憑證拆分、新解析模組、回看天數與視窗尺寸都沿用新上游，不以回舊版本換取省事。舊owner、取消、固定重設與分集展開等自訂範圍仍保留。這完成該34檔來源語意核對，不代表其所有Android操作已驗收，也不代表其餘候選一律完成。

新增381項主機檢查已於 #52750994259 通過；另48分集、18直播收藏/SQLite、24瀏覽器文件回覆在目前源碼本機通過，待新提交CI。這些結果均不代替Android操作。

## 長待機首頁的實際回覆驗證

成品 `eaae9e5b`、測具 `c9d9bef0`，[#52750536834](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52750536834) 在 Android 11 ARM64 轉譯通過：每輪普通睡眠92秒；先503再200更新卡片、連續三次503停止重試並保留原卡、下一次喚醒成功更新。不是短待機、換WiFi、DNS/DoH、原生來源或海信實測；第一輪短待機未觀察到所需請求的失敗紀錄仍保留。

補充功能索引的471項host檢查（331＋50＋90）已全部在 #52751686489 通過；34個自動合併來源指紋核對也通過，指紋數不是功能測試數，亦不代表三代零漏項盤點已收口。

## 同上游底稿的自訂差異再審

`tv/history/unchanged-upstream-review.json` 現已記錄全部124個完整自訂差異的逐檔決定，範圍是官方593與598相同底稿上的我方改動，不以「未衝突」冒充完成。此124項的來源語意對照已完成，不等於315項全部功能收口，更不等於Android通過。另補列獨立的壁紙交易/回滾功能 F-W01，並明列清快取保護匯入檔及刪除歷史後不得復活的行為；這是補齊既有功能索引，不是本輪新增產品功能。

## 普通選集與列表順倒序實測

`045061bc` 成品在 Android 11 雙ABI、EXO/MPV四組全部通過 [#52750536707](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52750536707)：由首頁正常進分類、卡片、詳情，四次播放方向/列表順序切換，再按遙控器選第二集。確認新MKV請求、正確集名、實際進度及變動畫面，並暫停/恢復/退出。自動連播、同ID父列展開、歷史恢復及代理不在這次通過範圍。第一輪測具焦點失敗保留；第二輪只修正測具不再用TAB移走已看見的焦點，產品未改。

此輪完整讀取124份「官方593與598底稿相同」的歷史自訂差異及現版差異，補明F-L03一般直播目錄、F-O08多層資料夾/篩選、F-S03精確偏移/設定會話；只是補齊索引，沒有新增產品需求或改手機版。指紋檢查把此124項來源決定固定下來，來源數不計入功能測試通過數。
