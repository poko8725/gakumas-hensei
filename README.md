# 学マス編成

『学園アイドルマスター』のサポートカード一覧を録画して入れると、**手持ちのカードだけでH.I.F向けの編成を考えてくれる**アプリです。

| おすすめ編成 | ステータスの予測 |
|---|---|
| ![おすすめ編成の画面](docs/images/team.png) | ![ステータス予測の画面](docs/images/stats.png) |
| **日程の目安** | **読み取った手持ち** |
| ![日程の画面](docs/images/schedule.png) | ![手持ちの画面](docs/images/cards.png) |

（画像のカードの絵はぼかしています）

## できること

- 一覧をスクロールした録画やスクショから、カード・Lv・凸数をまとめて読み取る
- 手持ち5枚＋レンタル1枚の編成を選び、選んだ理由も出す
- あと1凸で伸びるカードと、日程の選び方の目安を出す

画像や手持ちのデータを外へ送りません。ゲーム本体にも触れません。

## 使い方

WindowsとMac（macOS 15以降）で使えます。

1. [配布ページ](https://github.com/poko8725/gakumas-hensei/releases/latest)から、自分の機種のものをダウンロードします。

   | 機種 | ファイル |
   |---|---|
   | Windows | `gakumas-hensei-windows.zip` |
   | Mac（M1以降） | `gakumas-hensei-mac-arm64.zip` |
   | Mac（Intel） | `gakumas-hensei-mac-x86_64.zip` |

2. 展開して開きます。個人が作ったアプリで署名を付けていないため、最初だけ確認の表示が出ます。
   - **Windows**: zipを右クリックして「すべて展開」を選び、中の「**はじめる**」をダブルクリックします。「WindowsによってPCが保護されました」と出たら「詳細情報」→「実行」を押します。
   - **Mac**: 「**学マス編成**」を「アプリケーション」に移してダブルクリックします。開けないと出たら、「システム設定」→「プライバシーとセキュリティ」の下のほうにある「このまま開く」を押します。
3. 最初の1回だけ、画面の案内に沿って学マスwikiの3ページを保存して入れます。カードの絵と能力は、権利の関係でアプリに入れていないためです。

   ![はじめの画面](docs/images/setup.png)

4. ゲームのサポートカード一覧を、上から下までゆっくりスクロールしながら録画し、アプリに入れます。
5. 育てるアイドルを選ぶと、編成が出ます。

うまくいかないときは[データの用意](docs/データの用意.md)も見てください。

## 手持ちの登録

登録はPCの中に保存されます。アプリを新しい版に入れ替えても消えません。「サポカ」の下のほうにある「書き出す」で1つのファイルにでき、別のPCやMacでも戻せます。

| | 保存場所 |
|---|---|
| Windows | `%APPDATA%\GakumasHensei` |
| Mac | `~/Library/Application Support/GakumasHensei` |

## 知っておいてほしいこと

- H.I.F専用です。『初』やN.I.Aの編成には対応していません。
- 評価値は目安です。イベントの回数や試験のスコアには仮の値を使っているので、実際の結果とはずれます。
- 新しいカードは、wikiの早見表に載るまで能力が分からないことがあります。そのカードのページを保存して入れると使えます。
- wikiから保存したページは自分で使うだけにして、人に渡したり公開したりしないでください。

非公式のファンツールです。株式会社バンダイナムコエンターテインメントほか、権利者とは関係ありません。

## 開発する人へ

Python 3.14で確認しています。

```
python -m pip install -r requirements.txt
python server.py
```

| 場所 | 中身 |
|---|---|
| `recognize.py` | 画像からカード・Lv・凸数を読む |
| `server.py` | 画面とデータを出すサーバー（`127.0.0.1` だけで待ち受け） |
| `web/engine.js` | 育成の見積もりと編成選び |
| `tools/import_data.py` | 保存したwikiのページをデータに変換する |
| `place.py` | 利用者のデータの置き場所 |
| `tools/package.py` | Windows向けの配布用zipを作る |
| `mac/build.sh` | Mac向けの配布用zipを作る（GitHub Actionsの`mac`で動かせる） |
| `tests/smoke.py` | ゲームの絵を使わない動作確認 |
| `win/selfcheck.py` | 動作確認（カードデータを用意したあとに実行） |

## 出典

- カードデータ: [学園アイドルマスターwiki](https://seesaawiki.jp/gakumasu/)（利用者が各自で保存）
- 上位編成の採用数など: [surisuririsu/gakumas-tools](https://github.com/surisuririsu/gakumas-tools)（BSD 3-Clause、[ライセンス](licenses/gakumas-tools.txt)）

## ライセンス

プログラムは[MIT License](LICENSE)です。`data/gakumas-tools/` は元のBSD 3-Clauseに従います。ゲームの名称、カード名、画面の画像の権利は、それぞれの権利者にあります。
