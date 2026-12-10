# hazkey-address-dictionary

[hazkey-community](https://github.com/presire/hazkey-community)の住所辞書アセットです。  
日本全国の地名 (都道府県・郡・市区町村・町域/大字) のうち、**変換エンジン単体では一発変換できないもの**のみを収録します。  

hazkey-community-serverは、この辞書を、AzooKeyKanaKanjiConverterの**読み取り専用の補助LOUDS辞書**として読み込みます。  
システム辞書 (`azooKey_dictionary_storage`) の内容は変更しません。  

## 構成

```
hazkey-address-dictionary/
├── README.md                        # 本ファイル
├── data/
│   └── address_entries.tsv          # ソース (読み<TAB>表記、カタカナ、48,012件)
├── scripts/
│   ├── build_postal_codes.py        # 郵便番号辞書の生成スクリプト
│   └── test_build_postal_codes.py   # 生成スクリプトのテスト (python3 -m unittest)
├── PostalCode/
│   └── postal_codes.tsv             # 郵便番号辞書 (7桁の郵便番号<TAB>住所、124,199件)
└── AddressDictionary/
    └── louds/                       # 生成済み辞書 (インストール対象)
        ├── charID.chid              # 照合用スタンプ (後述)
        ├── [XXXX].louds             # 先頭カナ別シャード
        ├── [XXXX].loudschars2       # 同シャードの文字テーブル
        └── [XXXX]N.loudstxt3        # エントリ本体 (N：分割番号)
```

`AddressDictionary/`は、`/usr/share/hazkey-community/AddressDictionary`にインストールされます。  
環境変数`HAZKEY_ADDRESS_DICTIONARY`で別のディレクトリを指定できます。  
(指定した場合はその値のみを使用して、実在するディレクトリでなければ住所辞書を無効にします)  

## 収録基準

**厳格N-best**:  
権威読み付きの候補を、補助辞書を一切使わない変換エンジン (AzooKeyKanaKanjiConverterとシステム辞書のみ) に通し、  
補正なしの単回変換 (`N_best=30`、誤り訂正なし、学習なし、Zenzai無効時) で**候補一覧のどこにも正しい表記が出ないもの**のみを収録します。  

一発変換できる地名は、難読であっても収録しません。  
また、読みは推測しません。  

選別に使用する変換エンジン (システム辞書のみ) は、  
`presire/AzooKeyKanaKanjiConverter@ac4817c` + `azooKey_dictionary_storage@4d41852`です。  
(追加した難読地名78件は`presire/AzooKeyKanaKanjiConverter@b603d7f` + `azooKey_dictionary_storage@b96b783`で同じ基準により選別)  

各エントリはCID `地名一般 = 1293` (`lcid = rcid = 1293`)、MID `一般 = 501`、スコア `-15.5` を持ちます。  
(`DicdataStore.threshold = -17`を下回らせない)  
新規CID / MIDは追加しません。  

## charID.chid照合スタンプ

補助辞書は、システム辞書と`charID.chid` (文字 → IDの対応表) を共有します。  
LOUDSのノードインデックスはこの対応表に依存するため、**ビルド時と実行時で対応表が異なる場合は、全く無関係な語が引かれます**。  

`AddressDictionary/louds/charID.chid`は、ビルドに用いたシステム辞書の`charID.chid`と同一内容のコピーです。  
`DicdataStore`は、起動時にこれをシステム辞書側と突き合わせ、一致しなければ**住所辞書のみを無効化**します。(通常変換は継続)  

ディレクトリ欠落・シャード破損時も同様に縮退します。  

## 郵便番号辞書

`PostalCode/postal_codes.tsv`は、郵便番号から住所 (都道府県・市区町村・町域) を引くための辞書データです。  
1行1レコードのUTF-8テキストで、`7桁の郵便番号<TAB>住所`の2列を持ちます。  

同じ郵便番号に複数の町域がある場合は、複数行になります。  

行は郵便番号の昇順で、同じ郵便番号の中では公式データの出現順を保ちます。  
重複する (郵便番号, 住所) は、1行にまとめます。  

町域は、Mozcの `ParseTownName` (`google/mozc@a4541df`、`dictionary/gen_zip_code_seed.py`) と同じ規則で整形します。  

- `以下に掲載がない場合`・`がくる場合`・`○○村一円`は、例外として住所から除く。(括弧の検査より先に判定する)  
- 全角の開き括弧`（`があり、全角の閉じ括弧`）`がない行は、不正として拒否する。
- `（...）`は貪欲に除去する。  
  (`町名（次のビルを除く）` → `町名`、`ビル名（地階・階層不明）` → `ビル名`)  
- `○○第１地割`のような地割は、先頭の町名だけを残す。  
- `本町甲、乙`のような列挙は、直前の`町`で終わる部分を各要素に補って分割する。(`本町甲` / `本町乙`)  

NFKC正規化は行わず、全角数字を含む公式データの表記をそのまま保持します。  
入力の行順・ロケールに依存せず、同じ入力からは常に同じ出力が得られます。  

### 郵便番号辞書の再生成

公式の`utf_ken_all.zip` (UTF-8版、2026-10-30更新) を用意して、次を実行します。  
ビルドスクリプトは入力の取得 (ダウンロード) を行いません。  

```sh
cd hazkey-address-dictionary/scripts
python3 build_postal_codes.py /path/to/utf_ken_all.zip
```

出力先は、デフォルトで`../PostalCode/postal_codes.tsv`です。  
`--output`オプションで変更できます。  
また、CSVを展開済みの場合は、`utf_ken_all.csv`をそのまま入力できます。  

テストは標準ライブラリの`unittest`で実行します。  

```sh
cd hazkey-address-dictionary/scripts
python3 -m unittest -v
```

## 再生成

`data/address_entries.tsv`またはシステム辞書を更新した場合は、hazkey-community側のドリフトテストを再生成モードで実行します。  
以下は、hazkey-community本体のリポジトリルートから実行します。  

```sh
cd hazkey-server
HAZKEY_ADDRESS_DICTIONARY_REGENERATE=1 \
  swift test --traits ZenzaiSupport --filter AddressDictionaryBuildTests
```

再生成モードなしで同じテストを実行すると、  
コミット済みのLOUDSがTSVからの新規ビルドとバイト一致するかを検査します。(CIのドリフト検査)  

## データ出典

町域・市区町村の読みは、日本郵便の郵便番号データ (UTF-8版`utf_ken_all.zip`、2026-08-31更新) に由来します。  
`PostalCode/postal_codes.tsv`は、同じく日本郵便の郵便番号データ (UTF-8版、2026-10-30更新) から生成しています。  

- https://www.post.japanpost.jp/service/search/zipcode/download/utf/zip/utf_ken_all.zip

日本郵便は郵便番号データについて著作権を主張しておらず、自由な再配布を認めています。

## ライセンス

収録データ (`PostalCode/postal_codes.tsv`を含む) は上記の通り著作権の主張がない公的データに由来します。  
入力のzip / CSV自体はリポジトリに含めません。  

本リポジトリのビルドスクリプト・ドキュメント部分は、hazkey-community本体と同じ[MIT License](https://github.com/presire/hazkey-community/blob/main/LICENSE)に従います。  
