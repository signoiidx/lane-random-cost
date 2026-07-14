"""順列探索層 (設計書 [3])。7! = 5040 通りの全探索。

用語:
- perm: チャート内レーン → 物理レーンの写像 π。``perm[i - 1]`` がチャート内
  レーン i の物理レーン。
- 配置文字列: コミュニティ慣行の表記。物理レーン p (左から) にどのチャート内
  レーンのノーツが降ってくるかを並べたもの。すなわち π の逆写像。
  例: 正規 = "1234567", MIRROR = "7654321"。
"""

from __future__ import annotations

from itertools import permutations

from .events import LANES
from .stats import ChartStats
from .weights import WeightTable

IDENTITY = LANES
MIRROR = tuple(reversed(LANES))


def placement_string(perm: tuple[int, ...]) -> str:
    inv = [0] * 8
    for chart_lane, phys in enumerate(perm, start=1):
        inv[phys] = chart_lane
    return "".join(str(inv[p]) for p in LANES)


def perm_from_placement(placement: str) -> tuple[int, ...]:
    if sorted(placement) != [str(i) for i in LANES]:
        raise ValueError(f"配置文字列は 1..7 の順列である必要があります: {placement}")
    perm = [0] * 7
    for phys, ch in enumerate(placement, start=1):
        perm[int(ch) - 1] = phys
    return tuple(perm)


def cost_of(stats: ChartStats, weights: WeightTable, perm: tuple[int, ...]) -> float:
    w = weights
    cost = 0.0
    for (i, j), c in stats.chord2.items():
        a, b = sorted((perm[i - 1], perm[j - 1]))
        cost += w.pair_chord[(a, b)] * c
    for (i, j), c in stats.trill2.items():
        a, b = sorted((perm[i - 1], perm[j - 1]))
        cost += w.pair_trill[(a, b)] * c
    for (i, j, k), c in stats.chord3.items():
        tri = tuple(sorted((perm[i - 1], perm[j - 1], perm[k - 1])))
        cost += w.triple[tri] * c
    for i, c in stats.scratch.items():
        cost += w.scratch[perm[i - 1]] * c
    for i, c in stats.axis.items():
        cost += w.axis[perm[i - 1]] * c
    for (ai, bi), c in stats.alt_chord.items():
        pa = frozenset(perm[i - 1] for i in ai)
        pb = frozenset(perm[i - 1] for i in bi)
        cost += w.alt_split(pa, pb) * c
    return cost


def enumerate_costs(
    stats: ChartStats, weights: WeightTable
) -> list[tuple[tuple[int, ...], float]]:
    """全 5040 配置の (perm, cost)。テーブル参照の和のみでノーツ数に依存しない。"""
    chord2 = [(i - 1, j - 1, c) for (i, j), c in stats.chord2.items()]
    trill2 = [(i - 1, j - 1, c) for (i, j), c in stats.trill2.items()]
    chord3 = [(i - 1, j - 1, k - 1, c) for (i, j, k), c in stats.chord3.items()]
    lane_flat = [
        (i - 1, stats.scratch.get(i, 0), stats.axis.get(i, 0))
        for i in LANES
        if stats.scratch.get(i, 0) or stats.axis.get(i, 0)
    ]
    w_chord, w_trill, w_tri = weights.pair_chord, weights.pair_trill, weights.triple
    w_s, w_a = weights.scratch, weights.axis
    # 交互和音: ボーナスが 0 なら項ごと省略 (既存コストとの完全一致を保つ)
    w_alt = weights.alt_split_bonus
    alt = (
        [
            (tuple(i - 1 for i in ai), tuple(i - 1 for i in bi), c)
            for (ai, bi), c in stats.alt_chord.items()
        ]
        if w_alt
        else []
    )

    results = []
    for perm in permutations(LANES):
        cost = 0.0
        for i, j, c in chord2:
            a, b = perm[i], perm[j]
            cost += w_chord[(a, b) if a < b else (b, a)] * c
        for i, j, c in trill2:
            a, b = perm[i], perm[j]
            cost += w_trill[(a, b) if a < b else (b, a)] * c
        for i, j, k, c in chord3:
            cost += w_tri[tuple(sorted((perm[i], perm[j], perm[k])))] * c
        for i, s, ax in lane_flat:
            p = perm[i]
            cost += w_s[p] * s + w_a[p] * ax
        for ai, bi, c in alt:
            pa = [perm[i] for i in ai]
            pb = [perm[j] for j in bi]
            if max(pa) < min(pb) or max(pb) < min(pa):
                cost += w_alt * c
        results.append((perm, cost))
    return results
