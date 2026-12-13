# Zynq-7020 × MiniMind2-Small：Mac 開發、電路與模擬驗證技術文檔

版本：2026-12-13。範圍：已實作的 ARM 軟體推論與獨立的 Vivado 閃燈 RTL 範例。**尚無 MiniMind FPGA 加速電路，也尚無實板測試。**

## 1. 成果與邊界

- Mac：Apple Silicon、macOS 27、8 GB RAM；Vivado ML Standard 2022.2 在 Ubuntu 22.04 x86-64 Docker/Rosetta 中運行。安裝位於 `~/vivado-2022.2/install/Vivado/2022.2`。參考 InstallVivadoOnMacOS 教學，但版本與主機系統不同，屬本機實驗性改作，**不是原專案的原封不動安裝**。
- 模型：Hugging Face `jingyaogong/MiniMind2-Small`，下載的 `model.safetensors` 轉成 fp32 原始張量；C 引擎交叉編譯為 ARMv7-A hard-float ELF，透過 `qemu-arm` 使用者態執行。Python 負責 tokenizer、prompt 與參考模型比對。
- PL：`vivado/examples/blinky.v` 為**獨立計數器閃燈教學範例**，已對 `xc7z020clg400-1` 成功合成；**沒有** MiniMind 的 PL RTL、AXI IP、模型 bitstream、實體接線量測或系統級板卡 emulator。
- 驗證：15 項 Python 單元測試通過；一次 16-token ARM/QEMU 提問產生與 Hugging Face 一致的 token。這代表軟體推論數值／生成一致，不等於自然語言答案正確或推論速度符合實板需求。

## 2. 系統架構方塊圖

```text
 Mac / Python (tokenizer + prompt + HF reference)
          | token ids, stdin                ^ generated ids, stdout
          v                                 |
 Docker linux/amd64 -> qemu-arm user-mode -> ARMv7-A hard-float minimind_arm
                                           | fp32 weights (~103 MB)
                                           v
                                    CPU Transformer / KV cache

 Separate Vivado flow (not connected to the Transformer):
 blinky.v + blinky.xdc -> Vivado synth_1 -> checkpoint/reports
                                  |
                            xc7z020clg400-1 PL
```

部署目標（**未完成**）：Host Python/使用者 UI → 板卡 Linux 上的 tokenizer 或預先編碼的 token → Cortex-A9 上的 C 引擎 → 記憶體中的權重／KV cache → 回傳 token。若要讓 PL 加速，須另設計 AXI/DMA/矩陣乘加、定點量化、驅動與軟硬體協同；目前完全沒有這些實作。

## 3. XC7Z020 晶片規格與限制

| 項目 | XC7Z020（晶片級） |
| --- | --- |
| PS | 雙核心 Arm Cortex-A9、每核 NEON 與單／雙精度浮點，-1 等級最高 667 MHz；-2 為 766 MHz；-3 為 866 MHz（速度級別上限，不是實板實測時脈） |
| 快取／OCM | 每核 32 KB 指令 + 32 KB 資料 L1、共用 512 KB L2、256 KB on-chip memory |
| DDR 控制器 | 支援 DDR3／DDR3L／DDR2／LPDDR2；**實際板上 DDR 容量、頻率與佈線取決於板卡** |
| PL | 約 85,120 logic cells、53,200 LUT、106,400 FF、13,300 slices |
| BRAM／DSP | 140 個 36 Kb BRAM（5,040 Kb ≈ 630,000 bytes 的 bit 換算；實際可用容量依組態）；220 個 DSP48E1 |
| PS-PL | AXI GP／HP／ACP 與中斷；這是可用介面，**本專案尚未連接** |
| 規格來源 | AMD DS190、UG585；另以 Vivado `xc7z020clg400-1` 的 utilization report 交叉檢查資源數 |

本機選用封裝／速度級別為 `xc7z020clg400-1`；**尚未確認手上開發板實際晶片標示**。CLG400 可用腳位／板上引腳配置須按具體 PCB schematic 核實，不能從晶片支援某一腳位推斷該腳接到 LED。模型權重 fp32 約 103 MB（99 MiB），遠大於 PL BRAM（約 0.6 MB），因此不能將完整權重直接塞入 BRAM。模型頁面所稱約 0.5 GB 推論占用不是這個 C 程式的實測記憶體；還需要板上 DDR 和 Linux 的實際可用記憶體驗證。

模型 `config.json`：8 層、hidden 512、8 個 query heads、2 個 KV heads、每頭 64 維、FFN 1408、vocab 6400、RoPE θ=1,000,000、RMSNorm ε=1e-5、共享 embedding/output、eos token 2。KV cache 在本 C 實作為 fp32：`2 × 8 × seq_len × (2×64) × 4 = 8192 × seq_len bytes`，512 tokens 約 4 MiB；另需模型權重、執行空間與 Linux 開銷。

## 4. 原始碼與邏輯對照

