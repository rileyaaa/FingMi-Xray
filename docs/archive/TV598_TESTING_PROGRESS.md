# 历史测试过程，不是当前结果表

保留至a654997的逐轮记录，包括旧包和失败。现状见 [TESTING.md](../TESTING.md)。

# TV 598 測試與交付狀態

**仍在整輪驗收與三代對照中，未完成海信驗收。** 最新已編譯成品是 eaae9e5b（首頁成功回覆、有界來源清理、受保護STRM回看及特殊解析器前置保護），整包 #52748978581 與 host #52748978400 均成功。

普通Android播放、點播/直播入口、重名音軌、節目表、QR關閉和備份還原的已過紀錄主要屬4ff成品，不能挪用成新包全過。045成品背景OFF返回已在雙ABI EXO/MPV四組全部通過 #52748565511，ARM64搜尋空頁手動重試通過 #52749324450。最新eaa成品首頁長待機真HTTP失敗/成功、重試上限及後續恢復在API30 ARM64通過 #52750536834。**原生Core的ARM轉譯初始化仍阻擋代理真實流程，原生x86同源對照通過不代表海信已過。** 下方歷史段落按時間保留，當前狀態以本表及各項明確成品身份為準。

## 最新同包整輪

現在已將11條既有普通功能驗收統一指向最新eaa雙ABI成品重跑，包含Android11/9播放、點播/直播、搜尋/空頁重試、節目表、備份還原、重名音軌、QR與背景OFF。來源及建置輸入與目前分支逐byte無變更；各項結果未回來前仍保留舊包證據，不先算新包通過。首頁恢復已是同一成品通過；壁紙與新增的字幕介面/畫面驗收另行收口。

## 已確認

- 乾淨基線 commit `34de5c3d83f21a4064195ab4ca707eb4d94c39d7` 的完整 tree 與官方 5.9.8 `230763ca99d8f99d25f7674d6845210d01cbd397` 相同。
- 434 個補入的官方 blob 與所有新目錄 tree 均以 Git 物件 SHA 核對；這只是來源完整性，不是測試通過。
- 舊分支未修改；未啟用 Freestyle；未建立 Release/Tag 或替換 ZIP。

## 目前驗證層級

| 層級 | 新分支狀態 |
| --- | --- |
| 三代來源/差異盤點 | 進行中；機械候選不等於功能清單完成 |
| 靜態/host 單元與契約 | 部分通過，見以下逐輪證據；不是 Android 驗收 |
| ARM64 / ARMv7 整包編譯 | eaae9e5b 雙ABI編譯、校驗及簽名成功（#52748978581） |
| Android 11 x86 轉譯啟動及 TV 實際入口 | 先前成品雙ABI安裝/冷暖啟動/返回/背景/喚醒通過；有效原生離線檢查未過，見已知Core卡點 |
| Android 11 合成播放與普通功能 | 4ff雙ABI EXO四格式、MPV兩格式；普通點播/直播、重名音軌、節目表、QR關閉等已過；A05與V09子項為ARM64。各自範圍見下方，非新包全過 |
| Android 9 對照 | 4ff ARMv7的EXO四格式與MPV兩格式已通過 #52734792866；官方映像只在授權CI臨時使用。Core原生初始化未過 |
| 首頁恢復／來源清理／受保護STRM回看新改動 | 目前方法host正反例已過；eaa長待機首頁真HTTP恢復已在ARM64轉譯實測；換WiFi/DNS/Spider及代理鏈未驗證 |
| 海信 TV 原生 ARM、硬解/聲音/遙控器/待機 | 未驗證，最終交付待實機清單 |

## 新分支逐輪證據

