from collections import Counter
from dataclasses import replace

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


def test_alt_chord_bonus_only_for_separable_split():
    # デニム型 A={1,3,5,7} / B={2,4,6} の交互和音のみの譜面。
    # A' と B' が連続レーン境界で分離できる配置だけにボーナスが乗る。
    stats = make_stats(alt_chord={((1, 3, 5, 7), (2, 4, 6)): 10})
    weights = load_weights("1048-1p")  # alt_split_bonus = -2.0
    for perm, cost in enumerate_costs(stats, weights):
        pa = {perm[i - 1] for i in (1, 3, 5, 7)}
        pb = {perm[i - 1] for i in (2, 4, 6)}
        split = max(pa) < min(pb) or max(pb) < min(pa)
        expected = weights.alt_split_bonus * 10 if split else 0.0
        assert cost == expected
    # A が物理 1-4 & B が 5-7、または A が 4-7 & B が 1-3 の 2 × 4! × 3! = 288 通り
    costs = [c for _, c in enumerate_costs(stats, weights)]
    assert sum(1 for c in costs if c < 0) == 288


def test_alt_chord_enumerate_matches_cost_of():
    stats = make_stats(
        chord2={(1, 2): 3},
        alt_chord={((1, 3, 5, 7), (2, 4, 6)): 5, ((1, 2), (3, 4)): 2},
    )
    weights = load_weights("1048-1p")
    for perm, cost in enumerate_costs(stats, weights):
        assert cost == cost_of(stats, weights, perm)


def test_alt_split_bonus_zero_is_regression_free():
    # alt_split_bonus = 0 のとき、alt_chord の有無でコストが完全一致する
    counters = dict(
        chord2={(1, 2): 3, (3, 7): 2},
        trill2={(4, 5): 10},
        chord3={(1, 2, 3): 4},
        scratch={2: 5},
        axis={6: 7},
    )
    with_alt = make_stats(alt_chord={((1, 3, 5, 7), (2, 4, 6)): 9}, **counters)
    without_alt = make_stats(**counters)
    weights = replace(load_weights("1048-1p"), alt_split_bonus=0.0)
    assert enumerate_costs(with_alt, weights) == enumerate_costs(without_alt, weights)
    assert cost_of(with_alt, weights, IDENTITY) == cost_of(without_alt, weights, IDENTITY)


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
