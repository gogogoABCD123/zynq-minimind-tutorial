"""Check whether the model has a final norm (model.norm) and export it."""

import json
from pathlib import Path

import numpy as np
from safetensors.numpy import load_file

MODEL = Path.home() / 'minimind-local/model'
OUT = Path(__file__).resolve().parents[1] / 'weights'


def main():
    weights = load_file(str(MODEL / "model.safetensors"))
    norm_keys = [k for k in weights if "norm" in k]
    print("norm-related keys:", norm_keys)

    if "model.norm.weight" in weights:
        final_norm = weights["model.norm.weight"]
        print("final norm shape:", final_norm.shape)
        print("final norm values (first 8):", final_norm[:8])
        (OUT / "final_norm.bin").write_bytes(
            np.ascontiguousarray(final_norm, dtype=np.float32).tobytes())
        print("exported final_norm.bin")
    else:
        print("no final norm in the checkpoint")

    config = json.loads((MODEL / "config.json").read_text())
    print("config tie_word_embeddings:", config.get("tie_word_embeddings"))
    print("all config keys:", sorted(config))


if __name__ == "__main__":
    main()
