"""文中の [[pic:鍵]]＝資料の画像をホバーで出す印の回帰検査（2026-10-31・利用者の指摘「スクショは基本的にホバーに移して」）。

頁の hover_images に登録した画像だけを、頁の末尾に1枚ずつ埋める。本文には画像を並べず、語に印を付ける。
登録の無い鍵は語だけ出す（壊れた印を出さない）。同じ画像を何度指しても、埋めるのは1回。
"""
from __future__ import annotations

import base64
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parents[1]
if str(HOOKS_DIR) not in sys.path:
    sys.path.insert(0, str(HOOKS_DIR))

from visual.artifact_inspection import inspect_artifact_html
from visual.contracts import ExplanationPlan
from visual.render_components import render_components

# 1×1 の PNG（白）
PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC"
)


def _plan(*components: str) -> ExplanationPlan:
    return ExplanationPlan(
        audience="project_novice",
        depth="deep",
        components=tuple(components),
        reason_codes=(),
        provisional=False,
        should_continue=False,
        delivery="local_html",
        publish_policy="never",
    )


class HoverImageTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.png = Path(self.tmp.name) / "slide-4.png"
        self.png.write_bytes(PNG_1PX)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _render(self, text: str) -> str:
        return render_components(
            _plan("walkthrough"),
            title="画像のホバー",
            content={
                "hover_images": {"s4": {"path": str(self.png), "caption": "資料のスライド4"}},
                "walkthrough": text,
            },
        )

    def test_marks_the_word_and_embeds_the_image_once_at_the_end(self):
        html = self._render("根拠は [[pic:s4:p.4]] と [[pic:s4:p4]] にある。")
        self.assertEqual(html.count('class="hv"'), 2)
        self.assertIn('data-hv="s4"', html)
        self.assertEqual(html.count('class="hv-item"'), 1, "同じ画像は1回だけ埋める")
        self.assertIn('data-hv-img="s4"', html)
        self.assertIn("data:image/", html)
        # 本文の節の中には画像を並べない（末尾の置き場だけ）
        body = html.split('<div class="hv-store"', 1)[0]
        self.assertNotIn("<img", body)

    def test_unknown_key_prints_only_the_word(self):
        html = self._render("根拠は [[pic:s9:p.9]] にある。")
        self.assertNotIn('class="hv"', html)
        self.assertNotIn('<div class="hv-store"', html)
        self.assertIn("p.9", html)

    def test_page_without_marks_has_no_store(self):
        html = self._render("画像の印は無い。")
        self.assertNotIn('<div class="hv-store"', html)

    def test_page_with_marks_passes_inspection(self):
        html = self._render("根拠は [[pic:s4:p.4]] にある。")
        result = inspect_artifact_html(html, required_components=("walkthrough",), glossary_entries={})
        self.assertEqual(result.missing_components, ())
        self.assertEqual(result.errors, ())


class HoverImagePageLimitTests(unittest.TestCase):
    """頁の定義で、ホバーの画像1枚の大きさの上限を下げられる（枚数の多い資料の頁が公開の上限を超えないように）。"""

    def setUp(self) -> None:
        try:
            from PIL import Image
        except ImportError:  # 画像の道具が無い環境では確かめられない
            self.skipTest("Pillow が無い")
        import random

        self.tmp = tempfile.TemporaryDirectory()
        self.png = Path(self.tmp.name) / "noisy.png"
        rnd = random.Random(7)
        # 圧縮しにくい絵（乱数の点）＝既定の上限いっぱいまで大きくなる
        img = Image.frombytes("RGB", (1400, 900), bytes(rnd.getrandbits(8) for _ in range(1400 * 900 * 3)))
        img.save(self.png)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _render(self, **extra: object) -> str:
        content = {
            "hover_images": {"s1": {"path": str(self.png), "caption": "資料のスライド1"}},
            "walkthrough": "数は [[pic:s1:p.1]] にある。",
        }
        content.update(extra)
        return render_components(_plan("walkthrough"), title="画像のホバー", content=content)

    def test_a_smaller_page_limit_makes_the_embedded_image_smaller(self):
        default = self._render()
        small = self._render(hover_image_max_bytes=30_000, hover_image_max_width=480)

        self.assertIn('data-hv-img="s1"', small)
        self.assertLess(len(small), len(default) - 60_000)

    def test_the_page_limit_cannot_raise_the_default_and_bad_values_are_ignored(self):
        default = self._render()

        self.assertEqual(len(self._render(hover_image_max_bytes=9_000_000, hover_image_max_width=4000)), len(default))
        self.assertEqual(len(self._render(hover_image_max_bytes="小さく", hover_image_max_width=True)), len(default))

    def test_the_limit_does_not_leak_into_the_next_page(self):
        self._render(hover_image_max_bytes=30_000, hover_image_max_width=480)
        default_again = self._render()

        self.assertEqual(len(default_again), len(self._render()))
        self.assertGreater(len(default_again), len(self._render(hover_image_max_bytes=30_000)) + 60_000)


class WarnColorContrastTests(unittest.TestCase):
    """注意の色は、薄い背景の上の小さな字でも、読みやすさの基準（比 4.5）を超える。"""

    @staticmethod
    def _luminance(hex_color: str) -> float:
        channels = []
        for i in (1, 3, 5):
            c = int(hex_color[i:i + 2], 16) / 255.0
            channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    def test_warn_text_on_the_soft_warn_background_meets_the_small_text_ratio(self):
        import re

        html = render_components(_plan("walkthrough"), title="色", content={"walkthrough": "本文"})
        light = html[html.index(':root[data-theme="light"]'):]
        warn = re.search(r"--warn:(#[0-9A-Fa-f]{6})", light).group(1)
        soft = re.search(r"--warn-soft:(#[0-9A-Fa-f]{6})", light).group(1)
        hi, lo = sorted((self._luminance(warn), self._luminance(soft)), reverse=True)

        self.assertGreaterEqual((hi + 0.05) / (lo + 0.05), 4.5)

if __name__ == "__main__":
    unittest.main()
