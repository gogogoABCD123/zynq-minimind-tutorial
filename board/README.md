# XC7Z020 裸機推論：實板紀錄

Digilent JTAG，PL ID 0x23727093。單核心 Cortex-A9，I-cache 開、D-cache 關。輸入「你好」，25 個輸入 token，生成 9 個（含 EOS），兩版都與 HF 完全相符。每版單次 Mac 端 OpenOCD 計時含程式載入與 2 秒輪詢，不含權重載入及 HF；不是純核心速度。

| 實板 | 秒 | PL 完成次數 |
|---|---:|---:|
| [CPU](cpu.json) |245.49|0|
| [CPU + FPGA](pl.json) |77.84|1881|

33 次 forward × (8 層 × 7 次矩陣向量乘法 + 1 次輸出投影)。FP32 加總順序不同，其他輸入需另驗。GP0 控制 0x43c00000、HP0 存取 DDR。100 MHz 設計，Vivado 2022.2 佈線後 WNS +2.514 ns，5658 LUT、3.5 BRAM、5 DSP。

## 重建與 SD 測試（冷開機待驗）

本機專用設定：CLG484-2 設計目標、33.333 MHz PS、16-bit DDR 400 MHz、SD0 MIO 40–45。JTAG ID 無法確認封裝。從 repo 根目錄執行，先依主文件匯出權重（包含 final_norm.bin）。

```sh
mkdir -p build
cat weights/{embed_tokens,final_norm,attn_norm,attn_q,attn_k,attn_v,attn_o,mlp_norm,mlp_gate,mlp_up,mlp_down}.bin > build/model.bin
bash board/xilinx /opt/Xilinx/Vitis_HLS/2022.2/bin/vitis_hls -f board/hls.tcl
bash board/xilinx vivado -mode batch -source board/system.tcl
docker run --rm --platform linux/amd64 -v "$PWD:/work" -w /work zynq-minimind-build sh board/build.sh
curl -fsSL https://codeload.github.com/u-boot/u-boot/tar.gz/refs/tags/v2024.01 -o build/ub.tar.gz
docker run --rm --platform linux/amd64 -v "$PWD:/work" -w /work zynq-minimind-build bash board/sd.sh
```

將 `build/sd/` 六個檔案複製至 MBR 第一分割區 FAT32 根目錄。斷電插卡，BOOT 1/2 OFF/OFF，重新上電。SPL → U-Boot → mini.bit → 權重、程式與預設輸入 → 裸機推論。結果留在 DDR，無 UART 顯示。

等待約三分鐘後用以下指令暫停 CPU 讀回，勿先執行 check.py（會重載程式）。確認 SD 模式低四位 5、完成碼 4d4d0001、長度 9、步數 21、PL 次數 759（皆十六進位），其後九個 token 對照 pl.json。

```sh
build/jtag/bin/openocd -s build/jtag/openocd/scripts -c 'set hold 1' -f board/probe.cfg -c 'mdw 0xf800025c' -c 'mdw 0x01000000 13' -c resume -c shutdown
```
