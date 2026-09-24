# hazkey-address-dictionary

[hazkey-community](https://github.com/presire/hazkey-community) の住所辞書アセットです。
日本全国の地名 (都道府県・郡・市区町村・町域/大字) のうち、**変換エンジン単体では一発変換できないもの**だけを収録します。

hazkey-server は、この辞書を AzooKeyKanaKanjiConverter の
**読み取り専用の補助 LOUDS 辞書 (supplemental dictionary)** として読み込みます。
システム辞書 (`azooKey_dictionary_storage`) の内容は変更しません。

## 構成

```
data/address_entries.tsv          ソース (読み<TAB>表記、カタカナ、47,934件)
AddressDictionary/louds/
  charID.chid                     照合用スタンプ (後述)
  [XXXX].louds / .loudschars2     先頭カナ別シャード
  [XXXX]N.loudstxt3               エントリ本体
```

`AddressDictionary/` は `/usr/share/hazkey-community/AddressDictionary` にインストールされます。
環境変数 `HAZKEY_ADDRESS_DICTIONARY` で別のディレクトリを指定できます。
(指定した場合はその値だけを使い、実在するディレクトリでなければ住所辞書を無効にします)

## 収録基準

**厳格 N-best**: 権威読み付きの候補を supplemental 抜きの base converter に通し、
補正なしの単回変換 (`N_best=30`、誤り訂正なし、学習なし、Zenzai off) で
**候補一覧のどこにも正しい表記が出ないものだけ**を収録します。
一発変換できる地名は、難読であっても収録しません。読みは推測しません。

選別時の base converter は `presire/AzooKeyKanaKanjiConverter@ac4817c` +
`azooKey_dictionary_storage@4d41852` です。

各エントリは CID `地名一般 = 1293` (`lcid = rcid = 1293`)、MID `一般 = 501`、
スコア `-15.5` を持ちます (`DicdataStore.threshold = -17` を下回らせない)。
新規 CID / MID は追加しません。

## charID.chid 照合スタンプ

補助辞書はシステム辞書と `charID.chid` (文字→ID の対応表) を共有します。
LOUDS のノード index はこの対応表に依存するため、
**ビルド時と実行時で対応表が異なると、まったく無関係な語が引かれます**。

`AddressDictionary/louds/charID.chid` は、ビルドに用いたシステム辞書の
`charID.chid` と同一内容のコピーです。`DicdataStore` は起動時にこれを
システム辞書側と突き合わせ、一致しなければ**住所辞書のみを無効化**します
(通常変換は継続します)。ディレクトリ欠落・シャード破損時も同様に縮退します。

## 再生成

`data/address_entries.tsv` またはシステム辞書を更新した場合は、
hazkey-community 側の drift テストを再生成モードで実行します。

```sh
cd hazkey-community/hazkey-server
HAZKEY_ADDRESS_DICTIONARY_REGENERATE=1 \
  swift test --traits ZenzaiSupport --filter AddressDictionaryBuildTests
```

再生成モードなしで同じテストを実行すると、commit 済みの LOUDS が
TSV からの新規ビルドとバイト一致するかを検査します (CI のドリフト検査)。
難読判定 (上記の N-best 選別) は CI では実行しません。

## データ出典

町域・市区町村の読みは、日本郵便の郵便番号データ (UTF-8版 `utf_ken_all.zip`、2026-08-31 更新) に由来します。

- https://www.post.japanpost.jp/service/search/zipcode/download/utf/zip/utf_ken_all.zip

日本郵便は郵便番号データについて著作権を主張しておらず、自由な再配布を認めています。

## ライセンス

収録データは上記の通り著作権の主張がない公的データに由来します。
本リポジトリのビルドスクリプト・ドキュメント部分は、hazkey-community 本体と同じ
[MIT License](https://github.com/presire/hazkey-community/blob/main/LICENSE) に従います。
