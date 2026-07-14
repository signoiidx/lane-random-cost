"""スコアリング・ランキング層 (設計書 [4])。

5040 通りのコスト分布から Gap・当たり率・正規/MIRROR 比較を算出し、
チケット推奨判定を行う。チケット逆引き (手持ちの配置文字列に対して
最も効果的な譜面を探す) もこの層に属する。
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from statistics import mean

from .search import (
    IDENTITY,
    MIRROR,
    enumerate_costs,
    perm_from_placement,
    placement_string,
)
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
    worst: tuple[str, float]  # (配置文字列, cost) 最悪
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
    worst = (placement_string(ranked[-1][0]), ranked[-1][1])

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
        worst=worst,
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


@dataclass
class TicketReport:
    """1 譜面に対するチケット配置の有効度評価 (逆引き用)。"""

    chart_id: str
    title: str
    weights_name: str
    placement: str
    ticket_cost: float
    rank: int  # 5040 中の順位 (1 = 最良。同コストは上位扱い)
    tie_count: int  # ticket_cost と同コストの配置数
    min_cost: float
    mean_cost: float
    normal_cost: float
    mirror_cost: float
    epsilon: float
    is_hit: bool  # ticket_cost ≤ min + ε (当たり圏内)

    @property
    def baseline_cost(self) -> float:
        """チケットを使わない場合の最良 (正規と MIRROR の低い方)。"""
        return min(self.normal_cost, self.mirror_cost)

    @property
    def gain(self) -> float:
        """基準コストからの削減量。負なら正規/MIRROR の方が良い。"""
        return self.baseline_cost - self.ticket_cost

    @property
    def effectiveness(self) -> float:
        """gain を E[cost] で正規化した有効度。譜面間で比較可能。"""
        return self.gain / self.mean_cost if self.mean_cost > 0 else 0.0


def evaluate_ticket(
    stats: ChartStats,
    weights: WeightTable,
    placement: str,
    params: ScoringParams | None = None,
) -> TicketReport:
    """配置文字列 placement のチケットを stats の譜面に使った場合の有効度を評価する。"""
    params = params or ScoringParams()
    perm = perm_from_placement(placement)

    results = enumerate_costs(stats, weights)
    by_perm = dict(results)
    # cost_of() とは加算順が異なり微小な浮動小数差が出るため、順位判定は
    # 分布と同じ enumerate_costs の値で行う
    ticket_cost = by_perm[perm]
    costs = sorted(c for _, c in results)

    min_cost = costs[0]
    mean_cost = mean(costs)
    epsilon = params.epsilon_ratio * (mean_cost - min_cost)

    return TicketReport(
        chart_id=stats.chart_id,
        title=stats.title,
        weights_name=weights.name,
        placement=placement,
        ticket_cost=ticket_cost,
        rank=bisect_left(costs, ticket_cost) + 1,
        tie_count=bisect_right(costs, ticket_cost) - bisect_left(costs, ticket_cost),
        min_cost=min_cost,
        mean_cost=mean_cost,
        normal_cost=by_perm[IDENTITY],
        mirror_cost=by_perm[MIRROR],
        epsilon=epsilon,
        is_hit=ticket_cost <= min_cost + epsilon,
    )


def rank_ticket_reports(reports: list[TicketReport]) -> list[TicketReport]:
    """有効度の高い順に並べる (チケットをどの譜面に使うべきかのランキング)。"""
    return sorted(reports, key=lambda r: r.effectiveness, reverse=True)
