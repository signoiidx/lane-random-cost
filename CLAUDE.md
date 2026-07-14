# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## プロジェクト概要

beatmania IIDX の譜面に対してランダム配置(レーン順列 7! = 5040 通り)ごとの難易度コストを評価し、RANDOM LANE TICKET が有効な譜面を検索する Python CLI。仕様の一次情報は `docs/design.md`(日本語の設計書)であり、実装はこれに従う。

## コマンド

```console
# セットアップ (依存はゼロ、dev ツールのみ)
git submodule update --init                                    # bms2json/ を取得
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"

# テスト
.venv\Scripts\python -m pytest
.venv\Scripts\python -m pytest tests/test_search.py -k trill   # 単一テスト

# lint
.venv\Scripts\ruff check .

# 実行 (エンドツーエンド動作確認)
.venv\Scripts\python examples\generate_sample.py               # サンプル譜面生成
.venv\Scripts\iidx-random-cost analyze examples\sample_chart.json
```

ランタイム依存は標準ライブラリのみ(意図的)。NumPy 等の導入はパフォーマンス上の必要が生じてからにする。Windows コンソールで日本語出力が化ける場合は `PYTHONIOENCODING=utf-8` を設定する。

`bms2json/` は BMS ファイルを notes 形式 JSON に変換する Node.js 製 CLI([signoiidx/bms2json](https://github.com/signoiidx/bms2json))の git サブモジュール。本体 (Python) からは実行時に参照せず、上流の変換ツールとして手動で使う(`cd bms2json && npm install && node convert.js input.bms output.json`)。変更はサブモジュール側リポジトリで行い、ここではコミット参照のみ更新する。

## アーキテクチャ

設計書の 4 層構成。層間はデータクラス/JSON で疎結合になっており、**統計集計(重い・譜面依存)と順列探索(軽い・重み依存)の分離**が最重要の設計原則。重みを変更しても統計キャッシュは再利用され、探索以降のみ再実行される(CLI では `stats` → `search` の分離、`analyze` は全層一括)。

```
events.py   [1] 正規化イベント列のモデルと JSON 入出力 (譜面パースの出力形式)
bms2json.py [1] bms2json 出力 (notes 形式) → events 形式への変換 (LN 終端は破棄)
stats.py    [2] 統計集計: chord2/trill2/chord3/scratch(S[i])/axis(A[i]) → JSON キャッシュ可
weights.py      重みテーブル: presets/*.json のヒューリスティックパラメータから
                物理レーン組ごとの重みを展開 (overrides で個別上書き可)
search.py   [3] 5040 全探索。cost(π) = 統計量 × 重みの線形和 (ノーツ数に依存しない)
scoring.py  [4] Gap・当たり率・正規/MIRROR 比較とチケット推奨判定、
                チケット逆引き (配置文字列 → 有効な譜面のランキング)
cli.py          argparse サブコマンド (analyze / stats / search / ticket / convert / presets)
```

### 重要な規約

- **レーンの二重系**: 「チャート内レーン」(譜面上の 1..7) と「物理レーン」(実機の 1..7) を厳密に区別する。統計テーブル (`ChartStats`) はチャート内レーンでキー付けされ、重みテーブル (`WeightTable`) は物理レーンで定義される。両者を結ぶのが順列 `perm`(`perm[i-1]` = チャート内レーン i の物理レーン)。
- **配置文字列** (`placement_string`): コミュニティ慣行の表記で、物理レーン位置 p に降ってくる元レーンを並べたもの = perm の**逆写像**(正規 `1234567`、MIRROR `7654321`)。perm と混同しないこと。
- **triple 重みは追加ペナルティのみ**: 3 個同時押しのペア成分は chord2 で既に数えられているため、`w_triple` は片手 3 個押し等の超過分だけを持つ(二重計上しない)。
- **トリルと縦連の区別**: 同時押しの連打(chord jam)はトリルではなく軸(axis)としてカウントする。`stats.py` のトリル判定は同一イベント内のレーンを除外することでこれを保証している。
- 統計キャッシュ・イベント列・プリセットの JSON はすべて UTF-8。カウンタのキーは `"1-2"` / `"1-3-5"` 形式の文字列にシリアライズされる。

## 現状と今後 (設計書 9 章のマイルストーン)

済: 統計集計+キャッシュ、5040 全探索、スコアリング・推奨判定、検証用 CLI(マイルストーン 1, 2, 4 相当)、bms2json 出力の取り込み(`bms2json.py` + `convert` サブコマンド。`analyze`/`stats` は自動判別で直接受け付ける)、チケット逆引き(`ticket` サブコマンド。有効度 = (min(正規, MIRROR) − チケット cost) / E[cost] の降順で譜面をランキング。マイルストーン 6)。
未: 既知の当たり乱譜面での重みチューニング(マイルストーン 3)、☆11・☆12 全譜面のバッチ実行(マイルストーン 5)。重みプリセットの初期値はヒューリスティックであり、検証に基づく調整が前提。
既知の制限: bms2json のロングノーツ終端 `end_time_ms` は events スキーマ未対応のため破棄する。皿ホールド中に絡む鍵盤が皿共起 S[i] から漏れる可能性があり、対応する場合は events スキーマの拡張(例: `scratch_hold_end`)が必要(設計判断は保留中)。
