"""Test suite for the Zynq-7020 MiniMind2-Small setup.

Run with:
    $HOME/minimind-local/.venv/bin/python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from run_prompt import (  # noqa: E402
    build_prompt, check_repetition, load_tokenizer, run_engine, verify
)

class RepetitionTests(unittest.TestCase):
    def test_detects_identical_lines(self):
        text = "\n".join(["这是一句话。"] * 6)
        self.assertIsNotNone(check_repetition(text))

    def test_detects_repeated_fragment(self):
        self.assertIsNotNone(check_repetition("重复内容重复内容重复内容重复内容重复内容重复内容重复内容"))

    def test_accepts_short_normal_text(self):
        self.assertIsNone(check_repetition("光合作用是植物利用光能的过程。"))

    def test_accepts_normal_text(self):
        self.assertIsNone(check_repetition("光合作用是植物利用光能的过程。"))

    def test_empty_output_is_reported(self):
        self.assertIsNotNone(check_repetition("   "))


class VerifyTests(unittest.TestCase):
    def test_exact_match_is_reported(self):
        passed, problems = verify([1, 2, 3], [1, 2, 3], "正常的回复内容。")
        self.assertTrue(passed)
        self.assertIn("與參考實作完全一致", problems)

    def test_mismatch_reports_agreement_ratio(self):
        passed, problems = verify([1, 9, 9], [1, 2, 3], "内容")
        self.assertFalse(passed)
        self.assertTrue(any("一致度" in p for p in problems))

    def test_empty_reply_is_flagged(self):
        passed, problems = verify([1], [1], "")
        self.assertFalse(passed)
        self.assertTrue(any("空" in p for p in problems))

    def test_extra_tokens_fail_verification(self):
        passed, _ = verify([1, 2, 3], [1, 2], "有效回答")
        self.assertFalse(passed)


class PromptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tokenizer = load_tokenizer()

    def test_chat_template_wraps_user_turn(self):
        ids = build_prompt(self.tokenizer, "你好", [])
        decoded = self.tokenizer.decode(ids)
        self.assertIn("你好", decoded)
        self.assertIn("assistant", decoded)
        # The template must end with a generation prompt for the model.
        self.assertTrue(decoded.rstrip().endswith("assistant"),
                        f"unexpected tail: {decoded[-40:]!r}")
    def test_history_is_included(self):
        history = [{"role": "user", "content": "第一句"},
                    {"role": "assistant", "content": "回答"}]
        ids = build_prompt(self.tokenizer, "第二句", history)
        decoded = self.tokenizer.decode(ids)
        self.assertIn("第一句", decoded)
        self.assertIn("第二句", decoded)


class EngineTests(unittest.TestCase):
    """These exercise the real engine inside the build container."""

    @classmethod
    def setUpClass(cls):
        cls.tokenizer = load_tokenizer()

    def test_host_engine_generates_tokens(self):
        ids = run_engine("build/minimind_host", [1, 85, 736], 8, use_arm=False)
        self.assertEqual(len(ids), 8)
        self.assertTrue(all(0 <= t < 6400 for t in ids))

    def test_arm_engine_matches_host_engine(self):
        host = run_engine("build/minimind_host", [1, 85], 6, use_arm=False)
        arm = run_engine("build/minimind_arm", [1, 85], 6, use_arm=True)
        self.assertEqual(host, arm)


class WeightTests(unittest.TestCase):
    def test_all_expected_tensors_exist(self):
        weights = ROOT / "weights"
        for name in ("embed_tokens", "final_norm", "attn_norm", "attn_q", "attn_k",
                     "attn_v", "attn_o", "mlp_norm", "mlp_gate", "mlp_up",
                     "mlp_down", "model_config.txt"):
            self.assertTrue((weights / f"{name}.bin" if name != "model_config.txt"
                             else weights / name).exists(), f"missing {name}")

    def test_config_matches_the_hub_model(self):
        config = (ROOT / "weights/model_config.txt").read_text()
        self.assertIn("hidden=512", config)
        self.assertIn("n_layers=8", config)
        self.assertIn("n_kv_heads=2", config)
        self.assertIn("vocab=6400", config)
        self.assertIn("rope_theta=1000000", config)


if __name__ == "__main__":
    unittest.main()