| 路徑 | 職責 |
| --- | --- |
| `src/minimind.c`, `src/minimind.h` | C 引擎：讀權重、RMSNorm、Q/K/V、RoPE、grouped-query attention、softmax、SwiGLU、KV cache、final norm、vocab logits |
| `src/main.c` | stdin 接 token IDs、greedy argmax、輸出 token IDs，遇 eos=2 停止 |
| `src/dump_logits.c` | 數值對照用 logits |
| `tools/export_weights.py` | HF safetensors → little-endian fp32 張量（按 layer 串接），另輸出 `model_config.txt` |
| `tools/build.sh`, `Dockerfile` | Docker 裡編譯 x86-64 與 ARM hard-float 靜態執行檔，並提供 QEMU |
| `run`, `run_prompt.py` | prompt、chat template、QEMU 執行、HF greedy 參考比對、異常回覆檢查 |
| `tests/test_zynq_minimind.py` | 單元測試、ARM/host token 對照 |
| `vivado/examples/blinky.v` | 26-bit 遞增計數器與 LED 輸出：**唯一已提供的 PL RTL** |
| `vivado/examples/blinky.xdc` | 時脈與輸出腳位約束；目前只是晶片層級示例 |
| `vivado/examples/blinky.tcl`, `vivado/vivado-tcl` | Vivado 專案建立／合成與批次 Docker launcher |

### 4.1 RTL 方塊圖與逐行原始邏輯

```text
  clk (U7 example, 100 MHz constraint)
      | rising edge
      v
   counter[25:0] -- +1 (mod 2^26) --> next counter
      |
      +-- bit[25] --> led register --> V5 example output
```

```verilog
module blinky (
    input  wire clk,
    output reg  led
);
    reg [25:0] counter;
    always @(posedge clk) begin
        counter <= counter + 1'b1;
        led     <= counter[25];
    end
endmodule
```

`<=` 是非阻塞賦值，`led` 取**舊** counter[25]；counter 每 2^26 個時脈回繞，bit25 的完整明滅週期也是 2^26 clocks；若**實際**輸入時脈為 100 MHz，頻率約 1.49 Hz。`create_clock -period 10.000` 是工具的 100 MHz 時序**約束**，不會自己產生時脈。程式沒有 reset／初始化電路，不適合直接假定上電 LED 狀態；應按板卡設計 reset。這個邏輯不含模型推論功能。

### 4.2 Transformer 資料路徑（軟體，不是 RTL）

```text
token -> embedding -> [ RMSNorm -> Q/K/V -> RoPE -> KV write
                      -> causal GQA attention -> O projection -> residual
                      -> RMSNorm -> gate/up -> SiLU(gate)*up
                      -> down projection -> residual ] x 8
      -> final RMSNorm -> tied embedding projection -> logits -> argmax
```

每次 decode 呼叫 `model_forward` 更新 KV；`run_prompt.py` 用 `apply_chat_template` 包裝 user 訊息，並以 `do_sample=False` 生成 HF 參考序列。單次比較要求**完整 token 列表相等**，再檢查空字串／控制字元／重複片段／過長。若不相等或品質檢查失敗，單次模式以非零狀態結束。重複性規則只是啟發式，不能保證內容正確。

## 5. Mac 安裝／配置方法

1. 確認 macOS Apple Silicon、至少 64 GB 可用儲存空間（本機安裝約 29 GB，初次解壓／下載還需暫存空間）、Docker Desktop 已啟動；準備 AMD 帳號，從 AMD 官方取得對應的 **Linux** Vivado 安裝程式。不要上傳其安裝檔／token 到公開 repo。
2. InstallVivadoOnMacOS 參考網址：`https://jaebak.github.io/ku-dream-group/research/InstallVivadoOnMacOS/`；本機使用 Ubuntu 22.04 x86-64 Docker + Rosetta，裝 Vivado ML Standard 2022.2、僅選 Zynq-7000。該教學現行版本的操作、授權與版本選擇可能不同，**不可直接把其 2026.1 指令套用在 2022.2**。
3. 已安裝本機可檢查：`ls ~/vivado-2022.2/install/Vivado/2022.2`；先開 Docker，再執行 `cd ~/vivado-2022.2 && ./vivado-tcl examples/blinky.tcl demo`。報告在 `work/demo/blinky_utilization.rpt`、`blinky_timing.rpt` 與 `blinky.dcp`。
4. 與專案打包的 `vivado/` 為**可審閱的來源快照**；Docker image、完整 AMD 安裝、既有 `~/vivado-2022.2/work/` 不包含在封包。要在新 Mac 重做需依上面的安裝教學和本機 `vivado-2022.2/README.md` 設定安裝路徑、Docker image 與授權。

Vivado Docker launcher 的 `LD_PRELOAD` 三個 library 是本機 Rosetta 的 crash workaround；VNC GUI 在此安裝**未設定**，可用已驗證的 batch/Tcl 工作流。8 GB Mac 的 Vivado 合成工作可能緊張，請避免同時大量模型推論。Vivado 安裝、授權和 PetaLinux 系統映像是不同步驟。

