# Freestyle 上的 Android 11 模擬器｜FingMi TV 5.9.3 測試指南

更新：2026-12-15。適用於已授權的 Linux 測試環境。5.6.3 僅用於對照舊版啟動行為。

**接手時先確認 VM 狀態、可用額度和本輪 APK。** 機器正在啟動時不要再送一次啟動請求，暫停時不要寫檔。結束時，以控制面連續兩次讀到 `paused` 且累計秒數相同為準。

## 常見現象與處置

| 現象 | 已看到的原因或限制 | 下一步 |
|---|---|---|
| 啟動請求 25 秒逾時 | 曾繼續處於 `starting`，約兩分多鐘才變成 `running` | 只查狀態，別重送啟動、別重建機器。時間照樣算進本輪上限。 |
| 暫停後讀到舊檔，想寫一個檔確認 | 暫停時讀的是已保存的檔案系統；寫入、建目錄、移除都可能喚醒 | 先核本輪識別與完成標記；不確定就記「未確認」。不要用寫檔、執行命令或連服務測是否睡著。 |
| SDK 明明存在，普通帳號卻說找不到 | 原始 SDK 所在的上層目錄只允許擁有者進入；即使個別檔可讀，也可能無法穿越上層 | 不改原目錄權限，不用 root 跑 App。用已驗過的唯讀 SDK 副本，AVD 和可寫映像每輪另建。 |
| ARM APK 裝得上、首頁也正常，開始呼叫 JNI 才崩潰 | 模擬器是 x86_64；ARM 要經過翻譯。兩種 ARM 在首次 JNI 呼叫發生不同訊號 | 先跑同版本 x86_64 對照，分開記錄安裝、首頁、首次 JNI 和播放。原生 ARM 仍需實機。 |
| 點過畫面後，遙控器第一下像是失靈 | 觀測版曾只把觸控模式切回方向鍵導覽，App 沒收到第一鍵 | 第一鍵後先查焦點和模式。確認沒執行動作才補一鍵，不能把所有操作改成連按兩次。 |
| 輸入來源後沒有內容 | 提示文字、輸入框有字、對話框關閉都不代表已套用 | 核對真正輸入值，再把焦點移到「確定／套用」並確認。回到列表後還要核對實際資料與播放。 |

## 1. 先算預算，再啟動

### 額度要看哪裡

