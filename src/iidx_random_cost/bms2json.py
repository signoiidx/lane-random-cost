"""bms2json の出力 (notes 形式) を正規化イベント列 (events 形式) に変換する。

bms2json JSON の形式:

    {
      "source_file": "chart.bme",
      "title": "Song Title (ANOTHER)",
      "player": "1",
      "notes": [
        {"time_ms": 1548, "lane": "1", "end_time_ms": null},
        {"time_ms": 1548, "lane": "SC", "end_time_ms": null},
        ...
      ]
    }

- ``title`` は BMS の #TITLE ヘッダの値 (未定義なら null。古い bms2json 出力にはキー自体がない)。
- ``lane`` は "1".."7" (鍵盤) または "SC" (皿)。
- 同一 ``time_ms`` のノーツは 1 つのイベントにまとめる。
- ``end_time_ms`` (ロングノーツ終端) は現行の events スキーマが未対応のため破棄する。
  皿ホールド中に絡む鍵盤が皿共起 S[i] から漏れる既知の制限がある (警告を出す)。
"""

from __future__ import annotations

import json
import warnings
from pathlib import Path

from .events import Chart, chart_from_dict

KEY_LANES = frozenset(str(i) for i in range(1, 8))
SCRATCH_LANE = "SC"


def convert(data: dict, chart_id: str | None = None, title: str | None = None) -> dict:
    """bms2json の dict を events 形式の dict に変換する。"""
    lanes_at: dict[int, set[int]] = {}
    scratch_at: set[int] = set()
    long_notes = 0

    for note in data.get("notes", []):
        t = int(note["time_ms"])
        lane = note["lane"]
        lanes = lanes_at.setdefault(t, set())
        if lane == SCRATCH_LANE:
            scratch_at.add(t)
        elif lane in KEY_LANES:
            lanes.add(int(lane))
        else:
            raise ValueError(f'lane は "1".."7" または "SC" のみ有効です: {lane!r} (time_ms={t})')
        if note.get("end_time_ms") is not None:
            long_notes += 1

    if long_notes:
        warnings.warn(
            f"ロングノーツ終端 (end_time_ms) {long_notes} 件を破棄しました。"
            "皿ホールド中の鍵盤は皿共起 S[i] に反映されません。",
            stacklevel=2,
        )

    events = [
        {"t": float(t), "lanes": sorted(lanes), "scratch": t in scratch_at}
        for t, lanes in sorted(lanes_at.items())
    ]

    stem = Path(data.get("source_file", "unknown")).stem
    return {
        "chart_id": chart_id or stem,
        "title": title or data.get("title") or stem,
        "events": events,
    }


def is_bms2json(data: dict) -> bool:
    return "notes" in data and "events" not in data


def load_any_chart(path: str | Path) -> Chart:
    """events 形式 / bms2json 形式のどちらの JSON でも Chart として読み込む。"""
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if is_bms2json(data):
        data = convert(data)
    return chart_from_dict(data, default_chart_id=path.stem)
