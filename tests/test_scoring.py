from collections import Counter

from iidx_random_cost.scoring import ScoringParams, score_chart
from iidx_random_cost.stats import ChartStats, StatsParams
from iidx_random_cost.weights import load_weights


def make_stats(**counters):
    stats = ChartStats(chart_id="t", title="t", note_count=0, params=StatsParams())
    for name, values in counters.items():
        setattr(stats, name, Counter(values))
    return stats


def test_report_basic_metrics():
    stats = make_stats(trill2={(1, 2): 100})
    report = score_chart(stats, load_weights("1048-1p"))
    assert report.min_cost == 30.0
    assert report.normal_cost == 150.0
    assert report.mirror_cost == 150.0  # MIRROR では 6-7 (右手同士・隣接)
    assert report.gap == report.mean_cost - report.min_cost > 0
    assert len(report.costs) == 5040
    assert report.best[0][1] == report.min_cost


def test_hit_rate_counts_near_best():
    # 1-2 が両手に分かれる配置 (2880/5040) がすべて最良で同コスト
    stats = make_stats(trill2={(1, 2): 100})
    report = score_chart(stats, load_weights("1048-1p"))
    assert report.hit_count == 2880
    assert report.hit_rate == 2880 / 5040


def test_recommendation_conditions():
    stats = make_stats(trill2={(1, 2): 100})
    # 当たり率 57% なのでデフォルト閾値では非推奨
    report = score_chart(stats, load_weights("1048-1p"))
    assert not report.recommended
    assert report.reasons
    # 閾値を緩めれば推奨 (min < 正規 かつ min < MIRROR は満たす)
    lenient = ScoringParams(gap_ratio_min=0.0, hit_rate_max=1.0)
    report = score_chart(stats, load_weights("1048-1p"), lenient)
    assert report.recommended


def test_normal_best_chart_never_recommended():
    # 皿複合がチャート内レーン 7 に集中 → 1P 正規 (物理 7 = 最小皿重み) が最良
    stats = make_stats(scratch={7: 100})
    lenient = ScoringParams(gap_ratio_min=0.0, hit_rate_max=1.0)
    report = score_chart(stats, load_weights("1048-1p"), lenient)
    assert not report.recommended
    assert any("正規" in r for r in report.reasons)
