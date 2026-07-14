# iidx-random-cost

beatmania IIDX の譜面に対してランダム配置(レーン順列 7! = 5040 通り)ごとの難易度コストを評価し、RANDOM LANE TICKET が有効な「チケット推奨譜面」を検索するツール。

設計の詳細は [docs/design.md](docs/design.md) を参照。

## セットアップ

```console
git clone --recurse-submodules git@github.com:signoiidx/iidx-random-cost.git
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

クローン済みの場合はサブモジュールを初期化する:

```console
git submodule update --init
```

## 使い方

```console
# 譜面イベント JSON を解析してレポート出力 (統計キャッシュも保存)
iidx-random-cost analyze examples/sample_chart.json --save-stats stats.json

# 重みを変えて再探索 (統計の再集計は不要)
iidx-random-cost search stats.json --weights 1048-2p

# 手持ちのチケット配置に最も効果的な譜面を逆引き (統計キャッシュ/譜面 JSON/ディレクトリ混在可)
iidx-random-cost ticket 7156234 stats/ chart.json

# 組み込み重みプリセット一覧
iidx-random-cost presets

# bms2json 出力 (notes 形式) をイベント列 JSON に変換
iidx-random-cost convert chart.bms2json.json -o chart.events.json
```

入力はチャート内レーン (1..7) と皿のタイムスタンプ付きイベント列 JSON
(形式は `src/iidx_random_cost/events.py` の docstring を参照)。
サンプルは `examples/generate_sample.py` で生成できる。
bms2json の出力 JSON も `analyze` / `stats` に直接渡せる (自動判別。
ロングノーツ終端 `end_time_ms` は現状破棄される)。

## BMS ファイルからの変換 (bms2json サブモジュール)

BMS ファイル自体のパースには [bms2json](https://github.com/signoiidx/bms2json)
をサブモジュール (`bms2json/`) として同梱している。Node.js が必要。

```console
cd bms2json
npm install
node convert.js input.bms output.json   # → analyze / stats / convert に渡せる notes 形式
```

## 出力例

- コスト分布 (min / 期待値 / max、ヒストグラム)
- 正規・MIRROR のコストと Gap (`E[cost] − min`)
- 当たり率 (`P(cost ≤ min + ε)`)
- 当たり配置 TOP N (配置文字列: 物理レーン位置ごとの元レーン、例 `7156234`)
- チケット推奨判定

## 開発

```console
.venv\Scripts\python -m pytest      # テスト
.venv\Scripts\ruff check .          # lint
```

## ライセンス

MIT License
