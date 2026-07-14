from collections import Counter

from iidx_random_cost.search import (
    IDENTITY,
    MIRROR,
    cost_of,
    enumerate_costs,
    perm_from_placement,
    placement_string,
)
from iidx_random_cost.stats import ChartStats, StatsParams
from iidx_random_cost.weights import load_weights


def make_stats(**counters):
    stats = ChartStats(chart_id="t", title="t", note_count=0, params=StatsParams())
    for name, values in counters.items():
        setattr(stats, name, Counter(values))
    return stats


def test_placement_string_conventions():
    assert placement_string(IDENTITY) == "1234567"
    assert placement_string(MIRROR) == "7654321"
    # チャート内レーン 1 が物理レーン 3 に飛ぶ場合、文字列の 3 文字目が '1'
    perm = (3, 1, 2, 4, 5, 6, 7)
    assert placement_string(perm) == "2314567"


def test_perm_placement_roundtrip():
    for placement in ("1234567", "7654321", "7156234"):
        assert placement_string(perm_from_placement(placement)) == placement


def test_enumerate_covers_all_permutations():
    stats = make_stats(chord2={(1, 2): 1})
    results = enumerate_costs(stats, load_weights("1048-1p"))
    assert len(results) == 5040
    assert len({p for p, _ in results}) == 5040


def test_enumerate_matches_cost_of():
    stats = make_stats(
        chord2={(1, 2): 3, (3, 7): 2},
        trill2={(4, 5): 10},
        chord3={(1, 2, 3): 4},
        scratch={2: 5},
        axis={6: 7},
    )
    weights = load_weights("1048-1p")
    for perm, cost in enumerate_costs(stats, weights)[:100]:
        assert cost == cost_of(stats, weights, perm)


def test_trill_chart_prefers_cross_hand():
    # チャート内レーン 1-2 の激しいトリルのみの譜面。
    # 1048式 (左手 = 1..4) では、1 と 2 が別の手に割り振られる配置が最良。
    stats = make_stats(trill2={(1, 2): 100})
    weights = load_weights("1048-1p")
    results = enumerate_costs(stats, weights)

    # 正規 (物理 1, 2 = 左手同士・隣接) のコスト = 1.5 × 100
    by_perm = dict(results)
    assert by_perm[IDENTITY] == 100 * 1.5
    # 最良 = 両手に分かれる配置 = 0.3 × 100
    min_cost = min(c for _, c in results)
    assert min_cost == 100 * 0.3
    left = weights.left_hand
    for perm, cost in results:
        crossed = (perm[0] in left) != (perm[1] in left)
        assert (cost == min_cost) == crossed
