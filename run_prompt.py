"""Interactive prompt runner for MiniMind2-Small on a Zynq-7020 target.

The model runs as a standalone C program cross-compiled for ARM (Cortex-A9,
Zynq-7000) and executed under QEMU. There is no physical board yet, so this
validates the software path end to end.

Every reply is checked: the generated token ids are compared against the
Hugging Face reference implementation running on the host, and the response is
scanned for the known failure modes of a 26M-parameter model (repetition,
empty output, degenerate length).

Usage:
    python3 run_prompt.py                    # interactive
    python3 run_prompt.py --prompt "你好"     # one shot
    python3 run_prompt.py --arm              # use the ARM build under QEMU
"""

import argparse
import os
import random
import re
import subprocess
import sys
import time
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DOCKER = shutil.which("docker") or str(Path.home() / "Applications/Docker.app/Contents/Resources/bin/docker")
MODEL_DIR = os.environ.get("MINIMIND_MODEL_DIR", str(Path.home() / "minimind-local/model"))
WEIGHTS = "weights"
ARM_BINARY = "build/minimind_arm"
HOST_BINARY = "build/minimind_host"


class EngineError(RuntimeError):
    pass


def load_tokenizer():
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(MODEL_DIR, local_files_only=True)


def run_engine(binary, prompt_ids, max_new, use_arm):
    """Run the C engine and return the generated token ids.

    The container is named so it can be cleaned up if the host process is
    interrupted; without that, an aborted QEMU run keeps burning CPU.
    """
    container_name = f"minimind-{os.getpid()}-{random.randint(1000, 9999)}"
    if use_arm:
        command = (f"qemu-arm -L /usr/arm-linux-gnueabihf ./{binary} ./{WEIGHTS} "
                   f"{max_new} {len(prompt_ids) + max_new + 8}")
    else:
        command = f"./{binary} ./{WEIGHTS} {max_new} {len(prompt_ids) + max_new + 8}"
    stdin = "\n".join(str(t) for t in prompt_ids) + "\n"
    try:
        result = subprocess.run(
            [DOCKER, "run", "--rm", "--platform=linux/amd64",
             "--name", container_name,
             "-v", f"{ROOT}:/work", "-w", "/work",
             "-i", "zynq-minimind-build", "bash", "-lc", command],
            input=stdin, capture_output=True, text=True
        )
        if result.returncode != 0:
            raise EngineError(f"engine failed:\n{result.stderr[-1500:]}")
        try:
            ids = [int(line) for line in result.stdout.split()]
        except ValueError as exc:
            raise EngineError(f"invalid engine output: {result.stdout[-800:]}") from exc
        if not ids:
            raise EngineError(f"engine produced no tokens:\n{result.stderr[-800:]}")
        return ids
    finally:
        # A killed parent process can leave the QEMU container running.
        subprocess.run([DOCKER, "rm", "-f", container_name],
                       capture_output=True, text=True)


def reference_ids(prompt_ids, max_new, tokenizer):
    """Greedy decode with the Hugging Face model, used as the ground truth."""
    import torch
    from transformers import AutoModelForCausalLM
    model = AutoModelForCausalLM.from_pretrained(
        MODEL_DIR, local_files_only=True, dtype=torch.float32,
        attn_implementation="eager").eval()
    ids = torch.tensor([prompt_ids], dtype=torch.long)
    with torch.inference_mode():
        out = model.generate(ids, max_new_tokens=max_new, do_sample=False,
                             pad_token_id=tokenizer.pad_token_id)
    return out[0, len(prompt_ids):].tolist()


def check_repetition(text):
    """Detect the degenerate repetition loop typical of a very small model."""
    if not text.strip():
        return "輸出為空"
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) >= 4 and len(set(lines)) == 1:
        return "整段重複同一句"
    # Longest immediately repeated substring, ignoring whitespace.
    compact = re.sub(r"\s+", "", text)
    if len(compact) >= 24:
        for size in (12, 8, 6):
            for start in range(len(compact) - size + 1):
                chunk = compact[start:start + size]
                if compact.count(chunk) >= 3:
                    return f"片段重複 3 次以上（長度 {size}）"
    return None