## 6. 權重、編譯、QEMU 操作

依 Hugging Face 模型卡取得 `jingyaogong/MiniMind2-Small` 的 `config.json`、tokenizer、`model.safetensors` 等檔案，放在 `~/minimind-local/model/`；權重／模型使用條款以原頁面為準。Python 環境需 `torch`、`transformers`、`numpy`、`safetensors`；本機 Python 指令可用 `$HOME/minimind-local/.venv/bin/python`，或設定 `MINIMIND_PYTHON`。參考模型路徑可透過 `MINIMIND_MODEL_DIR` 覆寫。

```sh
cd ~/zynq-minimind
docker build --platform linux/amd64 -t zynq-minimind-build .
$HOME/minimind-local/.venv/bin/python tools/export_weights.py \
  --model "$HOME/minimind-local/model" --out "$PWD/weights"
./tools/build.sh
./run --prompt '你好，請介紹自己。' --max-new-tokens 32
./run --host --prompt '你好' --max-new-tokens 32
$HOME/minimind-local/.venv/bin/python -m unittest discover -s tests -v
```

`./run` 預設 ARM/QEMU；`--host` 跑 x86-64 Linux container（不是 Mac 原生執行），方便迭代；`--no-verify` 略過 HF 對照但不建議拿來宣稱通過。CLI 預設 64 個新 token，短輸出可能截斷詞句；`--max-new-tokens` 不代表語意完整。模型權重與編譯後 ELF 可由來源生成，因此公開原始碼包不含二進位權重／編譯產物。

## 7. Vivado 電路配置、測試與實板準備

`vivado/examples/blinky.xdc` 將 U7 指定 `clk`、V5 指定 `led`、兩者 `LVCMOS33`、時脈週期 10 ns。這兩腳對**晶片**是有效腳位，**不代表板卡**把 U7 接到 100 MHz 時脈或 V5 接到 LED，且 I/O bank 電壓是否 3.3 V 未核對。下載資料夾有 ZYNQ-7000 原理圖 PDF，但未能確認它就是本人的實板 PCB revision；不得據此擅自覆寫約束。

接板前請確認：晶片完整料號與 speed grade、板型／revision、板上 DDR 容量及 Linux 啟動媒體、PL clock 與 LED 真正 net-to-package-pin 對應、bank VCCO、JTAG 介面。依板卡原理圖修改 XDC 並加 reset（如有需要）；再做 implementation／timing／bitstream 和實板 LED 測試。CPU 模型部署須有 ARMv7 Linux、足夠 DDR、檔案傳送途徑；ARM 靜態 hard-float binary 為候選檔，與具體 kernel／系統相容性仍須在板上驗證。JTAG／XVC 只在要燒錄或除錯 PL 時需要，CPU 推論不一定需要 JTAG。

## 8. 測試紀錄與未解風險

- 2026-12-13：Vivado 2022.2 `xc7z020clg400-1` 閃燈合成產生 `blinky.dcp`、utilization／timing；報告顯示 1 Slice LUT、27 Slice Registers、0 DSP、0 BRAM。這是範例 RTL 的消耗，**不是模型電路的資源數據**。
- ARM/QEMU 提問 16 tokens 約 49 秒（約 0.3 token/s，並行測試環境）；與 Hugging Face greedy output 完全相同。此數值不能推算真板效能；字句被 token 限制截斷不屬於正確完整回答。
- Python tests：15 passed，包括 C host vs ARM 的 token 一致性。QEMU user-mode 只模擬指令和 Linux syscall，無 PS DDR 時序、PL、JTAG、電源與周邊模擬。
- 待辦：核對 PCB、交叉建置板上 OS、DDR／效能／功耗量測；若目標是 FPGA 推論加速，另立量化、AXI/DMA、RTL/IP、仿真 testbench、時序收斂與 bitstream 專案。

## 9. 參考資料

1. AMD Zynq-7000 SoC 概覽／產品表：`https://www.amd.com/en/products/adaptive-socs-and-fpgas/soc/zynq-7000.html`
2. AMD Zynq-7000 TRM UG585：`https://docs.amd.com/r/en-US/ug585-zynq-7000-SoC-TRM`
3. AMD Zynq-7000 Overview DS190：`https://docs.amd.com/r/en-US/ds190-Zynq-7000-Overview`
4. InstallVivadoOnMacOS 教學：`https://jaebak.github.io/ku-dream-group/research/InstallVivadoOnMacOS/`
5. MiniMind2-Small 模型卡：`https://huggingface.co/jingyaogong/MiniMind2-Small`

聲明：Vivado／晶片規格、MiniMind 權重與原教學屬各自權利人；此 PDF 和公開程式碼包不重新散布第三方安裝包、模型權重、板卡原理圖或登入憑證。
