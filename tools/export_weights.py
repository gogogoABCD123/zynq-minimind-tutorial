"""Export MiniMind2-Small safetensors into raw fp32 files for the C engine."""

import argparse
import json
from pathlib import Path

import numpy as np
from safetensors.numpy import load_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=str(Path.home() / "minimind-local/model"),
                        help="directory holding config.json and model.safetensors")
    parser.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "weights"),
                        help="output directory for raw fp32 tensors")
    args = parser.parse_args()

    model_dir = Path(args.model)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    config = json.loads((model_dir / "config.json").read_text())
    weights = load_file(str(model_dir / "model.safetensors"))

    n_layers = config["num_hidden_layers"]
    hidden = config["hidden_size"]
    n_heads = config["num_attention_heads"]
    n_kv_heads = config["num_key_value_heads"]
    head_dim = hidden // n_heads
    kv_dim = n_kv_heads * head_dim
    ffn = config["intermediate_size"]
    vocab = config["vocab_size"]

    def tensor(name):
        if name not in weights:
            raise KeyError(f"missing tensor {name}")
        return weights[name]

    def save(name, array):
        array = np.ascontiguousarray(array, dtype=np.float32)
        (out_dir / f"{name}.bin").write_bytes(array.tobytes())
        return array.size

    written = {}
    written["embed_tokens"] = save("embed_tokens", tensor("model.embed_tokens.weight"))

    for layer in range(n_layers):
        prefix = f"model.layers.{layer}"
        written["attn_norm"] = written.get("attn_norm", 0) + save(
            f"attn_norm_{layer}", tensor(f"{prefix}.input_layernorm.weight"))
        written["mlp_norm"] = written.get("mlp_norm", 0) + save(
            f"mlp_norm_{layer}", tensor(f"{prefix}.post_attention_layernorm.weight"))
        written["attn_q"] = written.get("attn_q", 0) + save(
            f"attn_q_{layer}", tensor(f"{prefix}.self_attn.q_proj.weight"))
        written["attn_k"] = written.get("attn_k", 0) + save(
            f"attn_k_{layer}", tensor(f"{prefix}.self_attn.k_proj.weight"))
        written["attn_v"] = written.get("attn_v", 0) + save(
            f"attn_v_{layer}", tensor(f"{prefix}.self_attn.v_proj.weight"))
        written["attn_o"] = written.get("attn_o", 0) + save(
            f"attn_o_{layer}", tensor(f"{prefix}.self_attn.o_proj.weight"))
        written["mlp_gate"] = written.get("mlp_gate", 0) + save(
            f"mlp_gate_{layer}", tensor(f"{prefix}.mlp.gate_proj.weight"))
        written["mlp_up"] = written.get("mlp_up", 0) + save(
            f"mlp_up_{layer}", tensor(f"{prefix}.mlp.up_proj.weight"))
        written["mlp_down"] = written.get("mlp_down", 0) + save(
            f"mlp_down_{layer}", tensor(f"{prefix}.mlp.down_proj.weight"))

    # The C engine expects one contiguous file per tensor group, laid out as
    # [n_layers][...]. Concatenate the per-layer files here.
    groups = {
        "attn_norm": hidden,
        "mlp_norm": hidden,
        "attn_q": hidden * hidden,
        "attn_k": kv_dim * hidden,
        "attn_v": kv_dim * hidden,
        "attn_o": hidden * hidden,
        "mlp_gate": ffn * hidden,
        "mlp_up": ffn * hidden,
        "mlp_down": hidden * ffn,
    }
    for name, per_layer in groups.items():
        chunks = []
        for layer in range(n_layers):
            chunks.append(np.frombuffer((out_dir / f"{name}_{layer}.bin").read_bytes(),
                                        dtype=np.float32))
        merged = np.concatenate(chunks)
        (out_dir / f"{name}.bin").write_bytes(merged.tobytes())
        for layer in range(n_layers):
            (out_dir / f"{name}_{layer}.bin").unlink()

    config_text = "\n".join([
        f"hidden={hidden}",
        f"n_layers={n_layers}",
        f"n_heads={n_heads}",
        f"n_kv_heads={n_kv_heads}",
        f"ffn_hidden={ffn}",
        f"vocab={vocab}",
        f"rope_theta={config.get('rope_theta', 10000.0)}",
        f"rms_eps={config.get('rms_norm_eps', 1e-5)}",
    ]) + "\n"
    (out_dir / "model_config.txt").write_text(config_text)

    total_params = written.get("embed_tokens", 0)
    for name, count in written.items():
        if name != "embed_tokens":
            total_params += count
    print(f"exported tensors: {sorted(written)}")
    print(f"total parameters: {total_params:,}")
    print(f"fp32 size: {total_params * 4 / 1e6:.1f} MB")
    print(f"output: {out_dir}")


if __name__ == "__main__":
    main()
