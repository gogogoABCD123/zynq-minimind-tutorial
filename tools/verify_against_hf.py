"""Check the C engine against the Hugging Face reference implementation.

Runs the C engine inside the build container (it is a Linux ELF) and compares
the next-token distribution with `transformers`. A mismatch would indicate a
wrong RoPE layout, tensor ordering, or normalisation in the C code.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

DOCKER = str(Path.home() / "Applications/Docker.app/Contents/Resources/bin/docker")


def reference_logits(model_dir, prompt_ids):
    model = AutoModelForCausalLM.from_pretrained(
        model_dir, local_files_only=True, dtype=torch.float32,
        attn_implementation="eager"
    ).eval()
    ids = torch.tensor([prompt_ids], dtype=torch.long)
    with torch.inference_mode():
        out = model(ids)
    return out.logits[0, -1].numpy()


def c_engine_logits(root, binary, weights_dir, prompt_ids, platform="linux/amd64"):
    command = [
        DOCKER, "run", "--rm", f"--platform={platform}",
        "-v", f"{root}:/work", "-w", "/work",
        "zynq-minimind-build",
        "bash", "-lc",
        f"qemu-arm -L /usr/arm-linux-gnueabihf ./{binary} ./{weights_dir} "
        + " ".join(str(t) for t in prompt_ids),
    ] if False else [
        DOCKER, "run", "--rm", f"--platform={platform}",
        "-v", f"{root}:/work", "-w", "/work",
        "zynq-minimind-build",
        "bash", "-lc",
        (f"qemu-arm -L /usr/arm-linux-gnueabihf ./{binary} ./{weights_dir} "
         if binary.endswith("_arm") else f"./{binary} ./{weights_dir}")
        + " " + " ".join(str(t) for t in prompt_ids),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"C engine failed: {result.stderr[-1000:]}")
    payload = result.stdout.strip().splitlines()[-1]
    data = json.loads(payload)
    return int(data["top1"]), np.array(data["logits"], dtype=np.float32)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="/Users/hsueh/minimind-local/model")
    parser.add_argument("--root", default="/Users/hsueh/zynq-minimind")
    parser.add_argument("--weights", default="weights")
    parser.add_argument("--binary", default="build/minimind_dump")
    parser.add_argument("--prompt", default="你好，请介绍一下自己。")
    parser.add_argument("--arm", action="store_true",
                        help="run the ARM binary under qemu-arm instead of the host build")
    args = parser.parse_args()

    root = Path(args.root)
    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    chat = tokenizer.apply_chat_template(
        [{"role": "user", "content": args.prompt}],
        tokenize=False, add_generation_prompt=True
    )
    prompt_ids = tokenizer(chat, return_tensors="pt")["input_ids"][0].tolist()
    print(f"prompt tokens ({len(prompt_ids)}): {prompt_ids[:12]} ...")

    ref = reference_logits(args.model, prompt_ids)
    ref_top = int(np.argmax(ref))
    print(f"reference top-1: {ref_top}  logit={ref[ref_top]:.4f}")

    if args.arm:
        c_top, c_logits = c_engine_logits(root, "build/minimind_dump_arm", args.weights,
                                          prompt_ids)
        label = "ARM (qemu-arm, Cortex-A9 target)"
    else:
        c_top, c_logits = c_engine_logits(root, args.binary, args.weights, prompt_ids)
        label = "host x86-64"

    print(f"C engine ({label}) top-1: {c_top}")
    print(f"max |logit difference|: {np.abs(ref - c_logits).max():.6f}")
    print(f"reference top-5: {np.argsort(-ref)[:5].tolist()}")
    print(f"C       top-5: {np.argsort(-c_logits)[:5].tolist()}")

    if ref_top != c_top:
        print("FAIL: top-1 token differs from the reference implementation")
        return 1
    if np.abs(ref - c_logits).max() > 0.05:
        print("FAIL: logit values diverge beyond tolerance")
        return 1
    print("PASS: C engine matches the Hugging Face reference implementation")
    return 0


if __name__ == "__main__":
    sys.exit(main())