| 來源提交 | Actions | 已證實範圍 | 不涵蓋 |
| --- | --- | --- | --- |
| `2039d59b4522fccb62d8038d21639f5738cc56d1` | [#52713678302](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52713678302) success | 134 政策、44 合成表單輸入、15 新音軌列模型與舊列拒絕；原始 app/catvod/Gradle 與 Mobile 輸入相對乾淨基線無變更 | Android、Core/JNI、整包 |
| `15bcea55c7dd73b98a4630e7d8dde5d847c9df41` | [#52714224685](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52714224685) success | 前述全部；另 33 項 exact Epg/EpgData/EpgLoader + 真 Gson/OkHttp 的 synthetic localhost HTTP 檢查 | XML 解析 runtime、真 Channel UI、Android |
| `13f1ac95729807bc8fbdb2380c72df196c263092` | [#52714978649](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52714978649) success | 134 政策、44 表單、17 音字幕列、35 EPG/HTTP、13 網頁拖動、9 狀態重試；272 Java 僅語法檢查 | 不含 Android、全 app typecheck、APK |

EPG host 檢查覆蓋：錯日/錯型資料、壞列隔離、重複節目、完整日期、跨午夜、DST 缺口、重疊時單一選中、空日 60 秒重試界線、上游擴展歷史、逐日發布、HTTP 非成功不入快取、舊 owner/切線不寫入、共享 guide 走所屬 client、失敗不回退全域 client。

`TV598_JAVA_SYNTAX` 僅表示 JDK parser 接受語法，不代表符號、依賴或 Android API 已編譯通過。新增測試使用的四個 Maven JAR 以歷史固定 SHA-256 與長度驗證，見 `scripts/tv598/epg-jars.lock`。

## CI 與隔離

`TV 598 source inventory (not an APK build)` 只讀取固定的 563/590/593 和官方源碼，物化 593 真正 TV source projection，保存差異/合併候選。其自動提交只能寫新 `tv-598-clean` 的 `migration/tv598/`；候選不接入任何 source set。不得把此 workflow 成功顯示為 APK 或功能測試通過。

起初環境清單為空，因此用 GitHub connector 與 hosted CI 起步；後續已連上雲端電腦，執行來源盤點、JDK21 host 檢查及成品校驗。本地沒有 KVM，實際 Android 使用獨立的 GitHub-hosted 隔離 runner，不使用 Freestyle。單點外部失敗保留證據，其他獨立項目繼續推進。

## 既有證據不可混用

593 的 host、舊 APK 或 32/68 等歷史數字只作對照，不算 598 已通過。既有轉譯環境的 native SIGILL/SIGSEGV 也不能直接推論新分支/海信真機結果。對每個測試記錄 commit、ABI、Android/API、native bridge、fixture、操作與實際結果。

## 最終海信實機核對

大白話逐步草稿已寫在 [HISENSE_TV_CHECKLIST.md](HISENSE_TV_CHECKLIST.md)，尚不是「可正式開測」通知。完成轉譯收口後以對應最終 APK 更新。

- 確認測試包簽名與現裝版本，不以不明簽名強行覆蓋或清資料。
- 冷啟動、待機/喚醒、切網/斷網恢復與遙控焦點。
- Xray 開/關、標準單節點保存/測速、直播自動規則、切台/切集及失敗不直連。
- 硬解、HDR/DV、音訊直通/多聲道、字幕/ASS/同步及長時間播放。
- 對轉譯器專有故障與真實 ARM 故障分開留證。

## 雙 ABI 依賴輸入產出（不是 APK）

[Actions #52712948470](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52712948470) 已從固定 593 參考來源重建 ARM64/ARMv7 相容依賴與 Xray bridge，保留來源材料、供應項與 SHA-256 清單。

- [tv598-compatibility-inputs](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52712948470/artifacts/18225511894)：137161679 bytes。
- Artifact ZIP SHA-256：`b692f49079270ca290dc421d79435d481f876a339b46548c21eaa37bbc7cea3e`。
- 保存期限至 2027-01-13。這是 CI 暫存產物，並非正式 Release。
- 已成功的只是來源依賴製作；598 新 Media3/MPV API 覆蓋尚需補齊與實際整包編譯，不得視為 APK 通過。

後續 EPG 畫面、Cast、Timeshift 與 MPV options 來源移植仍待全 app 型別檢查與 Android 實測。

## 播放鏈來源移植收口（尚未整包編譯）

原始 69 個文字衝突與 1 個 catalog Cache 刪除已完成來源決策；播放器、字幕發布、預載、影片畫面及 MPV script API 已接上 598 新來源介面。這只表示來源衝突收口，不表示全部自訂功能盤點完成、型別檢查通過或 APK 可用。下一關為隔離 TV 建置與新組件 API 缺口實際診斷。`tv/deletions.txt` 只供隔離 TV 投影刪除，不改原始 app/Mobile。

## 實際 Android 編譯與 DNS host 證據

- `4afe650f100915eaab9706e760dc3ca9649c4e98` / Actions [#52717555226](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52717555226)：隔離 TV 已進入 `compileLeanbackDebugJavaWithJavac`，失敗，441 個編譯診斷（含缺失 API 的連鎖錯誤，非 441 個獨立功能缺陷）。沒有 APK。已據此修正來源重複宣告、漏 import 與 API 名稱接線，組件適配仍未完成。
- `6f27b322f9ae35dcc0acb8dd1be86a77d266e394` / Actions [#52717847278](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52717847278)：固定 Go 圖、44 分享表單、既有拒絕／SS 回歸及新增播放 DNS 路由 Core schema 檢查全部成功。沒有開 Core、沒有向節點/媒體/resolver 發送流量，不代表實際 DNS 路由、ARM JNI、新 AAR 或 APK 已驗證。

### 598 source compatibility adaptation, 2026-12-30

- `16fabdcc`: owned media Java class replacement passed 16 host checks using real javac class files, including inner/package-private companions, preserved native/notices and signed-JAR refusal. This is packaging provenance, not Android playback.
- TV-only source adaptations now cover track identity/restoration acknowledgments, subtitle cue lookup/prefetch, PCM float mixing, temporary speed/preparation/end/skip ownership, external seek progress, chapter navigation, paired disc keys and a separate translation cue layer. They remain **pending compile and Android validation**, not equivalent to official private extensions by assertion.
- The Media3/Android API surface still has unresolved modules. No APK, dual-ABI assembly, translation-runtime acceptance or Hisense acceptance has passed at this point.

- `0892db31` host CI: 68 seek/PCM/subtitle-value checks and 16 class-archive checks pass. Its full Android compiler still fails at missing extension types (92 diagnostics in that pass; this is not a completeness count because javac aborts early semantic phases).
- Subsequent source work adds cancellable catch-up resolution, auth-partitioned cache keys, exact-scheme source dispatch, bounded artwork loading, real decoder/output analytics, upstream-pinned charset detection, source-backed subtitle selection and request ownership. These additions are **unverified pending the next typecheck/runtime runs**.


## Current-source bridge and preload adaptation, 2026-12-30

- Source `1e395419363583619e4a1876bbb0fde8f971f391`, Actions `52720738741`: current TV bridge built for arm64-v8a and armeabi-v7a, API24/16KiB link checks passed. Artifact `18227837499` contains the matching source/recipe and fresh provenance. It is **not** an APK, installed runtime or old-593 reproducibility receipt.
- Source `f856c46256ac0ec08c3f2922c4ae1cee4c605c28`, Actions `52720590246`: host checks pass, including 68 seek/PCM/subtitle-value checks and 16 asynchronous subtitle-request checks. Inert boundaries, not Android acceptance.
- Build `52720590241` still fails with 46 early missing-extension diagnostics. Independent real-javac media-source checking exposes two Guava/java.util.function boundary errors, fixed in the next batch. Early missing-type counts are not a completeness metric.
- The next batch implements one-owner preload registration/promotion and occurrence-guarded previous-item cleanup; external subtitle source replacement retains position and the independently reserved next item. Source replacement can rebuffer, unlike the unavailable private in-place extension. Added host ownership contracts; Android behavior is pending.

- Source `ada96bee3726eb670bd6f18264c54179fc937db9`, Actions `52721309678`: all **150 actual owned media Java sources independently typecheck** against the real resolved Android classpath (exit 0). This does not cover the remaining App extension imports: the full compile still fails with 43 early diagnostics, no APK. The same run verifies and installs the matching current-source dual-ABI bridge (AAR SHA256 `466bbb4044748b87f8a583690476eebfd069b950220a467f9ae1924966beb77f`). Host run `52721309687` passes the 29 new preload ownership checks using inert playlist/manager boundaries.

## Latest integration evidence and explicit backend boundaries

- Source `c39580be21aa4aa320ca2f8c18b964f31289b6fe`: host run `52721871466` passes 28 synthetic provider-parser checks and the existing 29 preload checks. No external provider requests or Android playback are exercised.
- Full build `52721871495` still fails (18 unique early missing-type diagnostics). All **159 actual owned media Java sources independently typecheck** against the resolved Android classpath, exit 0. No APK has been assembled.
- The following source batch connects the existing bounded TV action engine to 598 script-client lifecycle, routes SABR/segmented playback through the actual Exo adapter, installs the per-item MPV source factory, and distinguishes BD-J package validation from an unavailable Java-menu VM. Host tests are added, not yet passed at this commit.
- Removing `MpvSabrSource.java` is confined to the temporary TV projection; the original upstream/Mobile source and all old branches remain untouched. It is replaced by explicit Exo routing, not an inert MPV source.
- CMG metadata is classification only. No private media decoder/cryptographic processing is implemented. Standard HLS/authorized platform DRM remain separate.
- Limitations are tracked in FEATURE_PARITY.md. Source/typecheck/host results do not establish full upstream backend equivalence, custom-feature completeness, translation-runtime acceptance or Hisense acceptance.

- Source `21b10597beb367f997f8c2506ad84424521916b9`, host `52722583511`: 31 actual bounded-action/lease checks pass. Build `52722583544` correctly refused an unlisted temporary-projection deletion; source `05455648112cb59975bbf06969b80c8c585ebbb0` narrowly allows the one reviewed path. Its build `52722689292` reaches full Java member checking, reports 89 errors, and produces no APK. Earlier 18 missing-type diagnostics masked these member errors; counts are not feature progress percentages.

### Source-backed RTSP range and MPV output integration

- RTSP stays on **official AndroidX 1.11.1**, commit `8c6678b657ede1e7883fc164ef73ed483c7796c3`. Its 47 source files replace the Maven RTSP binary only in the disposable TV projection. Four transport files are explicitly modified to carry validated per-item UTC/NPT catch-up ranges, map seek offsets and reply positions, and prevent reuse across changed windows. Original Apache notices and per-file provenance are retained in `tv/rtsp-source-manifest.json`. No transport authentication algorithm is changed.
- A pure range contract exercises UTC leap dates, milliseconds, catch-up origins, absent/server-invalid responses, exact window bounds and header-injection rejection. New source and tests remain pending CI at this commit.
- MPV uses its real App-owned data source and actual subtitle/output configuration. GPU-next is exposed where available; this EGL producer has no Vulkan/direct-MediaCodec-surface or named/audio-decoder selector. Unsupported output changes fail explicitly and controls remain unavailable, not successful empty setters. Existing video decoder-mode changes use the actual native session. Audio-effect failure state follows the native operation receipt.
- Exo output changes update the real renderer factory and retire prewarmed ownership rather than calling unavailable private preload APIs. HLS cue-break preference again snapshots into the actual TV parser's metadata.

## Cache, decoder and bounded runtime adaptation

- `f8f3b198f664542855b946b7c9ff03f6ee70d89c`: host Actions `52723213413` passed, including the 41 actual UTC/NPT range checks. Build `52723213460` failed on missing Checker Framework type annotations. The TV projection now uses `checker-qual:3.13.0` as compile-only, exactly the version in official AndroidX 1.11.1. No Media3 downgrade or bundled runtime addition.
- `TvPreCacheHelper` and `TvCacheEvictor` derive from official AndroidX 1.11.1 commit `8c6678b657ede1e7883fc164ef73ed483c7796c3`, respectively `libraries/exoplayer/src/main/java/androidx/media3/exoplayer/source/preload/PreCacheHelper.java` and `libraries/datasource/src/main/java/androidx/media3/datasource/cache/LeastRecentlyUsedCacheEvictor.java`. Apache notices retained. They are separately named TV extensions, not replacements for all upstream classes. The actual downloader receives the auth-partitioned cache key; runtime cache shrink evicts under the cache monitor.
- MPV next-item preparation warms bytes through that real downloader and the same App data source/cache identity used for playback. It does not claim native decoder or playlist prewarming. Latest intro/outro is applied at playback handoff; changing outro does not fabricate a cached playback item. Scope-bound/DRM/SABR/segmented/ISO items are not admitted to this direct-byte route.
- Exo named codec selection reorders only candidates already admitted for MIME/security/tunneling and decoder lane. Active named-codec changes preserve item/index/position but can rebuffer. Motion capability follows the existing actual renderer eligibility gate; unsupported PCM application is reported, not silently marked applied.
- Rebuffer timeout is an actual App-owned 15-second no-progress watcher after READY, separate from initial preparation timeout. Buffer/position progress resets its budget; pause, suppression, occurrence changes, cancellation and stale callbacks cannot fire against another request. The existing App timeout/error UI is used rather than inventing an internal Exo error.
- Local cloud JDK21 run: **35 runtime guard checks pass** against the exact timeout/cache sources with inert player/clock/cache boundaries; **508 staged Java sources parse**, not yet full typecheck. No Android runtime/dual-ABI APK pass is claimed. Remaining batch awaits CI.
- Bitmap subtitle file reading dispatches only the actually supported PGS/DVB readers. Screenshots use the real PixelCopy path and retain secure-output refusal; unavailable retained-frame extensions are not simulated.

- Source `24109e351380d971ce11420860f58b05e54a9321`: host Actions `52724657151` passed, including 35 runtime guards. Full build `52724657066` still running when the next audit was written; no APK claim.
- Historical live-rule audit: three pinned generations contain exactly the same 300 literal aliases. Current real policy passes 2711 local host checks using those names; no provider lookup, media download or Android route execution was performed.

## First full TV assembly success

Source `24109e351380d971ce11420860f58b05e54a9321`, Actions [52724657066](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52724657066): real `packageLeanbackDebug` and `assembleLeanbackDebug` completed successfully; independent javac of **210 actual media source files** also passed. Diagnostic artifact `18230257525` preserves logs/provenance, not the APK files. This is a full App compile/assembly milestone, **not signed APK delivery, Android launch, native playback or feature acceptance**.

The next packaging step retains the split ABI pair, validates embedded native ELF machine types and exact current bridge bytes, aligns and signs both with a shared ephemeral test certificate. The test application is `com.fongmi.android.tv.tv598test`, launcher label `FongMi-Xray 598 Test`, version `5.9.8-tv-test`; it does not replace the original TV/Mobile installation. Keys stay in the ephemeral runner and are not uploaded. Later test runs may need removal of only this separate test app because their certificate differs. Runtime acceptance remains pending.

- Source `3b07eff5573e597b7cf7aea1e0dd3e0c1de3f99f`, Actions `52725609632`: a second full assemble and 210-source independent typecheck passed. APK verification reached the signing-certificate receipt parser, which failed to recognize the human-readable digest label; the job correctly failed and published no APK pair. The next revision compares PEM certificates returned by successfully verified apksigner against the ephemeral keytool certificate, following the [official apksigner interface](https://developer.android.com/tools/apksigner). It does not weaken signature verification.
- Prepared API30 entry/JNI acceptance uses a network-isolated official x86_64 Google APIs image and the 34 exact helper definitions from pinned 593 `scripts/media-source/tv-emulator-test.py`. Only the separate test app is installed; both ABIs and current source APK digests are checked. Initial permission setup is explicitly ADB-pregranted and therefore not counted as first-install permission UX acceptance. The ordinary launcher, background/wake, settings and synthetic offline JNI save/clear journeys remain **not run** until a valid signed artifact is available.

### Current 598 backup host contracts

Against current `1c5436403aae74c8f5588f2056bd4edb7970600d` product sources, local JDK21 execution passes **24 backup-row ownership**, **603 typed preference restoration** and **50 concurrent rollback** checks. They use the existing 593 assertions with source/input loading adapted to current TV overlays, not a reapplication of old product projections. The unchanged `BackupFlow.java.in` fixture has SHA-256 `0b1ee48dff32277ffb8e18e5e3a11d7d8a2e6d108f7338b11c3207da1f453d27`.

The numeric suite exercises actual Gson, `TvRestorePreferences`, `Prefers`, backup parsing and 29 float / 33 integer / 2 long / 3 paired Boolean consumers. The rollback suite verifies the current ordinary writers and does not undo newer UI changes after a failed restore. Database/storage/widget providers remain synthetic doubles: this is **not Android Room, real file permission, complete source archive or device acceptance**. Earlier raw-593 backup runners could not link against the later projected API; their harness compilation failure was not treated as a current App build failure or a passing test.

### Signed dual-ABI test pair, pending Android acceptance

Source `1c5436403aae74c8f5588f2056bd4edb7970600d`, Actions [52726294292](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52726294292) passed full App assembly, 210-source independent typecheck, actual APK ABI/native-source inspection, signature verification and alignment. Artifact **18231885112**, 114686023 bytes, ZIP SHA-256 `c2d34ba082ef2b1b4bd2dfd205fbb91aa0b4a59e55bec75cfe56b40495503b94`, retains both signed APKs, their manifest and installation notes until 2027-01-13.

- arm64-v8a APK SHA-256: `727bd845846a033fbf93eb067bc3b945d98142323118c2307b662b348d57f8a2`.
- armeabi-v7a APK SHA-256: `89562bb9fe58641e87e7f71de7a24b89efe9260767bcdbf504f831c2c773e483`.
- Separate package: `com.fongmi.android.tv.tv598test`; version `5.9.8-tv-test`. Ephemeral test signer, not the production signing identity. This pair does not overwrite the original TV/Mobile app. A later independently signed run may require removing **only this test app**, never the original installation/data.
- No Release/Tag was created. Packaging is not launch or feature acceptance. `.ac/tv598-android.json` binds the next isolated API30 run to these exact bytes; Freestyle stays paused.

### First actual Android 11 observations

Driver `b3a08869e70837ccf020500f67557cba4649e5e1`, Actions [52727492055](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52727492055), tested the exact `1c543640` APKs on official API30 Google APIs x86_64 revision 16 with `libndk_translation`. **Both ABIs installed and passed** launcher focus/stability, two Back-return cycles, Home/background return, screen sleep/wake and settings/version entry. Both also rejected invalid Xray input and kept canceled drafts unsaved.

The run **failed overall** at `NOT_VISIBLE_RULE_FIELD_PANEL_EDITOR` for both ABIs while entering synthetic draft rules, before the offline JNI call. This is not JNI success or a diagnosed App failure. The reused journey requires hiding the software keyboard with hardware-keyboard input, but the new driver omitted that original setup; the next run restores and verifies it without changing the APK. Artifact `18231612307` preserves the partial receipt and environment. No physical-TV claim.

Previous harness-only stops remain separate: run `52727089800` rejected the unexpected but legitimate public `.idsig` sidecars; run `52727219398` could not read PID1's network namespace as an unprivileged user. Exact optional sidecars are now ignored under the pinned ZIP, and private-network identity is compared against the pre-launch job namespace plus a loopback-only check. Neither failure weakened APK verification or granted extra device privileges.

### First synthetic playback observations and driver correction

Driver `24b5df4f95ab7f4de1aea29313c7cd5b6d25a2da`, Actions `52728159689`, artifact `18231392088`, tested exact `1c543640` APKs. ARMv7 **passed MP4/HLS/DASH/MKV** with EXO selected: real loopback requests, MediaSession progression, changing screenshot bytes, pause/resume and exit. No physical sound, codec identity or hardware claim. Overall run failed. ARM64 did not pass the frame/progress criteria. Both MPV attempts stopped at engine selection, before MPV playback.

Inspection of saved screenshots shows External VIEW starts in a small preview, while the driver sampled the center of the whole screen. The navigation helper also tapped then pressed Center on an already focused engine row, potentially toggling back to EXO. The next driver explicitly witnesses full-screen video bounds, activates the engine row once and allows a bounded 12-second wait for fresh session progress. Five inert driver checks pass. This diagnoses test limitations, **not an automatic ARM64/MPV pass**; a real rerun is still required.

### Current scoped-source review

Inherited current HTTP/STRM/live admission tests passed 50 local host checks. An added custom-header regression then **failed** on the old cross-origin redirect denylist: arbitrary service-specific credentials were not stripped. The revised implementation retains same-origin headers and allows only ordinary media negotiation/range headers across origins. It passes **53 checks** (12 + 19 + 10 + 12) against real OkHttp objects with inert transport chains. No external media or credential was used. New APK compilation and Android validation remain pending. The decision/provenance is in `tv/history/scoped-source-review.json`.

### Android 9 authorization boundary

Actions `52728719282`, artifact `18231995479`, correctly stopped because the runner lacked `android-sdk-arm-dbt-license`; no terms were accepted or APK installed. The user subsequently authorized only this project's GitHub Actions temporary download/use for Android 9 comparison, explicitly excluding repository/APK/Release redistribution. Follow-up preparation may accept only the pinned official 2019-01-16 agreement for API28 Google APIs x86 revision12; changed/unrelated terms remain refused. This image supports translated ARMv7 only, not ARM64.

### Offline verifier reached, not yet working

Driver `b20b58db03f7f06ccf3a2fe698758a58a0cd773c`, run `52728719142`, artifact `18232307033`: both ABIs repeat installation/basic-entry passes and reach the actual offline verification button after the keyboard setup correction. Both return `OFFLINE_VERIFIER_UNAVAILABLE`; no valid draft/save/JNI success is claimed. The UI process remains alive. The historical crash formatter was still matching the original application ID, so absence of a printed tombstone was not evidence that the separate draft process did not crash. The next driver scopes that existing bounded formatter to `com.fongmi.android.tv.tv598test`, keeps raw logs private/in-memory, and reports only allowlisted native labels.

Android 9 follow-up is now wired to the user-approved exact-image preparation plus the same APK-identity-checked entry/JNI journey for **ARMv7 only**. Only the specific license prompt matching both official metadata and the fixed agreement digest may receive assent; all other prompts fail. The image stays in the temporary runner, and artifact uploads explicitly include only receipts/logs/test APK metadata, never the SDK image. This is preparation of a test, not a passing result.

### Rebuilt scoped-header fix and actual recovery logic

Source `d62d0dc996e68ac425b37ec1b72c04630b7dcc2b`, Actions `52729702665`: full assemble, independent 210-source typecheck and both APK signature/ABI/alignment gates pass again. Artifact `18232256281`, ZIP SHA-256 `f0860ab4da744a2d2c29aaa21f5d11db61117f67f939a24796af8d041eb7e185`, contains the new pair. ARM64 APK SHA-256 `529fbe2262956f740d0c787c04e09941a574149bebccc8b7c4f8e4c3e7af737e`; ARMv7 `a160265440a7be790d659e1003a516cae056e27a86847c5d5841edf56fb1c1dc`. Android markers now pin these bytes; previous runtime results remain tied to the older APK and are not relabeled as this version's acceptance.

The exact current `TvNetworkRecovery`, `NetworkObservation`, `ScreenWake` and `WarmResume` pass **276 scenarios / 2240 assertions** on local JDK21, using only the pinned 593 test assertions and inert framework callbacks. This checks bounded timing, stale-owner rejection, cold baseline, delayed service/permission/power/network samples and current-item foreground-loss authorization. It is not actual Android reconnection, Home/Spider integration or Hisense standby. `tv/history/recovery-review.json` records the source comparison and reason to retain the scoped implementation instead of adding back the older global singleton.

Android 9 authorized preparation stopped at `DBT_TERMS_CHANGED` in run `52730002042` before accepting the agreement. The next parser still requires the fixed published agreement digest and exact agreement identifier/framing; only ASCII whitespace rewrapping may differ from the SDK prompt. Eight synthetic parser checks accept formatting alone and reject changed words/date/punctuation/identifier, extra content and extra prompts. A changed legal text is never approved by this fallback. Outcome remains pending.

The fixed-source inventory workflow now runs only when its own script/workflow or explicit marker changes; ordinary host-test edits no longer rerun the same three-generation mechanical comparison unnecessarily.

### Phone transfer source review and host execution

Current `PhoneTransfer` / `PhonePage` and policy sources pass **673 assertions** locally with the pinned 593 `PhoneTransferWitness`, real upstream-matching NanoHTTPD 2.3.1 messages and fake sockets/sessions. Maven JAR size 51211, SHA-256 `de864c47818157141a24c9acb36df0c47d7bf15b7ff48c90610f3eb4e5df0e58`. No physical listener, handset, Android permission or QR scan is exercised. The old permanent action endpoint remains explicitly rejected for Xray fields; a fresh TV-opened short-lived QR is the retained input route. Provenance and rationale are in `tv/history/phone-review.json`.

## 雙 ABI EXO 播放及 MPV 待修

[Actions #52729702670](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52729702670) 使用 d62d0dc 測試驅動與 1c54364 成品：ARM64、ARMv7 的 EXO 設定各完成 MP4/HLS/DASH/MKV，實際請求、全螢幕變動畫面、播放時間、暫停/續播及退出均通過。選 MPV 後 MP4/MKV 雖有請求且 MediaSession 回報播放，畫面無變化；不算 MPV 通過。Artifact 18232790918，ZIP SHA-256 `5dcc6dc40066fe6c95207d88f93c83af34083952d8de8e69c5b01c5b31de33f3`。

Android 9 #52730982187 診斷確認 SDK 子程序將原條款的左右彎引號輸出成問號，未同意損失文字的提示。改為子程序明確採用 UTF-8 locale，條款全文比較不放寬；11 項離線匹配契約確認問號替代仍被拒絕。不是 SDK 映像或 Android 9 測試通過。

#52730982214 host CI 通過，包含手機傳送現碼 673 項、恢復邊界 276 情境/2240 斷言及其他現有套件；不等於真手機、真網路切換或海信實機驗收。

Android 9 #52731581700 已在 UTF-8 下比對完整條款並以正常 SDK 提示同意；映像下載後，舊測具的 SDK 收據字串仍不符，未啟動模擬器。新版驗證 SDK `package.xml` 中同一映像／同一條款且全文只有空白排版差異，再依 [官方 License.java](https://android.googlesource.com/platform/tools/base/+/mirror-goog-studio-master-dev/repository/src/main/java/com/android/repository/api/License.java) 規則比對 SDK 自行寫入的 SHA-1 收據；不自行寫收據、不改映像、不容許文字差異。16 項離線契約通過，Android9 尚待結果。

MPV 下一輪改為從正常設定頁選 Texture 作對照，與先前預設 Surface 分開記錄；不是預設輸出已修好，也不是整體播放驗收。來源檢查發現現有 `MpvTvSession` 首幀發布依賴 TextureView 回呼，但預設仍提供 Surface，正在用真正成品確認影響。

## 新成品原生橋接診斷，不替代實機

最新 d62d0dc 雙 ABI 成品在 #52730557363 再次通過安裝、冷啟動、返回、背景及喚醒；離線原生檢查仍是 ARM64 `SIGILL`／ARMv7 `SIGSEGV`，獨立工作程序崩潰、主畫面隔離存活。Artifact 18232604359，ZIP SHA-256 `951daf6a076989a1fa729f56a9279e03402c20f5cb378606968ab61d57976358`。

新增相同 bridge 源碼及 Go 1.27.5 的 x86_64／ARM 對照：只在獨立診斷工作流程多編 native x86_64，沒有改出貨包、降級 Go 或修改 runtime。測試小程式無網路權限，記錄 JNI 初始化、版本讀取、固定假節點離線檢查的階段；native x86 成功也不能代替 ARM 或海信通過。官方 [Go issue #83279](https://github.com/golang/go/issues/83279) 提供另一種轉譯啟動故障線索，但其訊號與本次不相同，未套用未合併補丁或認定同一成因。

Android 9 #52731975438 已完成本次授權下的官方 r12 下載、條款及 SDK 收據核對，模擬器已啟動；測具在 APK 安裝前因錯把 Google 映像的轉譯器寫死成 Intel 名稱而停止。已改用固定原測具的實際 API／主 ABI／ARM 宣告與轉譯器名稱守門，並保存觀測值，不修改官方映像。Artifact 18233805563，ZIP SHA-256 `a9337dffbbe676377e61f710804ce774c532e587c4cf6ee2b424b51b77711ced`。尚不算 Android9 安裝或功能通過。

最新 d62d0dc 成品在 #52730557388 雙 ABI EXO 四格式再次通過，MPV 預設 Surface 仍未通過變動畫面。Artifact 18233088334，ZIP SHA-256 `5e9e35724086096cdf63ad13dc842bdcf463b4e06ecfbfba7e5d3023d1268bf9`。

現碼外部播放回覆／重建／首頁轉交與被動刷新新增本地 host 117 項通過；測具以固定 593 原樣合成 fixture 執行本分支實際 Java 方法，不將舊產品源碼或舊通過數混入。CI 接續，Android 尚未驗證。

## 實際 MPV Texture 通過與輸出修正

同一 d62d0dc 成品在 [#52731975451](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52731975451) 經正常設定頁切 Texture，ARM64/ARMv7 各完成 MPV MP4/MKV 的真實請求、變動畫面、進度、暫停/續播及退出。Artifact 18232918364，SHA-256 `67b4c43317f399e69dc3350a52ca46b254d6b659bd8d1a68c01f0275c30c8600`。這和預設 Surface 失敗分開，不拿播放時鐘冒充出畫。

來源確認目前可重建 MPV 的首幀通知只來自 TextureView 更新。新修正讓 MPV 固定採此可證實輸出，設定頁顯示 Texture，點擊說明原因，不改寫 EXO 原本的 Surface/Texture 偏好。沒有降級元件或偽造首幀。16 項純政策檢查及來源接線檢查通過；新修正仍待整包及預設路徑重跑。

Android9 [#52732407808](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52732407808) 已真正安裝並驗證 ARMv7 的冷啟動、返回、背景、喚醒、設定和錯誤輸入拒絕；有效草稿的原生工作程序仍 `SIGABRT`，主程式存活，沒有保存/服務通過。Artifact 18232918110，SHA-256 `795e09cc6704fccb017bb77cc4931414a62c91c70f98141f86bc011f3e7b4600`。不含映像，不宣稱 API28 ARM64。

同源對照 [#52732242593](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52732242593)：原生 x86_64 完成 JNI 初始化、版本和假節點離線檢查；兩種 ARM 轉譯均只有初始化前標記，未返回 Java。Artifact 18233398777，SHA-256 `e74fb0c68d0a50cb6befc1ff0f45cccf37fbce5f4e5cf3b6275975cb5b845018`。此對照沒有 App UI、沒有網路權限，也沒有改出貨 APK 架構；尚不能認定特定 Go issue 就是本案原因。

Host #52732727765 通過現碼 117 項外部回覆/重建/首頁刷新檢查。另啟動正常設定保存及 QR 視窗的取消/背景/睡眠/三分鐘到期測試，不依賴原生 Core；未就緒會標未測，不用假手機傳輸、內部 token 讀取或移除安全視窗來湊通過。

輸出設定現碼新增 21 項 host 檢查通過（舊 16 項輸入所有權及新增 5 項能力／偏好回歸）。除 Texture 首幀修正外，移除設定頁對未支援 MPV 直接輸出／補幀的假可用入口。後端版本不變，編譯接續。原生對照另補只屬於無網路權限診斷小程式的崩潰原因，9 項合成日誌範圍檢查通過，不保留其他 App 原始日誌。

現碼搜尋／詳情所有權檢查：9 項原情境及新增 11 項目錄、來源、畫面列邊界在 host 通過；故意去掉搜尋世代或詳情世代的負對照確實失敗，證明不是沒有碰到舊回覆。保留上游新 Executor API，沒有換回舊 runner。正常遙控器雙站延遲回覆實測另在 #52734178475 執行，尚不將 host 數列為 Android 通過。

## 輸出能力修正後的雙 ABI 成品

4ff6fd91f37e591f70784db21bf48ede0912b050 在 [#52733991773](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52733991773) 再次整包編過、211 個實際媒體來源獨立型別檢查通過，雙 ABI 簽名／原生 ABI／16KiB 對齊檢查通過。Artifact **18234750275**，114686468 bytes，ZIP SHA-256 `0761bba1f707f74c45cc3f18dcd3fe6ef96989434580379fa16b5e0bc7483c8a`。

- ARM64 APK：`e9441deee17b119ea7063e773a0a49f96401a1af6b68087fe1d8f2f0b4cdf40e`。
- ARMv7 APK：`f9e23922acf2894e630acbbba7a3fb9dbf9f3e56da48490bccadc989062785a4`。
- 維持獨立測試包名稱／身份，不覆蓋原版；臨時測試簽名不是正式簽名。
- 新包接續 Android11 雙 ABI 的預設 EXO/MPV 實播，以及 Android9 官方 ARMv7 的相同合成播放對照。不把舊包的 Texture 成績直接貼到此包；API28 映像仍只暫存在本次授權的 CI，不上傳。

播放驅動現在先從一般設定頁讀取實際輸出模式，未指定 Texture 時不更改偏好；12 項無裝置契約確認此點。API28/30 共用實際裝置守門，8 項合成屬性契約通過。這些測具契約本身不算播放證據。

Host #52733991744 的新輸出設定測試在 runner 預設 JDK17 找不到上游 `Math.clamp`，屬測具環境不一致；本地 JDK21 21/21 與真 Android 整包均已通過。已將該步驟明確切至上游所需 JDK21，沒有為了測具降級或改寫上游 API。


## 正常設定與雙站搜尋首輪觀察

- #52733584996，d62 成品的 ARM64/ARMv7 均實際完成背景播放選項切換、強制關閉再開仍保存、恢復原值。這是設定保存通過，不是播放中切背景通過。
- 同輪 8 個 QR 子情境均未到「3 分鐘內」就緒畫面，全部標未完成。沒有讀配對網址、保留 QR 或停用安全視窗，也沒有假稱手機傳送通過。新測具補正常焦點按鈕的一次確認及固定文字分類；仍未就緒便維持未通過。
- #52734178475，d62 成品已經正常遙控器走過雙站同名卡片、舊詳情晚到不覆蓋新詳情、重開同站取得新內容。接續 B→C 搜尋時舊測具 25 秒的假服務等待先過期，整項不通過。只把合成服務上限調到 120 秒，產品 timeout 不動；仍要求晚到回覆確實送出及前後畫面所有權見證。新一輪改測 4ff 成品。
- #52733991808 再次同源診斷：原生 x86 完成離線檢查，ARM64 轉譯仍 SIGILL，ARMv7 仍 SIGSEGV。沒有可用的窄範圍 Abort message，不能推定新的原因。診斷 artifact 18234247982，ZIP SHA-256 `92794dba6570a38223677caac84321aa9bd3aa84d4258d56a9cfb37a4467d7dc`。
- #52734943402 已在明確 JDK21 下全套 host 通過，包含 21 項現碼輸出設定及 20 項現碼搜尋／詳情所有權；這不是 Android 或海信實測通過。


正常片庫到播放另設獨立 CI：從一般設定填入合成站源，經首頁「點播」、分類、卡片、詳情讓首集起播，再核對真實媒體請求、變動畫面、時間、暫停/續播及退出。EXO/MPV 與兩種 ABI 分開；每次僅清除已核對 APK 身份的獨立測試包資料。仍待結果，不把外部 VIEW 播放通過代替此路徑。


## 4ff 成品 Android9 預設播放全過

[#52734792866](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52734792866) 已完成 ARMv7 EXO MP4/HLS/DASH/MKV、MPV MP4/MKV 六項實播。均有生成測試圖樣的變動畫面、時間前進、暫停/續播、退出和實際請求。沒有替 MPV 手動切 Texture 才測；新成品自行採可用輸出。Artifact 18233663073，2535832 bytes，ZIP SHA-256 `0cb91dfb4d1471c5bbd253592a7faf46ecdcf62ec8b4e635a37c7e8f6eb7117c`。不含官方系統映像；不代表 ARM64/API28、Xray Core 或海信實機通過。

設定所有權補充：實際本分支預載/緩衝活動及回呼 36 項、翻譯服務初始/返回焦點 17 項、列改綁/移除/舊按鍵拒絕 18 項 host 通過。測試保留 598 的新解碼器 API 與新焦點列，只擴充 inert framework/儲存 facade，不拿掉產品方法或改歷史斷言。真儲存與 Android 焦點是另外的驗證，不能混稱已測。來源紀錄見 `tv/history/preference-owner-review.json`。


4ff 同一成品在 [#52734792721](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52734792721) 也完成 Android11 ARM64＋ARMv7：每種架構 EXO MP4/HLS/DASH/MKV、MPV MP4/MKV 全通過，12 項都有請求、出畫、變化、時間、暫停/續播與退出。Artifact 18235221896，ZIP SHA-256 `2c507bbf98601cb41fa12a841fb22ad88fa78b91be3fb72f46da49c526ad8e37`。這證實新包預設 MPV 路徑修正，不是沿用 d62 的手動 Texture 成績。正常片庫和直播另走真實介面，不冒充已被外部 VIEW 子項覆蓋。

新增獨立普通直播 CI：一般設定匯入本輪生成的雙台 M3U、首頁開直播，逐台確認自己的台名、媒體請求、變動畫面和進度，一次真正遙控器換台，再暫停/續播及退出。兩種引擎和兩種 ABI 分開，無公網來源或使用者設備。這只是開始驗收，沒有結果前不算通過。


V09 第二輪 #52735605347（4ff 成品）再次完成雙站卡片、詳情晚到拒絕及同站重開；搜尋段不再是 25 秒測具過期，但仍未見證舊 HTTP 連線確實送出回覆，故不能列搜尋晚到通過。改為兩個獨立普通遙控器旅程：詳情段完整返回首頁；搜尋段使用歷史已有的正常「搜尋紀錄 C」入口，先正常建立 C 紀錄，再測 B 舊回覆晚到，不改產品 timeout、任務取消或回覆檢查，仍要求真 body 及兩次畫面見證。失敗結果保留，artifact 18235021067，SHA-256 `bead4c57b637685dfb725b2c01b158e25dceef2943e661dee8307a38d2c9f21b`。

回看模板：目前 LiveParser／LiveApi／Catchup／EpgData 執行 27 項 host 情境通過，其中實際 loopback HTTP 回覆 200。保留三代路線中的自訂模板相容與不丟網址參數行為；日期仍用 598 完整日期實作。這不是回看串流、RTSP 或 Android 通過。


現碼一般清單與檔案 host 收口：Live/DoH 選單 29、收藏/歷史/搜尋紀錄 32、檔案列 10、導覽 24、模擬掛載/撤銷 33、MIME 篩選 23、本機網址空白/中文/百分號 34、分類標題所有權 17、篩選同值別名 25 項通過。使用當前真實 Java 類或方法，檔案皆為臨時合成資料；不等於 Android 權限、USB、實際 DNS/站源或播放通過。詳見 `tv/history/library-owner-review.json`。

QR 第二輪 #52735605306 仍未就緒，4ff 成品的背景選項保存則雙 ABI 再過。回執沒有已知錯誤文字，不能直接定性為 LAN 不可用；測具再補視窗 token 邊界，防止第一下已開對話框卻又按確認，誤觸新視窗的取消。五項 inert 驅動契約（含舊按鈕仍被 UI 列出的情境）通過；沒有修改產品或讀取配對內容。


## 普通片庫到首集實播通過

[#52735912975](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52735912975) 使用 4ff 成品，兩種 ABI 各以 EXO/MPV 從一般設定導入合成站源、首頁點播、分類/卡片、詳情走到首集，實際請求、出畫、時間、暫停/續播及退出全部通過。不是直接拉起播放 Activity，也未用內部端點替代人會使用的入口。Artifact 18235027525，ZIP SHA-256 `6e905a8121b3b79d5510863d9a05916e4060f209acc1f51c063cb2a39d8268a6`。代理、切集、收藏/歷史保存、真實外部站源與海信仍分開驗證。

另新增普通音軌選單驗收：在本輪生成的重名雙音軌 MKV 暫停後，從真正遙控器選單進入音軌列，要求不同序號可分辨、選第二列後重新打開確實仍選第二列。仍待 CI，不稱實際聲音或字幕切換通過。

## 普通搜尋慢回覆與直播階段證據（4ff 成品）

- Actions #52737013521，driver `9a83d1d978b86a393d232401fad208dca876ec23`：API30 ARM64 普通入口的同名卡片、延遲詳情、重開，以及以搜尋歷史行縮短操作的舊搜尋慢回覆均通過；後者仍要求伺服器真的交出舊 body 並於新結果前後各兩次畫面確認，沒有把取消或未交出資料冒稱延遲污染測試成功。空頁重試尚未測。artifact `18236355350`，ZIP SHA-256 `dcecc08be42b5e49ed4f595f223f7e9f77922e562dafe9c1db35b44e71942522`。
- Actions #52736635085：雙 ABI 的 EXO/MPV 四組均經普通 M3U 匯入和首頁直播，首台真請求、變動畫面及進度通過；四組換台均未通過，不能稱直播整體通過。artifact `18235577079`，ZIP SHA-256 `451cd144a1484c616fb4afeb029f1be0af01f62b66ce4e8d4fdee85196ad3f89`。
- 續輪僅修正測具：普通 TAB 先離開觸控模式，確認仍是同一全螢幕播放、沒有控制面板、焦點穩定且仍在原台，之後只送一次真正換台鍵。這是舊對照測具已有的正常焦點準備，不改 App、不以隱藏方法換台，也不降低第二台請求/標題/進度/畫面的門檻。7 個負面/正面 inert-driver 情境通過不是 Android 結果。

## 投放及前景服務所有權（host 層，非 Android）

當前 `TvRendererLifecycle` 完整類與 Base/Home/Renderer 接線在模擬 API24、33、37 的受控 JVM 環境分別 44/44、44/44、49/49 通過；畫面/權限晚到、失效廣播、最後畫面退出及有限次喚醒重試有檢查。當前 Cast/Renderer/Transport 的實際方法另通過 37/37：同網址新請求、晚到回覆、取消後重連和有界待處理集。這些是我方生命週期與命令所有權，投放本身仍是上游功能。

測具只更新新版局部 `connection` 退役寫法與前景 gate 的必要 doubles，沒有換回舊產品方法；基類 `setPlaybackIntent` 的控制續期是未涵蓋 facade，不能以這組結果代表完整基類/Android binder/DLNA 網路或播放。來源摘要及範圍見 `tv/history/renderer-owner-review.json`。

## 背景 OFF 正常旅程新測具（待 CI，非已通過）

`.ac/tv598-background-ui.json` 固定4ff成品：普通設定選背景關閉，合成180秒 MP4 經外部 VIEW 播放後按 Home，要求真正系統桌面、同項目暫停並停位，再由標準 App 圖示入口回原任務，核對同程序/Activity/task/媒體描述及原停位恢復後持續前進。這裡的「關閉背景」跟隨目前及593的暫停/返回契約，不誤要求 Activity 未銷毀時其服務一定消失。沒有 Xray、光碟、程序死亡、升級或海信實機結論。12項測具輸入/設定 inert 檢查通過只是防誤判，實機狀態待新的 CI。

## QR 第三輪仍未通過，不推測原因

Actions #52737730351、driver `7cf05d3d8d99422d453513f4f6035b2b9daf6bea`：兩種 ABI 背景設定保存都通過，但八個QR就緒判定仍失敗，已觀測按下後視窗token改變，未見固定就緒/錯誤文字。不能因此斷言只是缺LAN，也不能算QR顯示通過。artifact `18234854596`，SHA-256 `3e4503bda494a1d2bbc100ed7e148042323a245c8dfc7f17d79fb494062d7406`。續輪只加入固定文字、類名、資源ID及數量等結構觀測；不讀取或保存配對URL、QR圖、輸入內容或原UI tree，`FLAG_SECURE` 原樣保留。

背景返回首轮 #52739476778 在生成测试素材阶段超出40MiB预算而停止，尚未开始Android旅程，不计产品失败。续轮只生成此lane实际需要的180秒MP4，不再复制成未使用的HLS/DASH/MKV；保留40MiB预算。本地实际生成大小10,393,734 bytes通过；正常60秒多格式lane不变。

## 重名音軌首輪：EXO通過，MPV不能直接算失敗或通過

Actions #52738565039、driver `acaeade9a45e903c8b3dca2b5eaf96fe5d75882c`、4ff成品：兩種ABI的EXO均經正常選單看到兩個有編號的同名音軌，切第二軌後重開讀回選中、並完成續播退出。MPV兩組已通過重名標示門檻，但停在「預設第一軌應選中」的測具假設，尚未驗證切換；同一次安裝先前的EXO已選過第二軌，因此不能先斷言MPV故障。artifact `18237250026`，ZIP SHA-256 `d580dae1b8fa5a76f88c9d5869db261bc837f59b530cd92c4ac8a8ad96d635f2`。

續輪要求先讀出恰好一個真實選中行，記錄它，再選另一行並重開確認。沒有選中或多個選中仍失敗，不把缺資訊當通過；沒有修改產品。6個測具正負情境通過不等於MPV Android通過。

### 普通直播第二輪通過與節目表新入口

- Actions #52738847497，driver `8231a197`，APK 仍為 `4ff6fd91`：API30 雙 ABI × EXO/MPV 四組普通匯入、兩台播放、單次遙控切台、暫停/續播/退出全部通過。artifact `18235743187`，ZIP SHA-256 `d3d7e3341a538cd31bf0deb2cbdd0937f924e99a37434dec4a919cc7c0b7a2bd`。前輪 #52736635085 保留為歷史失敗，不是目前最終結果。
- 測具新增 `.github/workflows/tv598-guide-ui.yml`，仍使用同一 4ff 簽名成品，只測 EXO 的雙 ABI 普通節目表。純腳本負對照通過不算 Android 通過；新 lane 結果待回執。

### QR 第四輪根因（測具，不改產品）

Actions #52739930793（artifact `18235324371`，SHA-256 `932a17bb84166e99305ac217a7ae8b48ca41f7a071b74b82c2f0f52c885e2abd`）兩 ABI 的全部 QR 個案都觀測到一個固定「3 分鐘內」文字、圖像節點、正確標題與確認/取消按鈕。測具原先回傳 ElementTree 文字節點，葉節點布林值是假，因而把存在誤判缺失。已改為明確檢查 `is not None`，測具正反對照改用真 XML 葉節點；舊做法在同對照必定失敗。沒有移除安全視窗、擷取QR、讀取配對網址或改LAN限制。同一4ff成品的就緒/返回/後台/睡眠/到期結果仍待新CI。

### 背景 OFF 第二輪：EXO 通過、MPV 未收口

Actions #52740318083，artifact `18237720719`，SHA-256 `b9c96c773043e6e6495a6050e8b7abd57a7a85f41c0b7dde98862ee86aabe00f`。同一4ff成品雙ABI的EXO通過普通OFF設定、系統首頁離頁、原項暫停/停位、同程序/同Activity工作返回和進度前進。MPV兩組通過離頁/停位/同項返回門檻，但返回後兩秒沒有前進，不能稱通過。現加入最多12秒的逐次進度記錄，仍要求同一項和畫面，另增加恢復前進後的兩張變動畫面證據，分清重新建立渲染器延遲與真正卡住；不補按播放鍵，不改APK。第一輪測材過大尚未進Android，不作產品證據。

### A05 普通本機匯入／備份還原入口（待 CI）

新增 `tv598-storage-ui.yml`，同一4ff成品、API30 ARM64、全新隔離模擬器與測試 App。只使用自製兩站配置，實際從電視檔案選單匯入、Android 系統畫面授予/撤銷檔案權限、強停重開兩站讀回、正常備份/還原及錯誤備份失敗後再讀回。此 lane 不預先以 AppOps 開放所有檔案權限；基礎 runtime 權限仍屬安裝測試設定，不宣稱所有初次權限對話框均測過。

593 測具固定摘要並沿用原逐步/冷啟動/檔案身份/還原成功或失敗回執門檻；只適配本測試包名、名稱及全新配置的無 hint 設定文字欄位。26 項測具純模擬對照與預授權隔離檢查通過，不等於 Android A05 通過。未使用任何私人備份或正式應用資料。

## 重名音軌正常選單：雙ABI、兩播放器均通過

Actions [#52740447291](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52740447291)，driver `52877562`，仍為4ff成品。兩種ABI各以EXO從第1軌切第2軌，MPV讀到先前保存的第2軌後切回第1軌；四組均在真正音軌選單看見不同序號、重開確認選中，並續播退出。這補齊前輪測具對預設第一軌的錯誤假設，不是修好了MPV產品缺陷。Artifact `18237555992`，ZIP SHA-256 `687277a69cc3e58e9ad853b2f016152d0b6a634a9e2a4e82b367a9247f3c3822`。只確認介面與選擇回讀，沒有冒稱聲音實聽、字幕或海信已過。

## 節目表首輪失敗與新版日期測具適配

Actions #52741226620，artifact `18237576499`，SHA-256 `eaef9b790e548ac19f6444d5946d0ab0fe55f076bb0614de970ab54f52c00146`：兩ABI的普通匯入/首台實播通過，節目表兩次精確列比對失敗，原測具未保存失敗列，因此不替它推測實際畫面。來源確認598時間列會顯示完整日期的「今天／昨天」等標示，593合成素材原本只預期時分。續輪從同一合成XML的實際時間計算598完整標示，仍須兩列精確對應、唯一選中、所有權、重開與快取；新增跨日/跨年、錯誤時分、混合語言等21個inert檢查和有界診斷，不修改產品日期功能。Android結果待續輪。

### 背景OFF第三輪：MPV已過，32位EXO末段待查

Actions #52742058892（artifact `18237981481`，SHA-256 `e2dd33f3c7a906d089eb886b4b8013552fd43716623aa7cc2a9d41ffc13748f2`）同一4ff成品：ARM64的EXO及兩ABI的MPV共三組通過，含回原任務後時間前進及兩張持續變動畫面。MPV本輪約3.2秒觀測到續播進度，前輪2秒並不足以判斷壞掉。ARMv7 EXO已從原停位18667恢復到20413，後兩張圖也實際改變10946個取樣位元組，但最後媒體狀態／程序／任務共同門檻失敗，原測具未記錄哪一欄失敗，因此仍不算該組通過。續輪只先記錄所有末段欄位再作相同判定，不改產品、不按播放鍵補救、不降低門檻。

## A05普通本機來源、備份及正反還原通過

[#52742406768](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52742406768)，driver462f5aa，4ff成品，API30 ARM64：從一般檔案選擇器導入本輪合成來源，真實系統頁開啟／撤回所有檔案權限；兩個站的選擇各自冷啟讀回，正常產生備份、改站後還原讀回，故意壞備份顯示失敗後原還原狀態不受損。五階段及清理均通過。Artifact `18237207612`，SHA-256 `e65ba9a40ab255650d32de48bec47a0cf9a7e5dbc932f3690d578a6f0e5f58d1`。普通runtime權限由安裝預授，未把它混充首次權限操作；只管理檔案權限確實走系統UI。沒有讀取個人備份或使用Freestyle。

服務圖片隔離新修正另有29個實際類host斷言和3個負對照，見 `tv/history/artwork-owner-review.json`。這會產生新APK；上述4ff結果保持原始版本身份，不能自動算新包驗收。

## 普通節目表及QR關閉批量驗收通過（4ff成品）

- 節目表 [#52742935392](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52742935392)：API30兩ABI的EXO都由普通直播換兩台，各有真請求/變動畫面；進節目表後兩列標題及新版完整日期精確相符、恰好一列選中、連續兩次觀測一致。當日關閉重開及換到第二台後XML請求均保持一次，實際收到完整XML和對應台標回覆。artifact `18237963175`，SHA-256 `ce6452ec2245613725cc091cecea6adc539ef43a52d65f6b18a303c56daf1585`。未驗證跨日、回看、代理或台標像素呈現。
- QR [#52741776599](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52741776599)：兩ABI各四個普通入口個案通過，顯示固定就緒提示且確認鍵禁用，按返回／桌面／睡眠或等待超過三分鐘後視窗關閉；背景選項保存也通過。artifact `18237818459`，SHA-256 `48cc70674855905424a625161e206c7fa1af0c61dda9deba5d37cec6ccd5d3a3`。沒有讀取QR內容或配對網址，不把「視窗關閉」誇大為HTTP token撤銷、手機傳送或保存已過。

以上均是4ff來源成品；e5f74dc5圖片守衛修正的新成品仍須獨立編譯／回歸。

## e5圖片守衛成品編譯與本輪首頁回覆修正

Actions [#52744172351](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52744172351) 成功，產品提交 `e5f74dc5e52d02472d02e36e6141741235a5a39c`，雙ABI APK artifact `18239130249`（114693849 bytes），ZIP SHA-256 `df5414f454f0bac9a473b8e34f3e6634efb60302592f6524fa16c96328861023`。同提交host #52744172503也成功。只記新成品已編過，不挪用4ff的Android結果，更不是正式發版。

下一批首頁修正的host證據見 `tv/history/home-receipt-review.json`：24個恢復回覆情境及3個負對照、27個嚴格回覆／真本機HTTP檢查及HTTP失敗負對照、目前ViewModel方法的來源/配置與實際回覆檢查。測試明示哪些是真HTTP、哪些是框架/值/任務替身；本輪整包與Android斷網恢復仍待驗證。舊來源清理卡住仍是獨立缺口，沒有靠測試文字關閉。

## 背景OFF第四輪量測待查（不補報通過）

[#52743693426](https://github.com/rileyaaa/FingMi-Xray/actions/runs/52743693426)，4ff成品、driver0c72924，仍3/4通過。ARMv7 EXO失敗欄已明確保存：原項/程序/Activity任務及PLAYING狀態全部相同、畫面取樣改變8048 bytes，但MediaSession原始position由20828至21145，只多317ms，沒有達到既定500ms末段門檻。這可能涉及PlaybackState快照時間而非連續播放器時鐘，尚未核對前仍保留FAIL，不因畫面在動就直接抹去。artifact `18237059080`，ZIP SHA-256 `dd618b3bfcf73db0e111020039be11ba8c5e00d058326e6afa4a50be784ba030`。

首頁回覆修正bc65cbec的整包首輪 #52745683449 失敗，host #52745683668 全過。整包找出HomeActivity既有投放回覆方法與新增回覆方法同名，`null`呼叫無法決定是哪個。現將首頁配置方法獨立命名，另加真實方法配合原投放多載的編譯及10項配置回覆檢查；不把host過關寫成APK過關，也不改動投放功能。新整包結果待CI。

背景OFF測具已依[Android PlaybackState時間／速度契約](https://developer.android.com/reference/android/media/session/PlaybackState#getLastPositionUpdateTime())改讀快照原始位置、更新時刻和速度，配合同一裝置的開機經過時間估算當下進度，原始與估算值分開記錄。停位仍不得前進；返回仍必須同項／同程序／同任務，且有兩張真正持續變化的畫面。30項測具正反例通過，不等於Android通過；新輪尚未執行。

### 有界來源清理的執行緒測試

`test-loader-retirement.py` 執行目前 `TvLoaderRetirement` 與 TV 的 `SpiderLoader`，以真執行緒／鎖／latch測試卡住清理與另一來源獨立完成、32+4個上限與滿載不換來源、持有舊loader鎖時前景仍能立即關閉其准入，以及晚初始化不得交出舊結果且最終只清理一次。21項通過；去掉准入關閉或容量門檻的兩個反例必須失敗。BaseLoader接線另為來源檢查；不冒充整包或Android外掛驗證。現碼Java語法512檔通過但仍不替代整包型別檢查。第三方初始化仍沿用上游呼叫緒，不能由本測試推論整個App不會被任意外掛卡住。

首頁回覆方法修正後，8ad401f7的整包 #52746216758 已成功，host #52746216737 亦成功。雙ABI artifact `18238249378`，114696893 bytes，ZIP SHA-256 `399eb14d12a5fed042b83071ed2b949bfdbd05b749f3687e0b7cf584132a54b4`。背景OFF新輪使用這份新成品及時間快照修正測具，結果待CI；再下一批657e7623的來源清理隔離另待整包，不混淆兩份版本。

### 受保護STRM回看重寫的host邊界

新增 `test-protected-catchup.py`：目前Catchup、ProtectedCatchup與LiveApi方法驗證19項，確認未解析指標仍無普通來源請求、節目時間與模板不可被後續改動帶走、改站不攜帶原認證、無效或降級目標拒絕。另執行目前LiveActivity的真正安裝回呼22項，驗證等待、原請求key、過期來源/離頁拒絕和錯誤不直連。來源值、Pipe及播放器是替身，沒有啟動Core或媒體socket；兩個故意移除防護的對照被拒絕。普通回看27項及原本本機HTTP模板檢查保持通過。新整包與Android結果另記，不移植舊通過數。

來源清理隔離657e7623的雙ABI成品 #52746866427 成功，host #52746866591 成功。artifact `18239561365`，114705579 bytes，ZIP SHA-256 `a27b5477282c6e5877c541378cfad873c3d9291915cf34aa338415ed01d6401b`。此包尚不含下一批受保護STRM回看補回；後者仍以自己的整包／Android證據為準。

## 045 整包與下一批普通入口驗收

- 045061bc / #52747791273 雙ABI完整編譯、媒體型別檢查、簽名及成品檢查成功；host #52747791197 成功。APK artifact 18239766711，114706862 bytes，ZIP SHA-256 `77b24bd0eb9cb4b26e9c9dd1517f7224556e31d068b610b56489736ee7f9fc58`。這不是新改動的Android通過。
- 8ad背景第五輪 #52746985635：雙ABI EXO及ARMv7 MPV通過；ARM64 MPV為 `BACKGROUND_OFF_NOT_PAUSED`，未錄齊失敗快照，不能判定產品已壞或已過。證據 artifact 18239801808，ZIP SHA-256 `57c483d59efd42f52fa0eff2535153e771b02565fb2a3fa4762ad24d8aeafaa1`。
- 下一輪保留每次暫停快照，以「最後實際引擎位置」而非「PLAYING推算位置」判斷是否倒退；仍要求桌面停位、同一項目/程序/畫面返回、時鐘前進及後續兩張變動畫面。未把修測具視作Android通過。
- 新點播旅程沿用固定593普通詳情幾何與順倒序狀態機；暫停合成首集後，逐次普通遙控變更順播/倒播/清單順序，再明選第二集，要求新MKV請求及精確節目/集名，最後另測實播畫面/控制。測具19項僅惰性資料檢查；尚待045包的Android結果，不含自動連播/收藏/歷史。

## 特殊來源的解析前保護

- 新 Source gate：44項現碼分派檢查、移除前置閘和丟失第二層保護參數兩個負對照。解析器/URI/Result 邊界均為惰性測試，不算外部站點可播放。
- LiveApi 必須把當前票據的保護狀態傳給非STRM普通路徑；保護中的遠端STRM仍走原有held分支，不能透過普通fetch探測。當前受保護回看檢查增加到20項，UI callback仍22項，普通模板仍27項。
- 舊四列來源決策已記錄；不因此關閉 `source_admission` 的Android/原生路由與本機授權驗收缺口。新Source覆蓋只在TV物化輸入，Mobile/原始上游Source不改。

## V09 空頁重試新增驗收（待實跑）

新普通入口測具從設定導入單一合成站點，首頁搜尋A，切到具體站點並聚焦最後一張卡片。第二頁首次回空陣列、頁數-1後，必須保留首張卡片；再按一次下方向鍵，必須重新請求第二頁並看見新卡片。要求同一查詢/程序/畫面、固定三次頁面回覆順序，以及新請求確在按鍵之後。18項測具UI/本機HTTP自檢不算Android通過；本輪使用045成品，未測Core或真實站點。

## eaa 整包與首頁實際回覆驗收啟動

- eaae9e5b 雙ABI整包 #52748978581 及 host #52748978400 成功。APK artifact 18240646177，114707082 bytes；ZIP SHA-256 `72067c11ba6e4b81d764b29d39917310fe6601a8f2b626ec50e84a64b8c493ac`。尚未把045或4ff的Android結果挪到此新包。
- 新增實際首頁待機喚醒旅程：合成HTTP先失敗一次再成功，要求重試並更新可見卡片；下一輪連續三次失敗，要求保留原卡片且不無限重試；再一次喚醒成功更新，同一程序/畫面。睡眠期間不得發送新首頁請求。
- 21項測具惰性UI/真本機HTTP自檢通過，不算Android；不涵蓋真WiFi替換、DNS/DoH連線、外掛執行或海信待機。實際CI尚待結果。

## 045 背景關閉與空頁重試實跑結果；未過項不抹去

- 背景第六輪 #52748565511：雙ABI EXO/MPV四組全過。每組普通設定讀回OFF、離頁後paused且位置不動、同一項目/程序/畫面回來後繼續前進，並有後續兩張變動畫面。證據18240202052，ZIP SHA-256 `2e02a8cf03ab2a603bc1a3e81c326408cdefebce9c2c11e8b33c34785bce3ea1`，已下載核對。未含程序死亡/原生Core/海信。
- V09空頁重試 #52749324450：045 ARM64普通入口通過，實際收到page1、page2空回覆、手動再按下後page2新卡片；同一搜尋/站點/窗口，未用產品內測試入口。證據18239693443，ZIP SHA-256 `4ba37afa7849fedbc12344c9919cea3191f9620edb5cb3b8072aeecef3bc1d07`，已下載核對。
- 選集首輪 #52748565567：四組均未通過詳情焦點辨認，並非四組播放壞掉的證據；保留失敗，不算選集通過。證據18239922697，SHA-256 `9d696ba1f34abb9441245c3151fa95370b57c3831edb003c21142295442b9015`。下輪不以TAB移走已存在的已知焦點，並保存實際焦點觀測。
- eaa首頁首輪 #52749606360：兩秒睡眠後未觀測到預期回覆數，未通過；證據18238814755，SHA-256 `4cd63b6238e4ad345158be060eab48b9dc7575a6c6979bebcd324bd6e6ab308a`。產品的接收器只在前景存活，短暫離頁不能憑空當成已收見螢幕喚醒；下一輪明確等待92秒，驗證既有90秒長時間背景返回路徑，並記錄失敗時的回覆/系統電源與預設網路觀測。這不會把短待機測試改稱通過。

## 另補可辨識的舊自訂行為（主機檢查）

固定593測具直接讀目前TV覆蓋後的Java方法，沒有還原舊產品投影。新增331項：語音搜尋輸入31、字幕分頁44、媒體瀏覽/節目表191、投放綁定/啟動/狀態65。只適配已改動的API邊界，例如新版Response、前景啟動檢查和基底播放意圖；不刪原斷言。HTTP解碼/Android/語音/音量/UPnP仍是惰性邊界，不是實機測試。另50項用目前PlaybackLog方法確認網址遮蔽及技術欄位允許清單。詳細來源雜湊、保留理由及未測項見expanded-feature-review.json；CI待本提交執行。

## 34份自動合併核對與另90項目前源碼檢查

34份無文字衝突但上游有改動的輸入已逐份看過完整舊TV投影→目前差異，結果與雜湊落在 `tv/history/nonconflict-review.json`；檢查器只確認紀錄新鮮度，不算34項功能測試。沒有為搬舊功能調低組件。

#52750994259 已通過上一輪331＋50項新增主機檢查。下一批本機另過：分集身份/回覆/預載交接/展開恢復48、無名台收藏14＋實際SQLite4、瀏覽器選檔/另存回覆24。使用目前產品方法，僅適配新的資料模型API；舊投影不會再蓋上目前產品。Room、URI解析、播放裝置、語音與WebView不在此層，沒有聲稱實機通過。

## 最新首頁長待機與補充host驗收

- 成品 `eaae9e5bdc8e12f41ab0ff66ca1357f12f3879dd`，測具 `c9d9bef05e50b082972ed496f8e50fcbd9ed0502`。API30 ARM64普通92秒睡眠/喚醒三輪，#52750536834：503→200更新推薦、503×3有界失敗保留原卡、下一輪200恢復；同進程/視窗，睡眠時無首頁請求，失敗後7秒無無限重試。
- 證據包 `18240104440` SHA-256 `1ad928a1c30ce2bdf259717f827944dfd0c4ff0cf607c5f792af1845a882df46` 已下載核對；實際APK SHA-256 `d61b2a0c081366872764844f5e7ea6608b407bbdb34a46da983ce15cf2649fd7`。不涵蓋短待機、WiFi/DNS替換、原生Spider或海信。
- 首次2秒睡眠 #52749606360 未觀察到預期請求，保留為未通過，沒有抹成成功。現在明確驗的是既有長後台門檻，不新增產品測試捷徑。
- #52751686489 完成全部471項補充host檢查，以及34個自動合併來源指紋核對；不是471個Android操作或完整三代驗收。

## 普通分集順序與選集四組通過

- 成品 `045061bc1f835a8ee237a3349113e3bd47841a51`、測具 `c9d9bef05e50b082972ed496f8e50fcbd9ed0502`，#52750536707：API30 ARMv7/ARM64 × EXO/MPV全部通過普通方向/倒序/選第二集、新請求與播放驗證。
- 證據包 `18242076834` SHA-256 `60578661fa08de61e61440c0b27ecf5f3e83eae4d41355c7a9d4dc74927c75f3` 已下載核對。四組分別觀察進度10741→13736、12023→14940、11948→13811、11856→14940毫秒，且皆有第二集新MKV請求與變動畫面。
- 不涵蓋自動連播/預載、同ID父列展開、代理或海信。壁紙另準備普通設定入口的GIF→壞檔保留動畫→靜態圖片替換驗收，尚未把測具準備算作通過。

### 壁紙首次普通介面測試（未通過）

`eaa`成品／`fd602`測具在 #52753475311 完成普通設定確認與合成GIF下載後，第一組畫面證據不符合原本的顏色/時序要求，報 `A06_WALL_FRAME_PAIR_UNWITNESSED`，沒有任何壁紙階段算通過。產物18242113300，SHA256 `31e4a18358560e327ad5f4c7737519ee7c31fb622b2461a088035b802c99d47f` 已校驗。接續只補上合成像素分類/採樣時刻診斷，不放寬原驗收條件，不先判定是產品故障。105項來源/壁紙host則已在 #52753475122 通過，不能替代畫面測試。

## 壁紙測具診斷，未倒填通過

第二輪 #52754283120 是攝影限時邊界問題；第三輪 #52755020964 有四個同首頁畫面但舊顏色分類全無匹配。第四輪 #52755767658 保留了四張純自製壁紙的實際首頁圖，ZIP摘要已本地核對，實際圖片可見GIF變動，舊取樣點卻穿過新版首頁按鈕。現在只把取樣點移到同四個色塊的無遮擋區域，色差、每區6/9點、四區同時匹配、同畫面身份和時間規則全不改；反例檢查通過。仍需第五輪完整驗證GIF→壞圖片保留→正常靜態替換，前四次失敗不改成成功。

## 新增字幕實測發現，未當成已收口

eaa成品 #52754521559：ARMv7 EXO通過普通重名字幕選擇、開關及原位恢復，字幕區域10902個位元組變動、其他比較區域不變，恢復後字幕區域完全一致。兩個MPV ABI都能切換並讀回選中的字幕列，但實際畫面沒有字幕，開關像素差為零，故失敗。ARM64 EXO停在測具重開字幕選單，不推論成字幕渲染失敗。

檢查目前可重建libass確實未啟用系統字體提供者，而預設字幕只給通用sans-serif與空目錄。現在補上固定系統字體目錄內可讀字體及真實family名稱，明確自選字體不改；不另下載或分發系統字體、不降級依賴。15項現碼合成字體metadata檢查通過，仍待新APK與真正字幕畫面驗證。官方說明：[MPV字體提供者](https://mpv.io/manual/stable/#options-sub-ass-font-provider)。測具也改由當前可見的普通字幕按鈕操作，避免依舊按鈕排序猜焦點；沒有私有測試入口。