- 在 Freestyle Dashboard 查看當月可用資源。`totalRunSeconds` 是單台 VM 的累計執行秒數，不能代替全帳戶本月用量。
- 啟動前核對 CPU、記憶體、儲存及流量的剩餘額度，先扣掉專案預留量；餘額不足就縮短或取消本輪。暫停後仍有儲存用量。參見[官方計費說明](https://www.freestyle.sh/pricing.md)。
- 以兩次穩定暫停的累計秒數相減。vCPU·h＝秒差 × vCPU 數 ÷ 3,600；記憶體 GiB·h＝秒差 × 記憶體 GiB 數 ÷ 3,600。例：4 vCPU／8 GiB 的 VM 執行半小時，約耗 2 vCPU·h、4 GiB·h 記憶體。這是估算，不是帳單。

### 啟停順序

1. 先確認目標 VM 和使用權。如果狀態是 `running`，核對是否有別的作業和剩餘時限；`starting` 時只輪詢。狀態不明或找不到目標時先停，不要自動建第二台。
2. 從 `paused` 讀取累計秒數 **T**。依核准預算選本輪秒數 **B**，另留收尾時間。例如 B＝900 秒、預留 180 秒，啟動與測試最多用 720 秒。這些是範例，不是平台預設。
3. 設 **`maxRunSeconds = B`**、**`maxRunTotalSeconds = T + B`**。這兩項分別限制單次和累計運行。若既有更嚴限制未獲准調高，先沿用。回讀仍為 `paused`、兩值正確，才送出一次啟動。勿用會刪除 VM 的 TTL 代替暫停上限。
4. 收到逾時先查狀態，間隔數秒再查，設定截止時間；到 `running` 再核兩個上限和剩餘秒數。開機、傳檔、建置都會耗時。剩餘時間不足就收尾，不在運行中臨時加碼。
5. 正常和異常結束都要收尾。只停止本輪啟動的程序與模擬器，核對當輪結果後主動暫停。**一次暫停，兩次讀回**，不要連按兩次。回應逾時先查實際狀態；無法確認時記「暫停未確認」。

參考：[Freestyle VM 生命週期與時間上限](https://www.freestyle.sh/docs/vms/lifecycle.md) · [暫停期間的檔案讀寫](https://www.freestyle.sh/docs/vms/files.md)。閒置暫停可能被後續流量喚醒，不能只靠閒置計時。

## 2. 固定哪些檔，哪些必須每輪重建

| 層次 | 這次驗過的配置 | 使用方式 |
|---|---|---|
| VM | Ubuntu、KVM | 使用一般帳號，先確認能使用 KVM；不能就中止，不默默退成軟體模擬。 |
| 模擬器 | Android 11／API 30、Google APIs **x86_64** r16、`libndk_translation`；Emulator build 16970787、Platform Tools 37.0.3 | 這不是 Android TV 系統映像。用 TV APK 不會讓普通映像自動具備電視硬體或完整 Leanback 行為。 |
| 虛擬裝置 | 2 核、2,048 MiB、1080 × 1920、420 dpi | 這是本輪重現條件，不是實體電視解析度。需要橫向或其他密度，另外標記結果。 |
| 建置工具 | JetBrains JBRSDK 21.0.11+10-1163.125-nomod、Gradle 9.7.1、AGP 9.5.3 | 使用專案鎖定版本和已核對的本地快取，不臨時改最新版。 |
| 編譯 SDK | compile SDK 37（`platforms/android-37.0` revision 2）、Build Tools 37.0.0、NDK 30.0.16248370 | 編譯用 37 與運行用 Android 11／30 是兩件事。不要拿 runtime SDK 取代 build SDK。 |

**可持久保留：** 經官方來源、大小及 SHA-256 核對的工具、映像和清單。先建暫存副本，全部相符後再切換到固定位置。若原 SDK 位於只有擁有者能進入的目錄（例如 `0700`），保留原權限，另提供專屬測試群組唯讀副本。可用目錄及可執行檔 `0550`、一般檔 `0440`。曾用 408 份原廠檔案核對跨暫停重用；首次整理約 90 秒，後續中繼資料快查不到一秒。這不是 AVD 的開機時間，也不等於重新計算每一個雜湊。來源、大小、權限或版本有變要重新完整驗證。

**每輪另建：** 專用的臨時 HOME、AVD、userdata、臨時系統映像目錄和結果目錄。由核准的原廠模板重建工作副本，不保留登入狀態、App 資料、播放來源或舊 AVD。不將可寫目錄連回原廠唯讀副本或個人家目錄。

離線合成測試可用獨立網路環境（`PrivateNetwork=yes`）和 `NoNewPrivileges=yes`。模擬器、ADB 及本地測試服務要在同一隔離環境內互通。這個模式不能證明外部來源可連；真實來源另依核准條件測試，不要為求通過直接解除隔離。

## 3. 檢查與啟動範例

以下為 Linux／Bash 範例，不會替你啟動雲端機器或建立 AVD。先在隔離環境準備本輪目錄和 AVD，讓 `ANDROID_HOME` 指向核准的唯讀 SDK，`ANDROID_AVD_HOME` 和 `HOME` 指向本輪專用位置。

### A. 先確認工具和 AVD

```bash
set -eu
: "${ANDROID_HOME:?請指定唯讀 SDK}"
: "${ANDROID_AVD_HOME:?請指定本輪 AVD 目錄}"
EMU="$ANDROID_HOME/emulator/emulator"
ADB="$ANDROID_HOME/platform-tools/adb"
test -x "$EMU" && test -x "$ADB" || exit 1
test -r /dev/kvm && test -w /dev/kvm || exit 1
"$EMU" -accel-check
"$EMU" -list-avds
"$ADB" version
```

原始系統映像相對路徑為 `system-images/android-30/google_apis/x86_64/`。啟動的 `-sysdir` 應指向本輪臨時系統映像目錄。以下只示意參數組合，由同一個啟動器管理；若已啟動，不要再開第二個：

```text
emulator -avd <本輪AVD名稱> -sysdir <本輪臨時映像目錄>
         -no-snapshot -no-window -no-audio -no-boot-anim
         -gpu swiftshader -accel on
```

`-no-snapshot` 禁止 Quick Boot 讀寫快照，**不會自動清掉原有 userdata**。乾淨測試要用新工作目錄。另注意 `-no-audio` 不能證明實體喇叭出聲；SwiftShader 也不能替代電視硬體解碼。

### B. 先確定 Android 真正可用

先在同一隔離環境透過 `"$ADB" devices -l` 確認本輪模擬器，在本機設定 `SERIAL`，不要把清單貼上來。以下檢查限定 Android 模擬器。剩餘預算若不足就縮短等待或停止。

```bash
set -eu
ADB="${ANDROID_HOME:?}/platform-tools/adb"
: "${SERIAL:?請指定本輪模擬器序號}"
[[ "$SERIAL" =~ ^emulator-[0-9]+$ ]] || exit 1
a() { timeout 8s "$ADB" -s "$SERIAL" "$@"; }
deadline=$((SECONDS + 120))
ready=0
while (( SECONDS < deadline )); do
  if [[ "$(a get-state 2>/dev/null || true)" == device ]] &&
     [[ "$(a shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" == 1 ]] &&
     a shell pm path android 2>/dev/null | grep -q '^package:'; then
    ready=1
    break
  fi
  sleep 3
done
(( ready == 1 )) || { echo 'ANDROID_NOT_READY'; exit 1; }
a shell getprop ro.build.version.sdk
a shell getprop ro.product.cpu.abilist
a shell getprop ro.dalvik.vm.native.bridge
```

120 秒是輪詢範例，外層仍須管控整輪截止時間。只見到 `device` 或開機動畫結束，還不能證明 App 可操作。接著檢查前景 Activity、焦點和程序穩定性。

### C. 確認安裝身分和操作結果

1. 在受控環境核對 APK 的來源版本、檔案 SHA-256 與 ABI，區分原包、未修改測試包、觀測包和獨立 JNI 樣本。可用 `sha256sum -- "$APK"` 在本機核對。不把測試 APK、簽章材料或個人來源放進公開 artifact。
2. 用同一個 `-s "$SERIAL"` 指定本輪裝置。只有在核准的乾淨 AVD 安裝該檔。安裝後核套件 `com.fongmi.android.tv`、versionCode、primaryCpuAbi；看的是實裝結果，不只看 APK 檔名。
3. 啟動後依序確認「首頁在前景 → 可取得焦點 → 選項有改變 → 播放器真的換片／換台」。以下只保留必要資訊，不貼完整 dumpsys 或 logcat：

```bash
# 接續 B 的 a()，同一個 shell、同一台測試模擬器。
PKG=com.fongmi.android.tv
a shell dumpsys package "$PKG" | grep -E 'versionCode=|primaryCpuAbi='
a shell pidof "$PKG"
a shell dumpsys window windows | awk -v pkg="$PKG" '/mCurrentFocus/ && index($0,pkg) {found=1} END {print found ? "APP_FOCUS_SEEN" : "FOCUS_UNCONFIRMED"}'
```

4. 以遙控器操作時，每次只送一個方向鍵，確認焦點後才按確認鍵。若剛用過觸控，先判斷第一鍵是否只切回導覽模式。來源對話框要辨別 hint 和真正的輸入值；檢查正向按鈕是否收到確認，接著看列表和實際播放是否改變。
5. 判定切片或換台至少要看到新內容識別與播放器持續前進。畫面選中色、預取請求、單一 HTTP 成功或顯示「播放中」字樣，不足以單獨判定成功。觀測包定位到原因後，改用未修改包重跑同一步驟。

參考：[Android Emulator 命令列](https://developer.android.com/studio/run/emulator-commandline) · [ADB 裝置選擇及命令](https://developer.android.com/tools/adb)。

## 4. 實測範圍與限制

### 通過

- **5.6.3 舊版對照**：官方 `v5.6.3-xray.2` ARM64 APK（versionCode 563002）在 Android 11 x86_64 上可安裝，首頁在前景。當次 `Leanback=0`，只證明一般啟動。
- **5.9.3 測試樣本**：ARM64／ARMv7 安裝與首頁、合成直播首台有成功紀錄。合成來源選單與播放也有可重現案例。這些結果僅適用於該輪樣本。
- **獨立 x86_64 對照**：同版核心 26.11.9 的首次 JNI 呼叫 3/3 成功。獨立 Binder 服務的檢查、舊持有者、停止、重啟、解除綁定與同一 HandlerThread 身分在程式內檢查通過。
- **遙控器觀測包**：第一鍵曾只切換 `TOUCH → NAVIGATION`，第二鍵才送到 App，隨後取到另一片並播放。不應據此寫死按鍵次數或等待時間。

### 未通過

- 透過 ARM 翻譯層首次呼叫 JNI 時，ARM64 三次出現 `SIGILL`，ARMv7 三次出現 `SIGSEGV`。可安裝、能看首頁或能播合成首台，都不能抵銷這個失敗。先保留版本、ABI 與失敗階段，別把它寫成「原生 ARM 必崩」或「核心已完全沒問題」。

### 尚不能下結論

- 獨立 JNI／Binder 樣本不代表完整 TV App；程式內的執行緒檢查也不能代替另一路外部觀察。
- 合成來源、經授權的外部來源、觀測包與未修改包要分開記。未取得未修改包相同操作的證據前，不把觀測結果算入正式驗收。
- 原生 ARM 裝置、電視實際待機與喚醒、網路恢復、硬解及出聲仍要逐項驗證。不能據此推論所有點播、直播或分享來源都已通過。

## 5. 如何更新這份文件

每次更換工具、映像、ABI 或測試方法，或找到新的可重現問題時，更新本檔日期及對應段落。先核對原始測試紀錄；將未修改包與觀測包分開寫，保留失敗條件和適用範圍。後續修復應在相同條件重測，再把結論移到「通過」。

```text
版本與範圍：可公開的來源版本、Android API、ABI、是否翻譯、包型
通過：操作 → 可觀察結果
未通過：第一次失敗的階段、錯誤代碼、重現次數
未測：還缺哪種包、來源類型或實體裝置
下次檢查：最能縮小問題範圍的一個步驟
```

公開前逐行檢查。只保留可重現的技術條件和去識別結果，不附帳戶用量、機器或裝置識別碼、網路位址、私人目錄、登入資料、測試來源、簽章、原始日誌或未遮蔽的畫面。暫停確認和用量留在本地維運紀錄。
