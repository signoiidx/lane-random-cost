"""スコアリング・ランキング層 (設計書 [4])。

5040 通りのコスト分布から Gap・当たり率・正規/MIRROR 比較を算出し、
チケット推奨判定を行う。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from statistics import mean

from .search import IDENTITY, MIRROR, enumerate_costs, placement_string
from .stats import ChartStats
from .weights import WeightTable


@dataclass(frozen=True)
class ScoringParams:
    epsilon_ratio: float = 0.05  # ε = epsilon_ratio × Gap
    gap_ratio_min: float = 0.15  # 推奨条件: Gap / E[cost] ≥ この値
    hit_rate_max: float = 0.05  # 推奨条件: 当たり率 ≤ この値
    top_n: int = 10


@dataclass
class ScoreReport:
    chart_id: str
    title: str
    weights_name: str
    min_cost: float
    mean_cost: float
    max_cost: float
    normal_cost: float
    mirror_cost: float
    gap: float
    epsilon: float
    hit_count: int
    hit_rate: float
    best: list[tuple[str, float]]  # (配置文字列, cost) 上位
    costs: list[float]  # ヒストグラム用の全コスト
    recommended: bool = False
    reasons: list[str] = field(default_factory=list)


def score_chart(
    stats: ChartStats, weights: WeightTable, params: ScoringParams | None = None
) -> ScoreReport:
    params = params or ScoringParams()
    results = enumerate_costs(stats, weights)
    by_perm = dict(results)
    costs = [c for _, c in results]

    min_cost = min(costs)
    mean_cost = mean(costs)
    gap = mean_cost - min_cost
    epsilon = params.epsilon_ratio * gap
    hit_count = sum(1 for c in costs if c <= min_cost + epsilon)
    normal_cost = by_perm[IDENTITY]
    mirror_cost = by_perm[MIRROR]

    ranked = sorted(results, key=lambda pc: pc[1])
    best = [(placement_string(p), c) for p, c in ranked[: params.top_n]]

    report = ScoreReport(
        chart_id=stats.chart_id,
        title=stats.title,
        weights_name=weights.name,
        min_cost=min_cost,
        mean_cost=mean_cost,
        max_cost=max(costs),
        normal_cost=normal_cost,
        mirror_cost=mirror_cost,
        gap=gap,
        epsilon=epsilon,
        hit_count=hit_count,
        hit_rate=hit_count / len(costs),
        best=best,
        costs=costs,
    )

    # チケット推奨条件 (設計書 6 章)
    reasons = []
    if not (min_cost < normal_cost and min_cost < mirror_cost):
        reasons.append("正規または MIRROR が最良 (正規当たり譜面)")
    gap_ratio = gap / mean_cost if mean_cost > 0 else 0.0
    if gap_ratio < params.gap_ratio_min:
        reasons.append(f"Gap/E[cost] = {gap_ratio:.3f} < {params.gap_ratio_min}")
    if report.hit_rate > params.hit_rate_max:
        reasons.append(f"当たり率 {report.hit_rate:.1%} > {params.hit_rate_max:.1%}")
    report.recommended = not reasons
    report.reasons = reasons
    return report
