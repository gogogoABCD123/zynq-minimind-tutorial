# Zynq-7020 × MiniMind2-Small
## FPGA 實板設計與操作手冊   /   v1.0
這份教學從一個可重現的問題開始：輸入「你好」，如何證明 FPGA 真的做了運算，而且 ARM 讀回的結果正確？我們從 Python 送出 token，追蹤一次矩陣向量乘法，再用板上完成次數與 Hugging Face 的逐項比對驗收。
```diagram
Apple Silicon/Python 分詞 > Cortex-A9/裸機推論 > FPGA/FP32 矩陣向量乘法
板上 DDR/輸出 token > JTAG/讀回信箱 > Hugging Face/逐項比對
```
## 實測摘要   /   同一塊 XC7Z020，同一組 token
|路徑|單次主機計時|核對結果|
|---|---|---|
|ARM CPU|245.49 s|9 個 token 相符|
|ARM + FPGA|77.84 s|9 個相符，1,881 次完成|
|時間比|3.15 倍|含 JTAG 控制與輪詢|
回覆原文：你好！有什么我可以帮助你的吗？  這是模型生成結果，並非預先存入板上的回答。SD 開機檔已建立，斷電後從實卡自行啟動仍待測試。
## 閱讀路線
02–04   晶片容量與板級設定、AXI 方塊圖、Transformer 運算分工。
05–07   HLS 電路原始碼、Verilog 模組與暫存器、ARM 韌體與 DDR 配置。
08–10   Mac 工具與權重、Vivado 實作、JTAG 配置與 Python 提問。
11–13   SD 開機、驗證數據、故障定位與原始碼索引。
https://github.com/gogogoABCD123/zynq-minimind-tutorial
# 晶片規格與板級條件
## XC7Z020   /   處理系統 PS 與可程式邏輯 PL
|項目|晶片資源|本設計用法|
|---|---|---|
|CPU|雙核 ARM Cortex-A9|ARMv7-A，使用 CPU0|
|快取|每核 I/D 各 32 KiB|I 開、D 關，MMU 關|
|共享記憶體|512 KiB L2、256 KiB OCM|模型置於外部 DDR|
|邏輯容量|約 85K logic cells|不可直接換算成 LUT 用量|
|6 輸入 LUT|53,200|5,658，10.64%|
|暫存器 FF|106,400|5,898，5.54%|
|DSP48E1|220|5，2.27%|
|Block RAM|140 × 36 Kb|3.5 個 Tile，2.50%|
|PS 互連|兩個主 GP、四個從 HP|控制 GP0，資料 HP0|
## 哪些是板子決定的？
Vivado 目標 xc7z020clg484-2。參考 HELLOFPGA V2.0 電路圖標示 XC7Z020-2CLG484I，CLG484 為 484 球封裝，-2 為速度等級，I 為工業溫度等級。JTAG 讀出的 0x23727093 可辨識晶片系列與型號，不能證實實裝封裝、速度等級或 PCB 版本。
參考 DDR 為一顆 MT41K256M16TW-107:P，256M × 16 bit 換算 512 MiB。專案使用 Vivado 的 MT41K256M16 RE-125 設定檔、16-bit 匯流排、400 MHz。此設定已通過本板推論，並未逐位元驗證全部容量或溫度範圍。
## 時脈、電源與接線
PS 晶振設定 33.333333 MHz，PL 使用 PS 產生的 FCLK0 100 MHz。DDR 雙倍資料率下理論峰值為 400M × 2 × 2 bytes = 1.6 GB/s，實際頻寬受仲裁與突發存取影響。板上獨立 PL 50 MHz 時脈未接入本核心。
接線前核對板型、MIO Bank 電壓與 JTAG 腳位。斷電時依接頭標示對準 VREF、GND、TCK、TMS、TDI、TDO。VREF 作為電位參考，供電依板廠規格。原理圖與開發板正面標記優先於照片推測。
# 系統方塊圖與訊號路徑
## 讀圖方式   /   每列是一條獨立的訊號路徑
```diagram
Mac 主機/OpenOCD > Digilent/JTAG > PS 與 PL/下載及除錯
PS 主介面/M_AXI_GP0 > control/SmartConnect > mv 從介面/s_axi_bus
mv 主介面/m_axi_ram > data/SmartConnect > PS S_AXI_HP0/DDR 控制器
PS FCLK_CLK0/100 MHz > 同一時脈域/GP0、HP0 > mv 與互連/ap_clk、aclk
PS FCLK_RESET0_N/低有效 > proc_sys_reset/同步解除重置 > mv 與互連/aresetn
```
## 控制與資料為何分兩路？
CPU 先在 DDR 準備向量與權重，經 GP0 送入五個參數和啟動命令。控制匯流排只需要少量暫存器寫入。mv 再以 AXI 主端身分，經 HP0 自行讀取大量矩陣資料並寫回向量。CPU 輪詢完成位元，不必逐字搬運整個矩陣。
在 board/system.tcl 中，wire 建立時脈與重置信號，bus 連接整組 AXI 介面。control 與 data 各建立一個 SmartConnect。assign_bd_address 固定控制基址，其他記憶體區段由 Vivado 分配；改版後應在 Address Editor 複核。
## 電路配置範圍
DDR 與 FIXED_IO 經 processing_system7 導出，使用 PS 專用腳。這個加速器未導出一般 PL GPIO，因此不需額外的 LED 或外部時脈 XDC。若要加 LED，須先取得實際 PCB 版本的腳位與 I/O 電壓對照。
vivado/examples/blinky.xdc 是另一個 CLG400 教學範例，U7、V5 不適用於這個設計。Digilent USB 裝置用於 JTAG；本教學透過 DDR 信箱取回結果，無需假設存在 UART 終端機。
# 一次推論如何分配運算
## MiniMind2-Small   /   約 26M 參數
詞彙表 6,400；隱藏寬度 512；8 層；8 個查詢頭與 2 個 KV 頭，每頭 64 維；前饋層寬 1,408。CPU 依序處理 token，透過 KV cache 保留先前位置的鍵與值。模型輸出投影與嵌入表共用權重。
```diagram
Token ID/查表、RMSNorm > PL：Q、K、V/三次投影 > ARM：RoPE/注意力、KV cache
PL：O/一次投影 > ARM：殘差/第二次 RMSNorm > PL：Gate、Up/兩次投影
ARM：SiLU/逐項相乘 > PL：Down/一次投影 > ARM：殘差/下一層或最終正規化
```
## 矩陣維度   /   W 為 m 列、n 欄，結果有 m 個元素
|投影|m × n|每次 forward 呼叫數|
|---|---|---|
|Q、O|512 × 512|2 × 8|
|K、V|128 × 512|2 × 8|
|Gate、Up|1,408 × 512|2 × 8|
|Down|512 × 1,408|1 × 8|
|輸出 logits|6,400 × 512|1|
## 如何預測板上計數值？
八層各七次投影，再加一次最終投影，合計 57 次。25 個輸入 token 的最後一次 forward 已產生第一個輸出，因此產生 9 個 token 只需 25 + 9 − 1 = 33 次 forward。預期完成 33 × 57 = 1,881 次。
CPU 在 logits 上選最大值；遇到 EOS（ID 2）停止。這個案例包含 8 個可解碼的輸出 token 和 EOS。比對時保留 EOS，顯示文字才移除特殊符號。
# 電路原始碼：FP32 矩陣向量核心
## board/mv.cpp   /   Vitis HLS 的完整合成輸入
<!-- source board/mv.cpp 1 99 -->
## 讀寫流程與排程
第一個迴圈把 x 載入本地 buf，最多 1,408 個 FP32，佔 5,632 bytes。每一列從 w + i × n 開始連續讀取，重用同一份 x。計算結果寫到 y + i。三個位址都以 float 為單位。
第 j 筆乘積累加到第 j mod 16 個暫存器，使同一累加值隔 16 次迭代才再次使用。最後依 8、4、2、1 的步距合併。這是交錯累加，不能解讀成每拍完成 16 個乘法。
PIPELINE II=1 是工具排程目標；記憶體等待仍會停頓。若修改累加器數量，必須同步更改索引、相依距離與歸約迴圈，並重測浮點誤差。最大讀取 burst 設為 64 拍，並非固定傳輸長度。
# Verilog RTL 與控制暫存器
## board/rtl/   /   從頂層追到資料路徑
mv.v 是頂層。從 ap_start 追進控制狀態機，再看 mv_bus_s_axi.v 的寫入解碼及 mv_ram_m_axi.v 的讀寫通道。AXI 只有在 VALID 與 READY 同時有效的時脈邊沿才完成一次傳輸。
mv_mv_Pipeline_VITIS_LOOP_10_1.v 載入向量，17_3 清零，18_4 處理乘積累加，23_6 合併部分和。mv_buf_RAM_AUTO_1R1W.v 描述向量 RAM；mv_fmul、mv_fadd 包裝浮點 IP，同名前綴的 Tcl 設定 IP。檔名隨 HLS 版本及原始碼行號改變。
## 暫存器   /   PS 實體基址 0x43C00000，映射 64 KiB
|位移|名稱|內容|
|---|---|---|
|0x00|AP_CTRL|bit 0 啟動，1 完成，2 閒置|
|0x10|W|權重 byte 位址除以 4|
|0x18|X|輸入 byte 位址除以 4|
|0x20|Y|輸出 byte 位址除以 4|
|0x28|M|列數，例：512|
|0x30|N|欄數，最大 1,408|
## 實際 RTL 節錄   /   mv_bus_s_axi.v，第 269–277 行
<!-- source board/rtl/mv_bus_s_axi.v 269 277 -->
例：DDR 的權重起點 0x02000000 要寫入 W 的值是 0x00800000。控制位移仍以 byte 計，故 C 中 ip[4] 對應 0x10。完成位讀取後會清除，避免另開除錯器同時讀取而吃掉事件。
RTL 快照用於閱讀及版本比對；整合時用 HLS 匯出的 IP，讓 Vivado 建立浮點 IP。不要同時匯入快照與相同名稱的 HLS 模組。
# 裸機程式、記憶體與同步
## DDR 配置   /   32-bit 實體位址
|起點|用途|來源或限制|
|---|---|---|
|0x00100000|程式入口|board/link.ld，start|
|0x00F00000|堆疊頂端|向低位址成長|
|0x01000000|信箱 box|32-bit word 陣列|
|0x01100000 / 01200000|K / V cache|各 512 KiB，128 位置|
|0x01400000|暫存配置區|每次 forward 重設 cursor|
|0x02000000|FP32 權重|103,319,552 bytes|
|0x10000000|開機暫存區|U-Boot 載入 mini.bit|
## board/main.c   /   CPU 呼叫硬體
<!-- source board/main.c 9 23 -->
ARM 啟用浮點運算與指令快取。HP0 不會自動維護 CPU 資料快取的一致性。本版關閉 D-cache，並用 DSB 排序存取。啟用 D-cache 前必須另做輸入清理及輸出失效處理，只有 DSB 並不足夠。
## 信箱協定   /   索引乘 4 即 byte 位移
box[0] 為狀態：1 執行中、0x4D4D0001 完成、0xDEAD0001 硬體逾時。[1] 輸出長度、[2] forward 次數、[3] PL 完成次數；[4] 起存放輸出。只讀取指定長度，後面可能保留舊值。
[63] 為 PL 開關；[64] 輸入長度 1–96；[65] 生成上限 1–32；[66] 起為輸入 ID，範圍 0–6399。長度含聊天模板。固定記憶體與配置器只適用於此模型，不應直接代換其他模型。
# Mac 建置環境與權重轉換
## 01   取得版本與 Python 環境
以下命令使用 macOS zsh。若已下載 ZIP，從解壓後的專案根目錄開始，略過 clone 和 cd。建議使用 Python 3.12。現有環境可沿用，以下為新環境的操作方式。
```sh
git clone -b v1.0.0 https://github.com/gogogoABCD123/zynq-minimind-tutorial.git
cd zynq-minimind-tutorial
python3.12 -m venv ~/minimind-local/.venv
source ~/minimind-local/.venv/bin/activate
python -m pip install torch transformers==4.57.6 safetensors numpy huggingface_hub
hf download jingyaogong/MiniMind2-Small --local-dir ~/minimind-local/model
mkdir -p build
python tools/export_weights.py
python tools/export_final_norm.py
```
## 02   按韌體中 LOAD 的順序串接
```sh
cat weights/{embed_tokens,final_norm,attn_norm,attn_q,attn_k,attn_v,attn_o}.bin \
    weights/{mlp_norm,mlp_gate,mlp_up,mlp_down}.bin > build/model.bin
wc -c build/model.bin
shasum -a 256 build/model.bin
```
應為 103,319,552 bytes。格式是連續 little-endian FP32，沒有檔頭或名稱。final_norm.bin 由第二個匯出腳本生成；漏掉會少 2,048 bytes，使其後所有張量位移錯誤。保存模型版本與雜湊值；檔案長度相符不保證內容相同。
## 03   Apple Silicon 與 Docker
啟動 Docker Desktop，啟用 amd64 模擬與 Rosetta 支援，允許掛載專案與安裝目錄。Vivado ML Standard 和 Vitis HLS 2022.2 是 Linux x86-64 程式，依原廠授權自行安裝至 ~/vivado-2022.2/install/ 下的 Vivado/2022.2 和 Vitis_HLS/2022.2。映像檔只提供相依套件。
```sh
docker build --platform linux/amd64 -t vivado-2022.2-base vivado
docker build --platform linux/amd64 -t zynq-minimind-build .
bash board/xilinx vivado -version
```
https://jaebak.github.io/ku-dream-group/research/InstallVivadoOnMacOS/
# 從 HLS 合成到 Vivado 位元流
## 04   建置順序與預期輸出
```diagram
mv.cpp/hls.tcl > HLS IP/kernel/sol/impl/ip > system.tcl/PS + AXI + mv
綜合與最佳化/synth、opt > 佈局繞線/place、route > 檢視時序/輸出 mini.bit
```
```sh
bash board/xilinx /opt/Xilinx/Vitis_HLS/2022.2/bin/vitis_hls -f board/hls.tcl
bash board/xilinx vivado -mode batch -source board/system.tcl
docker run --rm --platform linux/amd64 -v "$PWD:/work" -w /work \
    zynq-minimind-build sh board/build.sh
ls -lh build/pl/{mini.bit,mini.xsa,area.rpt,timing.rpt} build/board.{elf,bin}
```
board/xilinx 將本機 build/pl 掛到容器的 /work；board/ 以唯讀掛載。hls.tcl 重建 kernel/sol，時脈週期設為 10 ns。system.tcl 讀取 IP 目錄，建立 sys.bd，輸出硬體平台 mini.xsa；位元流另存 mini.bit。
## 05   在 Vivado 中檢查電路
圖形介面可開啟 build/pl/mini/mini.xpr，在 IP Integrator 展開 sys，執行 Validate Design；核對 GP0 與 HP0、reset 極性、FCLK、SD0 與 DDR。批次流程的驗收以輸出報告為準。
|報告欄位|本次結果|判讀|
|---|---|---|
|WNS|+2.514 ns|最差 setup 裕量為正|
|TNS|0.000 ns|無負 setup 裕量累積|
|WHS|+0.036 ns|最差 hold 裕量較小|
|WPWS|+3.870 ns|最差脈衝寬度裕量為正|
重新設計後應再次檢查 setup、hold、未約束路徑與 DRC。不要用 HLS 預估值替代佈線後結果。build/board.elf 保留符號供除錯；board.bin 是以 0x00100000 為入口的裸機映像，與 Linux 的 minimind_arm 不同。
# 實板配置與 Python 提問
## 06   冷啟動 JTAG 測試工作階段
以下會暫停 CPU、改寫 DDR 及載入揮發性 PL 設定。只對已核對的空閒測試板執行。斷電移除 SD，依板上表將 BOOT 1/2 設 ON/ON，再上電。安裝 xPack OpenOCD 0.12.0-7 的 darwin-arm64 版，解壓後使 bin 與 openocd/scripts 位於 build/jtag 下。
https://github.com/xpack-dev-tools/openocd-xpack/releases/tag/v0.12.0-7
```sh
ocd=(build/jtag/bin/openocd -s build/jtag/openocd/scripts -c 'set hold 1' \
     -f board/probe.cfg)
"${ocd[@]}" -c 'mdw 0xf8006054' -c shutdown
```
期望 XC7Z020 為 0x23727093、ARM DAP 為 0x4BA00477。DDR 狀態低三位為 0 才初始化；若為 1，先確認板上程式及記憶體用途，不重跑 init.cfg。原實測以獨立 ddr.tcl 產生的設定初始化；以下採相同 DDR 參數的完整系統設定。
```sh
ps=build/pl/mini/mini.gen/sources_1/bd/sys/ip/sys_ps_0/ps7_init.tcl
"${ocd[@]}" -f "$ps" -f board/init.cfg -c shutdown
```
## 07   確認 DDR_OK 後再下載權重和位元流
```sh
"${ocd[@]}" -c 'adapter speed 15000' -c 'load_image build/model.bin 0x02000000 bin' \
    -c shutdown
"${ocd[@]}" -c 'mww 0xf8000008 0xdf0d' -c 'mww 0xf8000240 0xf' \
    -c 'mww 0xf8000900 0xa' -c 'pld load zynq_pl.pld build/pl/mini.bit' \
    -c 'mww 0xf8000900 0xf' -c 'mww 0xf8000240 0' -c 'mww 0xf8000004 0x767b' \
    -c 'mdw 0x43c00000' -c shutdown
```
閒置時控制字應含 bit 2，本板讀到 0x4。若前一步失敗請停止，不要執行推論。下載約 103 MB 權重曾花 327 秒，重新上電後必須重載。
```sh
python board/check.py "你好"
python board/check.py "你好" --pl
```
保持供電即可替換引號內的問題。check.py 每次載入 board.bin 並重建輸入；結束後 CPU 保持 halt。./run 走 QEMU，不能用來證明 PL 運作。
# SD 卡自主開機：配置與驗收
## 已產生開機檔，尚待實卡冷啟動
```diagram
BootROM/SD 模式 > BOOT.BIN/U-Boot SPL > u-boot.img/執行 bootcmd
mini.bit/配置 PL > model.bin、board.bin/權重與裸機程式 > input.bin/寫入信箱並跳轉
```
SPL 直接使用 Vivado 匯出的 ps7_init_gpl.c 與標頭檔。board/zynq-mm.dts 指定 512 MiB 記憶體、SDHCI0、4-bit、最高 25 MHz。system.tcl 設 SD0 MIO 40–45、CD MIO 47、Bank 1 為 3.3 V；核對實板供電與卡偵測接線再試。
```sh
curl -fL https://codeload.github.com/u-boot/u-boot/tar.gz/refs/tags/v2024.01 \
    -o build/ub.tar.gz
docker run --rm --platform linux/amd64 -v "$PWD:/work" -w /work \
    zynq-minimind-build bash board/sd.sh
ls -lh build/sd
```
## 寫卡與測試程序
1. 準備已備份且有足夠空間的 microSD，採 MBR 第一分割區 FAT32。將 build/sd 的六個檔案直接複製到根目錄。不要多包一層資料夾。安全退出讀卡機。
2. 板子斷電，插卡，BOOT 1/2 設 OFF/OFF。上電後等待約三分鐘，期間不從 Mac 載入程式。預設題目來自 verified-hello.json；input.bin 僅放輸入和參數。沒有設計文字顯示介面。
3. 只用 JTAG 暫停並讀取結果，再恢復 CPU。不可先跑 check.py，否則會覆寫開機證據。開機模式低四位應為 5，且本次冷啟動的信箱需符合下一頁所有欄位。
```sh
build/jtag/bin/openocd -s build/jtag/openocd/scripts -c 'set hold 1' \
    -f board/probe.cfg -c 'mdw 0xf800025c' -c 'mdw 0x01000000 13' \
    -c resume -c shutdown
```
若 DDR 尚未初始化，不讀信箱；先檢查 BOOT.BIN、分割區、開機模式及板級 PS 設定。SPL、U-Boot 與實際讀卡流程都必須在斷電測試成功後才能標示自主開機通過。
# 實測資料與故障定位
## 「你好」的 JTAG 驗證紀錄
在 board/cpu.json 和 board/pl.json 中，先比較 input_ids，再比較 board_ids 與 reference_ids。兩次輸入均含聊天模板，共 25 個 ID。下列為 FPGA 模式 13 個信箱 word 的驗收值，以十六進位表示。
```text
status    length    forward   PL calls
4d4d0001  00000009  00000021  00000759
tokens:   140e  089f  143f  018d  09b2  086b  08bb  032e  0002
decimal:  5134  2207  5183   397  2482  2155  2235   814     2
```
## 計時如何解讀？
Mac 在啟動 OpenOCD 子行程前開始計時，直到行程結束。包含韌體傳輸、CPU 執行、約每 2 秒暫停查詢和結果讀回，不含模型權重、bitstream 首次載入或後續 HF 推論。245.49 / 77.84 ≈ 3.15；時間減少約 68.3%。每版只有一次量測，不能當作其他問題或純電路的通用加速比。
## 遇到問題先找哪一層？
|現象|第一個檢查點|處置|
|---|---|---|
|找不到 FTDI|0403:6014、裝置名稱|關閉佔用程式，檢查資料線|
|IR capture error|PL/ARM IR 長 6/4|用 probe.cfg，降低 JTAG 頻率|
|DDR mismatch|時脈、DDR 型號與位寬|停止載入，核對板級設定|
|控制字無法讀取|PL reset、FCLK、基址|確認配置完成才呼叫 --pl|
|0xDEAD0001|PL 輪詢逾時|查 HP0、位址與握手|
|兩版輸出都不符|模型版本、權重排列|查 final_norm 和聊天模板|
|僅 PL 輸出不符|FP32 加總順序|逐層比對並看前兩名 logits|
|輸入超長|含模板最多 96 token|先縮短提示再測|
板上結果保存在 build/cpu.json 或 build/pl.json；同模式下次會覆寫。先備份每次測試的 prompt、權重雜湊與計時，對多個題目重複測試再估計中位數。程式退出碼非零時查看 build/jtag-run.log。
# 原始碼索引與參考資料
## 從修改目標選擇檔案
|想修改的部分|入口檔案|後續步驟|
|---|---|---|
|浮點運算與排程|board/mv.cpp|重建 HLS、系統及 bitstream|
|分析合成邏輯|board/rtl/mv.v|比對本次產生的 Verilog|
|時脈與互連|board/system.tcl|重建硬體與 PS 初始化|
|裸機入口與記憶體|board/main.c、link.ld|重編 board.bin|
|Transformer 核心|src/minimind.c|同步測 CPU 與 PL|
|分詞與參考模型|run_prompt.py|固定模型與聊天模板|
|JTAG 控制|board/check.py|對照信箱配置|
|開機流程|board/sd.sh|重建 SD 六檔並冷啟動|
|重製本手冊|docs/render_board.py|讀取 Markdown 和原始碼|
## 重製與回歸測試
```sh
python -m unittest discover -s tests
python -m pip install reportlab
python docs/render_board.py
```
測試集涵蓋軟體路徑；板上測試另依第 10 頁執行。PDF 預設使用 macOS STHeiti Medium，可將 CJK_FONT 指向支援繁體中文的 TrueType 字型。RTL 快照保留工具原始標示，原廠浮點 IP、模型權重及建置工具依各自授權取得。
## 技術依據與延伸閱讀
AMD DS190：Zynq-7000 產品與資源表。UG585：PS 暫存器、BootROM、SLCR、AXI 與 DDR。UG1399：Vitis HLS 的介面及 pipeline 指令。速度、時脈和電氣限制需另查 DS187 及實際板卡文件。
https://docs.amd.com/v/u/en-US/ds190-Zynq-7000-Overview
https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM
https://docs.amd.com/r/2022.2-English/ug1399-vitis-hls
https://huggingface.co/jingyaogong/MiniMind2-Small
https://github.com/u-boot/u-boot/tree/v2024.01
https://github.com/gogogoABCD123/zynq-minimind-tutorial/releases/tag/v1.0.0