def verify(engine_ids, ref_ids, text):
    """Return (passed, diagnostic messages); quality warnings fail verification."""
    messages = []
    passed = engine_ids == ref_ids
    if passed:
        messages.append("與參考實作完全一致")
    else:
        match = 0
        for a, b in zip(engine_ids, ref_ids):
            if a == b:
                match += 1
            else:
                break
        agreement = match / max(1, len(ref_ids))
        messages.append(f"與參考實作前綴一致度 {agreement:.0%}（{match}/{len(ref_ids)}）")
    if not text.strip():
        messages.append("回覆為空")
        passed = False
    else:
        repetition = check_repetition(text)
        if repetition:
            messages.append(f"重複性問題：{repetition}")
            passed = False
        if len(text) > 400:
            messages.append("輸出異常冗長")
            passed = False
    if any(ord(ch) < 32 and ch not in "\n\t" for ch in text):
        messages.append("輸出含控制字元")
        passed = False
    return passed, messages


def build_prompt(tokenizer, message, history):
    conversation = list(history) + [{"role": "user", "content": message}]
    text = tokenizer.apply_chat_template(conversation, tokenize=False,
                                         add_generation_prompt=True)
    return tokenizer(text, return_tensors="pt")["input_ids"][0].tolist()


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prompt", help="提問一次後結束")
    parser.add_argument("--max-new-tokens", type=int, default=64)
    parser.add_argument("--arm", action="store_true",
                        help="使用 ARM 交叉編譯版本（QEMU 模擬 Cortex-A9）")
    parser.add_argument("--host", action="store_true",
                        help="強制使用主機 x86-64 版本（較快）")
    parser.add_argument("--no-verify", action="store_true",
                        help="略過與 Hugging Face 參考實作的比對")
    parser.add_argument("--history", type=int, default=0,
                        help="保留的對話輪數（0 表示不保留）")
    args = parser.parse_args()
    if args.max_new_tokens < 1:
        parser.error("--max-new-tokens 必須大於 0")

    tokenizer = load_tokenizer()
    use_arm = not args.host
    binary = ARM_BINARY if use_arm else HOST_BINARY
    target = "Zynq-7020 ARM (qemu-arm 模擬 Cortex-A9)" if use_arm else "主機 x86-64"

    print(f"模型: jingyaogong/MiniMind2-Small (26M)")
    print(f"執行目標: {target}")
    print(f"權重: {ROOT / WEIGHTS}")
    if not args.no_verify:
        print("驗證: 與 Hugging Face 參考實作比對 + 重複性檢查")
    print()

    history = []
    failed = False
    while True:
        if args.prompt is not None:
            message = args.prompt
        else:
            try:
                message = input("你> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not message:
                continue
            if message in ("/exit", "/quit"):
                break
            if message == "/clear":
                history = []
                print("對話已清除。")
                continue

        prompt_ids = build_prompt(tokenizer, message, history)
        started = time.time()
        try:
            engine_ids = run_engine(binary, prompt_ids, args.max_new_tokens, use_arm)
        except EngineError as exc:
            print(f"執行失敗：{exc}")
            if args.prompt is not None:
                return 1
            continue
        elapsed = time.time() - started
        text = tokenizer.decode(engine_ids, skip_special_tokens=True)

        print(f"模型> {text}")
        print(f"     [{len(engine_ids)} tokens / {elapsed:.1f}s / "
              f"{len(engine_ids) / max(elapsed, 1e-6):.1f} tok/s]")

        if not args.no_verify:
            problems = []
            try:
                ref_ids = reference_ids(prompt_ids, args.max_new_tokens, tokenizer)
                passed, problems = verify(engine_ids, ref_ids, text)
                failed |= not passed
            except Exception as exc:  # reference check must never hide the reply
                failed = True
                problems = [f"參考比對未完成：{type(exc).__name__}: {exc}"]
                passed = False
            print("     驗證: " + ("通過；" if passed else "未通過；") + "；".join(problems))

        history = history + [
            {"role": "user", "content": message},
            {"role": "assistant", "content": text},
        ]
        if args.history:
            history = history[-2 * args.history:]

        if args.prompt is not None:
            break
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
