"""統計集計層 (設計書 [2])。

譜面ごとに 1 回だけ実行し、順列依存コスト計算に必要な統計テーブルを作る。
結果は JSON にキャッシュでき、重みテーブルを変えても再集計は不要。
"""

from __future__ import annotations

import json
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import asdict, dataclass, field
from itertools import combinations
from pathlib import Path

from .events import LANES, Chart


@dataclass(frozen=True)
class StatsParams:
    """時間窓パラメータ (ms)。16 分間隔 × 定数のオーダーを想定。"""

    trill_window_ms: float = 130.0
    scratch_window_ms: float = 120.0
    axis_window_ms: float = 130.0
    alt_window_ms: float = 450.0


@dataclass
class ChartStats:
    chart_id: str
    title: str
    note_count: int
    params: StatsParams
    # キーはチャート内レーンの昇順タプル
    chord2: Counter = field(default_factory=Counter)  # (i, j) -> 同時押し回数
    trill2: Counter = field(default_factory=Counter)  # (i, j) -> トリル遷移回数
    chord3: Counter = field(default_factory=Counter)  # (i, j, k) -> 3 レーン同時回数
    scratch: Counter = field(default_factory=Counter)  # i -> 皿近接ノーツ数 S[i]
    axis: Counter = field(default_factory=Counter)  # i -> 連続打鍵回数 A[i]
    # (A, B) -> 交互和音 (デニム型) の A → B → A 遷移回数。A, B はレーンの昇順
    # タプルで、タプル比較で小さい方を先にして正規化する
    alt_chord: Counter = field(default_factory=Counter)

    def to_dict(self) -> dict:
        def enc(counter: Counter) -> dict[str, int]:
            return {"-".join(map(str, k)) if isinstance(k, tuple) else str(k): v
                    for k, v in sorted(counter.items())}

        def enc_alt(counter: Counter) -> dict[str, int]:
            return {"|".join("-".join(map(str, side)) for side in k): v
                    for k, v in sorted(counter.items())}

        return {
            "chart_id": self.chart_id,
            "title": self.title,
            "note_count": self.note_count,
            "params": asdict(self.params),
            "chord2": enc(self.chord2),
            "trill2": enc(self.trill2),
            "chord3": enc(self.chord3),
            "scratch": enc(self.scratch),
            "axis": enc(self.axis),
            "alt_chord": enc_alt(self.alt_chord),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ChartStats":
        def dec_pairs(d: dict, arity: int) -> Counter:
            return Counter({tuple(map(int, k.split("-"))): v for k, v in d.items()})

        def dec_lane(d: dict) -> Counter:
            return Counter({int(k): v for k, v in d.items()})

        def dec_alt(d: dict) -> Counter:
            return Counter({
                tuple(tuple(map(int, side.split("-"))) for side in k.split("|")): v
                for k, v in d.items()
            })

        return cls(
            chart_id=data["chart_id"],
            title=data.get("title", ""),
            note_count=data["note_count"],
            params=StatsParams(**data["params"]),
            chord2=dec_pairs(data["chord2"], 2),
            trill2=dec_pairs(data["trill2"], 2),
            chord3=dec_pairs(data["chord3"], 3),
            scratch=dec_lane(data["scratch"]),
            axis=dec_lane(data["axis"]),
            # alt_chord 導入前のキャッシュ JSON も読めるようにする
            alt_chord=dec_alt(data.get("alt_chord", {})),
        )

    def save(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    @classmethod
    def load(cls, path: str | Path) -> "ChartStats":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def compute_stats(chart: Chart, params: StatsParams | None = None) -> ChartStats:
    params = params or StatsParams()
    stats = ChartStats(
        chart_id=chart.chart_id,
        title=chart.title,
        note_count=chart.note_count,
        params=params,
    )

    hits: dict[int, list[float]] = {i: [] for i in LANES}
    scratch_times: list[float] = []
    prev2 = prev1 = None  # 直前 2 イベント (交互和音判定用)

    for ev in chart.events:
        lanes = sorted(ev.lanes)

        # 交互和音 (デニム型): 連続 3 イベントが和音集合 A → B → A と交互遷移し、
        # A と B が互いに素・両方 2 レーン以上・各遷移間隔が窓内のとき 1 カウント。
        # 皿単独イベント (鍵盤なし) は連鎖を切らずスキップする。
        if lanes:
            if (
                prev2 is not None
                and len(ev.lanes) >= 2
                and len(prev1.lanes) >= 2
                and ev.lanes == prev2.lanes
                and ev.lanes.isdisjoint(prev1.lanes)
                and prev1.t - prev2.t <= params.alt_window_ms
                and ev.t - prev1.t <= params.alt_window_ms
            ):
                a, b = tuple(sorted(prev2.lanes)), tuple(sorted(prev1.lanes))
                stats.alt_chord[(a, b) if a < b else (b, a)] += 1
            prev2, prev1 = prev1, ev
        for pair in combinations(lanes, 2):
            stats.chord2[pair] += 1
        for tri in combinations(lanes, 3):
            stats.chord3[tri] += 1
        if ev.scratch:
            scratch_times.append(ev.t)

        for j in lanes:
            # 軸: 時間窓内の再打鍵
            if hits[j] and ev.t - hits[j][-1] <= params.axis_window_ms:
                stats.axis[j] += 1
            # トリル: j ← i ← j の交互出現。i が同一イベントに含まれる場合
            # (同時押しの連打) はトリルではないので除外する。
            for i in LANES:
                if i == j or i in ev.lanes or not hits[i]:
                    continue
                ti = hits[i][-1]
                if not (ti < ev.t and ev.t - ti <= params.trill_window_ms):
                    continue
                if hits[j]:
                    tj = hits[j][-1]
                    if tj < ti and ti - tj <= params.trill_window_ms:
                        stats.trill2[tuple(sorted((i, j)))] += 1

        for j in lanes:
            hits[j].append(ev.t)

    # 皿複合: 皿と時間窓内で近接するノーツを数える (前後両方向)
    w = params.scratch_window_ms
    for i in LANES:
        for t in hits[i]:
            lo = bisect_left(scratch_times, t - w)
            hi = bisect_right(scratch_times, t + w)
            if hi > lo:
                stats.scratch[i] += 1

    return stats
