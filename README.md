# MiniMind2-Small on Zynq-7020

**繁體中文技術文檔**：[Markdown](docs/technical-guide-zh-TW.md) · [PDF](docs/technical-guide-zh-TW.pdf)。Vivado 合成 RTL、XDC、Tcl、Dockerfile 與 launcher 的原始碼快照在 [`vivado/`](vivado/)。公開 repo 不含 AMD 安裝檔、Hugging Face 權重、認證資料或 board schematic。這是 CPU 推論加獨立的 blinky RTL 範例，並非已完成的 FPGA 模型加速器。

Runs [`jingyaogong/MiniMind2-Small`](https://huggingface.co/jingyaogong/MiniMind2-Small) (26M parameters) as a standalone C program cross-compiled for **ARM Cortex-A9 (Zynq-7000)**, with a Python front end that takes prompts and verifies every reply.

**No physical board is required.** The ARM binary runs under `qemu-arm` (Linux ARM user-mode emulation), and its output is checked against the Hugging Face reference implementation on the host. This does **not** emulate the complete Zynq board, boot Linux on it, or accelerate the model in FPGA fabric.

Vivado 2022.2 is already installed at `~/vivado-2022.2` using an Apple Silicon/Docker adaptation of the [InstallVivadoOnMacOS guide](https://jaebak.github.io/ku-dream-group/research/InstallVivadoOnMacOS/). Its Zynq-7020 (`xc7z020clg400-1`) synthesis flow can be checked with `cd ~/vivado-2022.2 && ./vivado-tcl examples/blinky.tcl demo`. **Vivado is independent of this CPU inference path**: there is no model accelerator bitstream in this project.

## Quick start

```sh
cd ~/zynq-minimind
./run                       # interactive, ARM build under QEMU
./run --host                # same but runs the x86-64 build (much faster)
./run --prompt "什么是光合作用？"
./run --prompt "你好" --max-new-tokens 32
```

`./run` wraps `run_prompt.py` with the right interpreter:

```sh
$HOME/minimind-local/.venv/bin/python run_prompt.py "$@"
```

## What the verification does

For each prompt the tool:

1. Tokenizes with the model's own chat template.
2. Generates with the C engine (ARM under QEMU by default).
3. Re-runs the same prompt through `transformers` on the host and compares.
4. Flags degenerate output: empty replies, repeated lines, a fragment repeated
   three or more times, control characters, and abnormal length. A failed check
   gives a nonzero exit code. This checks consistency and basic quality signals,
   **not** whether the answer is factually correct.

Measured agreement with the reference implementation is **exact** (max logit
difference ~3e-05, identical top-5 ordering).

## Layout

| Path | Purpose |
| --- | --- |
| `src/minimind.c` | Inference engine: RMSNorm, RoPE, GQA, SwiGLU, KV cache |
| `src/main.c` | CLI: reads token ids on stdin, writes generated ids on stdout |
| `src/dump_logits.c` | Dumps the logit vector for numerical comparison |
| `tools/export_weights.py` | safetensors → raw fp32 tensors for the C engine |
| `tools/export_final_norm.py` | Exports the final `model.norm` tensor |
| `tools/build.sh` | Builds host + ARM (hard-float, static) binaries |
| `tools/verify_against_hf.py` | Numerical check against `transformers` |
| `weights/` | fp32 tensors (103 MB) plus `model_config.txt` |
| `run_prompt.py` | Interactive prompt runner with verification |

## Architecture notes

The engine reproduces the Hugging Face `LlamaForCausalLM` layout exactly:
hidden 512, 8 layers, 8 query heads, 2 KV heads (GQA), FFN 1408, RMSNorm eps
1e-5, RoPE theta 1e6, vocab 6400, tied embeddings.

Three details are easy to get wrong and each one caused a real mismatch during
development:

- **SwiGLU uses `silu(gate) * up`**, not `sigmoid(gate) * up`.
- **The final `model.norm` RMSNorm** runs before the output projection.
- **RoPE uses the Hugging Face `rotate_half` layout** (split into halves,
  rotate, recombine), with the frequency index scaled by `2i / head_dim`.

The `q`/`k`/`v` projections, the attention weights, and `o_proj` were each
verified to match the reference to ~1e-07.

## Performance

- Host x86-64 build: about 14 tokens/s under QEMU emulation overhead.
- ARM build under `qemu-arm`: about 1 tok/s. This is emulation speed, not
  real Zynq-7020 performance. A real board with PetaLinux would be faster, but
  expect this 26M model to be slow there too.

## Not done yet

- **Real hardware**: no board is connected. Programming a real Zynq-7020 needs
  a board-specific Linux image, compatible ARM hard-float runtime and a way to
  transfer the binary and ~99 MB of weights. JTAG/XVC is only needed when
  programming or debugging the FPGA, not for CPU-only inference.
- **fp16 inference**: the ARM build keeps fp32 master weights (103 MB) because
  ARMv7 lacks native fp16 arithmetic. A fp16 variant would halve memory but
  needs careful scaling.
- **Performance**: the engine is a straightforward reference implementation.
  It is correct, not fast. The matmuls are not blocked or vectorised.

## Rebuilding

```sh
./tools/build.sh                      # host + ARM binaries
$HOME/minimind-local/.venv/bin/python tools/export_weights.py
```

Weights come from `~/minimind-local/model`, which was downloaded from the
Hugging Face link above.
