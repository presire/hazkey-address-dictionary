#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_postal_codes.py の町域整形と TSV 生成のテスト。

実行:
  cd hazkey-address-dictionary/scripts
  python3 -m unittest
"""

from __future__ import annotations

import contextlib
import csv
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

# scripts/ をそのまま import できるようにする
sys.path.insert(0, str(Path(__file__).resolve().parent))

import build_postal_codes as builder


def csv_text(rows: list[list[str]]) -> str:
    """CSV の行から utf_ken_all と同じ形式の本文を作る。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerows(rows)
    return buffer.getvalue()


def csv_row(zip_code: str, prefecture: str, city: str, town: str) -> list[str]:
    """utf_ken_all の1行 (15列) を作る。"""
    return [
        "01101",
        "060  ",
        zip_code,
        "ヨミ",
        "ヨミ",
        "ヨミ",
        prefecture,
        city,
        town,
        "0",
        "0",
        "0",
        "0",
        "0",
        "0",
    ]


class ParseTownNameTests(unittest.TestCase):
    """Mozc の ParseTownName と同じ町域整形を固定する。"""

    def assert_towns(self, town: str, expected: list[str]) -> None:
        self.assertEqual(builder.parse_town_name(town), expected)

    def test_exceptional_towns_are_empty(self) -> None:
        # 例外の町域は町域なしになり、住所は都道府県+市区町村だけになる。
        self.assert_towns("以下に掲載がない場合", [""])
        self.assert_towns("琴平町の次に４２７番地以降がくる場合（川西）", [""])
        self.assert_towns("渡名喜村一円", [""])
        # 「一円」全般ではなく「村一円」だけが例外。
        self.assert_towns("○○一円", ["○○一円"])

    def test_exceptional_town_bypasses_bracket_check(self) -> None:
        # 例外は括弧の検査より先に返るため、閉じていない括弧でも失敗しない。
        self.assert_towns("以下に掲載がない場合（", [""])

    def test_parentheses_are_removed_greedily(self) -> None:
        self.assert_towns("（その他）", [""])
        self.assert_towns("町名（次のビルを除く）", ["町名"])
        self.assert_towns("ビル名（地階・階層不明）", ["ビル名"])
        self.assert_towns("ビル名（１階）", ["ビル名"])
        # 最長一致なので、複数の括弧は最初の開きから最後の閉じまでが消える。
        self.assert_towns("町名（Ａ）（Ｂ）", ["町名"])
        self.assert_towns("町名（Ａ）あと（Ｂ）", ["町名"])

    def test_unclosed_parentheses_are_rejected(self) -> None:
        with self.assertRaises(builder.PostalCodeBuildError):
            builder.parse_town_name("町名（次のビル")
        # Mozc と同じく、閉じ括弧だけの住所は受け入れる。
        self.assert_towns("町名）", ["町名）"])

    def test_chiwari_uses_only_the_prefix(self) -> None:
        self.assert_towns("○○第１地割", ["○○"])
        self.assert_towns("○○１地割、○○２地割", ["○○"])
        # 正規表現は先頭に固定されている。
        self.assert_towns("第１地割", [""])
        self.assert_towns("あ第１地割い", ["あ"])
        # 地割でなければ「、」分割へ進む。
        self.assert_towns("あい地割", ["あい地割"])

    def test_comma_list_uses_the_last_machi_prefix(self) -> None:
        self.assert_towns("本町甲、乙", ["本町甲", "本町乙"])
        self.assert_towns("甲、乙", ["甲", "乙"])
        # 接頭辞の町は最長一致で選ばれる (最後の「町」まで)。
        self.assert_towns(
            "本町甲、乙町丙、丁",
            ["本町甲、乙町丙", "本町甲、乙町丁"],
        )


