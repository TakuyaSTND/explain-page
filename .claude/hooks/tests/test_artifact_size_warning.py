"""公開用の頁の大きさを、組んだ時点で公開の上限と比べて知らせる。

何を守るか＝
  ①上限を超えた頁には、強い警告の行が1行出る（大きさ・上限・割合が読める）。
  ②上限の8割を超えた頁には、近いことを知らせる行が出る。
  ③十分小さい頁には何も出ない。
  ④上限は、プロジェクトの設定（visual-hook-policy.json の max_artifact_bytes）から読む。
    設定が無い・壊れているときも、結果の表示を止めない（既定の値を返す）。
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS_DIR = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = HOOKS_DIR.parent / "scripts"
for _entry in (str(HOOKS_DIR), str(SCRIPTS_DIR)):
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import render_page as rp  # noqa: E402

LIMIT = 4_194_304


class ArtifactSizeLinesTests(unittest.TestCase):
    def test_a_page_over_the_limit_gets_one_strong_warning(self):
        lines = rp.artifact_size_lines(5_500_000, LIMIT)

        self.assertEqual(len(lines), 1)
        self.assertIn("公開の上限を超えている", lines[0])
        self.assertIn("5500000", lines[0])
        self.assertIn("4194304", lines[0])
        self.assertIn("131%", lines[0])

    def test_a_page_near_the_limit_gets_a_note(self):
        lines = rp.artifact_size_lines(3_600_000, LIMIT)

        self.assertEqual(len(lines), 1)
        self.assertIn("公開の上限に近い", lines[0])
        self.assertNotIn("超えている", lines[0])

    def test_a_small_page_gets_nothing(self):
        self.assertEqual(rp.artifact_size_lines(160_000, LIMIT), [])
        self.assertEqual(rp.artifact_size_lines(int(LIMIT * 0.8), LIMIT), [])

    def test_a_missing_limit_gets_nothing(self):
        self.assertEqual(rp.artifact_size_lines(5_500_000, 0), [])
        self.assertEqual(rp.artifact_size_lines(5_500_000, None), [])


class ArtifactByteLimitTests(unittest.TestCase):
    def _project(self, policy_text):
        root = Path(tempfile.mkdtemp(prefix="size-limit-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        (root / ".claude").mkdir()
        if policy_text is not None:
            (root / ".claude" / "visual-hook-policy.json").write_text(policy_text, encoding="utf-8")
        return root

    def test_the_limit_comes_from_the_project_policy(self):
        root = self._project(json.dumps({"schema_version": 1, "enabled": True, "max_artifact_bytes": 1000}))

        self.assertEqual(rp.artifact_byte_limit(root), 1000)

    def test_this_repository_reads_its_own_policy_file(self):
        repo_root = HOOKS_DIR.parent.parent
        policy_path = repo_root / ".claude" / "visual-hook-policy.json"
        if not policy_path.is_file():
            self.skipTest("このリポジトリに設定のファイルが無い")
        expected = json.loads(policy_path.read_text(encoding="utf-8")).get("max_artifact_bytes")
        if not isinstance(expected, int):
            self.skipTest("設定のファイルに上限の値が無い")

        self.assertEqual(rp.artifact_byte_limit(repo_root), expected)

    def test_a_missing_or_broken_policy_falls_back_without_raising(self):
        for text in (None, "{ broken"):
            root = self._project(text)

            self.assertGreater(rp.artifact_byte_limit(root), 0)


if __name__ == "__main__":
    unittest.main()
