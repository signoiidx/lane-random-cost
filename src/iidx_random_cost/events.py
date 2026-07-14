"""譜面パース層の出力となる正規化イベント列のモデルと JSON 入出力。

イベント JSON の形式:

    {
      "chart_id": "sample-sph",
      "title": "Sample (SPH)",
      "events": [
        {"t": 0.0, "lanes": [1, 3]},
        {"t": 125.0, "lanes": [2], "scratch": true},
        ...
      ]
    }

- ``t`` はミリ秒。
- ``lanes`` はチャート内レーン番号 1..7 のリスト(空でもよい。皿単独の場合など)。
- ``scratch`` はそのイベント時刻に皿があるかどうか(省略時 false)。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

LANES = tuple(range(1, 8))


@dataclass(frozen=True)
class Event:
    t: float
    lanes: frozenset[int]
    scratch: bool = False


@dataclass
class Chart:
    chart_id: str
    title: str
    events: list[Event]

    @property
    def note_count(self) -> int:
        return sum(len(e.lanes) for e in self.events) + sum(1 for e in self.events if e.scratch)


def chart_from_dict(data: dict, default_chart_id: str = "") -> Chart:
    events = []
    for raw in data["events"]:
        lanes = frozenset(int(x) for x in raw.get("lanes", []))
        if not lanes.issubset(LANES):
            raise ValueError(f"レーン番号は 1..7 のみ有効です: {sorted(lanes)}")
        events.append(Event(t=float(raw["t"]), lanes=lanes, scratch=bool(raw.get("scratch", False))))
    events.sort(key=lambda e: e.t)
    return Chart(
        chart_id=data.get("chart_id", default_chart_id),
        title=data.get("title", ""),
        events=events,
    )


def load_chart(path: str | Path) -> Chart:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    return chart_from_dict(data, default_chart_id=path.stem)
