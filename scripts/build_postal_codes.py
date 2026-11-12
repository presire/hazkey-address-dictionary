#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""日本郵便の utf_ken_all から郵便番号辞書 (PostalCode/postal_codes.tsv) を生成する。

入力: 日本郵便の utf_ken_all.zip、または展開済みの utf_ken_all.csv (UTF-8)。
出力: 「7桁の郵便番号<TAB>住所」の TSV。番号順の安定ソート、番号と住所の重複なし、
      末尾改行あり、UTF-8。

町域の整形は Mozc の dictionary/gen_zip_code_seed.py — ParseTownName
(google/mozc@a4541df) と同じ順序・条件に従う。NFKC 正規化はしない (全角のまま)。
ダウンロードは行わない。入力は呼び出し側が用意する。

usage:
  python3 scripts/build_postal_codes.py /tmp/opencode/utf_ken_all.zip
  python3 scripts/build_postal_codes.py /tmp/opencode/utf_ken_all.csv \
      --output PostalCode/postal_codes.tsv
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Final

# utf_ken_all.zip に含まれる CSV の名前
CSV_MEMBER_NAME: Final = "utf_ken_all.csv"

# 郵便番号の桁数
ZIP_CODE_LENGTH: Final = 7

# 全角の開き括弧・閉じ括弧
FULLWIDTH_OPEN_PAREN: Final = "（"
FULLWIDTH_CLOSE_PAREN: Final = "）"


class PostalCodeBuildError(Exception):
    """入力データが不正で生成を継続できないことを表す。"""


def can_parse_address(address: str) -> bool:
    """Mozc の CanParseAddress と同じ判定を返す。

    全角の開き括弧があるときだけ、全角の閉じ括弧を要求する。
    閉じ括弧だけがある住所や、括弧のない住所は受け入れる。
    """
    return (
        FULLWIDTH_OPEN_PAREN not in address
        or FULLWIDTH_CLOSE_PAREN in address
    )


def parse_town_name(level3: str) -> list[str]:
    """町域を Mozc の ParseTownName と同じ規則で住所候補へ展開する。

    上から順に適用し、該当した段で結果を返す。
    例外の町域は括弧の検査より先に返すため、閉じていない括弧を含んでいても失敗しない。
    """
    # 例外的な町域は町域なしとして扱う。
    # 中津市の次に番地がくる場合 / 渡名喜村一円 /
    # 琴平町の次に４２７番地以降がくる場合（川西）など。
    if (
        "以下に掲載がない場合" in level3
        or "がくる場合" in level3
        or level3.endswith("村一円")
    ):
        return [""]

    if not can_parse_address(level3):
        raise PostalCodeBuildError(f"括弧が閉じていない町域: {level3}")

    # 括弧内の補足 (ビル名・「次のビルを除く」など) を最長一致で取り除く。
    town = re.sub("（.*）", "", level3, flags=re.UNICODE)

    # 地割は接頭部分だけを使う (○○第１地割、○○１地割、...)。
    # 先頭に固定し、\d は Unicode の数字 (全角数字を含む) として扱う。
    chiwari_match = re.match(r"(\D*?)第?\d+地割.*", town, flags=re.UNICODE)
    if chiwari_match:
        return [chiwari_match.group(1)]

    # 「、」区切りは直前の「町」までを接頭辞として各要素へ付け直す。
    # 例: 本町甲、乙 -> 本町甲 / 本町乙
    chou_match = re.match(r"(.*町)?(.*)", town, flags=re.UNICODE)
    if chou_match:
        chou = chou_match.group(1) or ""
        rests = chou_match.group(2)
        return [chou + rest for rest in rests.split("、")]

    return [town]


def read_csv_text(input_path: Path) -> str:
    """zip または CSV から utf_ken_all の本文を UTF-8 として読み出す。"""
    if input_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(input_path) as archive:
            members = [
                name
                for name in archive.namelist()
                if Path(name).name == CSV_MEMBER_NAME
            ]
            if not members:
                raise PostalCodeBuildError(
                    f"{CSV_MEMBER_NAME} が zip に含まれていません: {input_path}"
                )
            return archive.read(members[0]).decode("utf-8-sig")
    return input_path.read_text(encoding="utf-8-sig")


def iter_rows(text: str) -> Iterator[list[str]]:
    """CSV 本文を行ごとに返す。空行は読み飛ばす。"""
    for row in csv.reader(io.StringIO(text), strict=True):
        if not row:
            continue
        if len(row) < 9:
            raise PostalCodeBuildError(f"列数が足りない行: {row!r}")
        yield row


def build_entries(rows: Iterable[Sequence[str]]) -> list[tuple[str, str]]:
    """CSV の行から (郵便番号, 住所) の一覧を作る。

    同じ郵便番号・同じ住所は最初の出現だけを残し、最後に番号で安定ソートする。
    同じ番号の町域は元データの出現順を保つ。
    """
    entries: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    for row in rows:
        zip_code = row[2]
        if len(zip_code) != ZIP_CODE_LENGTH or not all(
            "0" <= char <= "9" for char in zip_code
        ):
            raise PostalCodeBuildError(f"郵便番号が7桁の数字ではない: {zip_code!r}")

        address_prefix = row[6] + row[7]
        for town in parse_town_name(row[8]):
            entry = (zip_code, address_prefix + town)
            if entry in seen:
                continue
            seen.add(entry)
            entries.append(entry)

    # Python の sort は安定なので、同じ番号の中では出現順が保たれる。
    entries.sort(key=lambda entry: entry[0])
    return entries


def render_tsv(entries: Iterable[tuple[str, str]]) -> str:
    """(郵便番号, 住所) の一覧を TSV の文字列にする。"""
    return "".join(f"{zip_code}\t{address}\n" for zip_code, address in entries)


def default_output_path() -> Path:
    """リポジトリ内の既定の出力先を返す。"""
    return Path(__file__).resolve().parents[1] / "PostalCode" / "postal_codes.tsv"


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """コマンドライン引数を解釈する。"""
    parser = argparse.ArgumentParser(
        description="日本郵便の utf_ken_all から郵便番号辞書を生成する。"
    )
    parser.add_argument(
        "input",
        type=Path,
        help="utf_ken_all.zip または展開済みの utf_ken_all.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=default_output_path(),
        help="出力する TSV のパス (既定: PostalCode/postal_codes.tsv)",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """生成スクリプトの入口。"""
    args = parse_args(argv)
    try:
        text = read_csv_text(args.input)
        entries = build_entries(iter_rows(text))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8", newline="\n") as output:
            output.write(render_tsv(entries))
    except PostalCodeBuildError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except (OSError, UnicodeDecodeError, zipfile.BadZipFile, csv.Error) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(f"{len(entries)} 件を {args.output} に書き出しました")
    return 0


if __name__ == "__main__":
    sys.exit(main())
