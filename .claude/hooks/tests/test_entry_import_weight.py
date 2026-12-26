"""フックの入口を読み込んだだけでは、重い部品（頁を組む部品・画像の道具）を読まないことを確かめる。

依頼を受けたときのフックは、検品も頁の組み立ても行わない。入口が重い部品まで読むと、
毎回の依頼の待ちが伸び、上限を超えると指示文が黙って欠ける。
"""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parents[1]

PROBE = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "import visual.entrypoint as e; "
    "heavy = [m for m in ('visual.render_components', 'visual.artifact_inspection', 'visual.images', 'PIL') "
    "if m in sys.modules]; "
    "print(','.join(heavy)); "
    "print(callable(e.inspect_artifact_html))"
)

PROBE_CALL = (
    "import sys; sys.path.insert(0, sys.argv[1]); "
    "import visual.receipts as r; "
    "out = r.inspect_artifact_html('<!doctype html><html><body></body></html>', "
    "required_components=(), glossary_entries={}); "
    "print('visual.artifact_inspection' in sys.modules); "
    "print(type(out).__name__)"
)


def _run(code: str) -> list[str]:
    env = dict(os.environ, PYTHONUTF8="1")
    done = subprocess.run(
        [sys.executable, "-B", "-c", code, str(HOOKS_DIR)],
        capture_output=True, text=True, encoding="utf-8", env=env, timeout=60,
    )
    if done.returncode != 0:
        raise AssertionError(done.stderr[-800:])
    return done.stdout.splitlines()


class EntryImportWeightTests(unittest.TestCase):
    def test_importing_the_entry_does_not_load_the_page_builder_or_the_image_tools(self):
        lines = _run(PROBE)

        self.assertEqual(lines[0], "", "入口の読み込みだけで重い部品を読んでいる: %s" % lines[0])
        self.assertEqual(lines[1], "True")

    def test_the_inspection_still_runs_when_it_is_called(self):
        lines = _run(PROBE_CALL)

        self.assertEqual(lines[0], "True", "呼んだときには検品の部品を読み込む")
        self.assertEqual(lines[1], "ArtifactInspection", "検品の結果が返る")


if __name__ == "__main__":
    unittest.main()