class BuildEntriesTests(unittest.TestCase):
    """TSV 全体の番号順・重複除去・出現順を固定する。"""

    def fixture_rows(self) -> list[list[str]]:
        return [
            csv_row("1000002", "東京都", "千代田区", "皇居外苑"),
            csv_row("1000001", "東京都", "千代田区", "千代田"),
            # 同じ番号・同じ住所の重複は最初の1件だけ残す。
            csv_row("1000001", "東京都", "千代田区", "千代田"),
            csv_row("1000003", "東京都", "千代田区", "本町甲、乙"),
            csv_row("0600000", "北海道", "札幌市中央区", "以下に掲載がない場合"),
            # NFKC 正規化をしないので全角数字はそのまま残る。
            csv_row("1000004", "東京都", "千代田区", "北７条西"),
            # 同じ番号の中では、住所の辞書順ではなく元データの出現順を保つ。
            csv_row("1000005", "東京都", "千代田区", "ろ町"),
            csv_row("1000005", "東京都", "千代田区", "い町"),
            csv_row("1000002", "東京都", "千代田区", "皇居外苑"),
        ]

    def expected_tsv(self) -> str:
        return (
            "0600000\t北海道札幌市中央区\n"
            "1000001\t東京都千代田区千代田\n"
            "1000002\t東京都千代田区皇居外苑\n"
            "1000003\t東京都千代田区本町甲\n"
            "1000003\t東京都千代田区本町乙\n"
            "1000004\t東京都千代田区北７条西\n"
            "1000005\t東京都千代田区ろ町\n"
            "1000005\t東京都千代田区い町\n"
        )

    def test_build_entries_sorts_dedupes_and_keeps_input_order(self) -> None:
        csv_body = csv_text(self.fixture_rows())
        entries = builder.build_entries(builder.iter_rows(csv_body))
        self.assertEqual(builder.render_tsv(entries), self.expected_tsv())

    def test_same_input_produces_same_output(self) -> None:
        csv_body = csv_text(self.fixture_rows())
        first = builder.render_tsv(
            builder.build_entries(builder.iter_rows(csv_body))
        )
        second = builder.render_tsv(
            builder.build_entries(builder.iter_rows(csv_body))
        )
        self.assertEqual(first, second)


class BuildScriptTests(unittest.TestCase):
    """入力形式 (CSV / zip) と失敗時の挙動を固定する。"""

    def run_main(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exit_code = builder.main(argv)
        return exit_code, stdout.getvalue(), stderr.getvalue()

    def test_csv_input_writes_tsv(self) -> None:
        fixture = BuildEntriesTests()
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            csv_path = root / "utf_ken_all.csv"
            csv_path.write_text(csv_text(fixture.fixture_rows()), encoding="utf-8")
            output_path = root / "PostalCode" / "postal_codes.tsv"

            exit_code, _, _ = self.run_main(
                [str(csv_path), "--output", str(output_path)]
            )

            self.assertEqual(exit_code, 0)
            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                fixture.expected_tsv(),
            )

    def test_zip_input_writes_tsv(self) -> None:
        fixture = BuildEntriesTests()
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            zip_path = root / "utf_ken_all.zip"
            with zipfile.ZipFile(zip_path, "w") as archive:
                archive.writestr(
                    builder.CSV_MEMBER_NAME,
                    csv_text(fixture.fixture_rows()),
                )
            output_path = root / "postal_codes.tsv"

            exit_code, _, _ = self.run_main(
                [str(zip_path), "--output", str(output_path)]
            )

            self.assertEqual(exit_code, 0)
            self.assertEqual(
                output_path.read_text(encoding="utf-8"),
                fixture.expected_tsv(),
            )

    def test_unclosed_bracket_fails_generation_without_output(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            csv_path = root / "utf_ken_all.csv"
            csv_path.write_text(
                csv_text(
                    [csv_row("1000001", "東京都", "千代田区", "町名（次のビル")]
                ),
                encoding="utf-8",
            )
            output_path = root / "postal_codes.tsv"

            exit_code, _, stderr = self.run_main(
                [str(csv_path), "--output", str(output_path)]
            )

            self.assertEqual(exit_code, 1)
            self.assertIn("括弧が閉じていない町域", stderr)
            self.assertFalse(output_path.exists())


if __name__ == "__main__":
    unittest.main()
