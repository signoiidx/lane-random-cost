import json
from collections import Counter

from iidx_random_cost.events import Chart, Event
from iidx_random_cost.stats import ChartStats, StatsParams, compute_stats

PARAMS = StatsParams(trill_window_ms=130.0, scratch_window_ms=120.0, axis_window_ms=130.0)


def make_chart(events):
    return Chart(chart_id="test", title="test", events=events)


def ev(t, lanes, scratch=False):
    return Event(t=t, lanes=frozenset(lanes), scratch=scratch)


def test_trill_alternation():
    # 1-2 の 16 分トリル 5 ノーツ → 3 ノーツ目以降がトリル遷移としてカウントされる
    chart = make_chart([ev(t, [1 if n % 2 == 0 else 2]) for n, t in enumerate(range(0, 500, 100))])
    stats = compute_stats(chart, PARAMS)
    assert stats.trill2 == Counter({(1, 2): 3})
    assert not stats.chord2
    assert not stats.axis  # 同一レーンの再打鍵間隔は 200ms > 130ms


def test_chord_jam_is_axis_not_trill():
    # [1,2] 同時押しの連打はトリルではなく軸 (縦連) として数える
    chart = make_chart([ev(t, [1, 2]) for t in (0, 100, 200)])
    stats = compute_stats(chart, PARAMS)
    assert not stats.trill2
    assert stats.chord2 == Counter({(1, 2): 3})
    assert stats.axis == Counter({1: 2, 2: 2})


def test_chords():
    chart = make_chart([ev(0, [1, 3, 5])])
    stats = compute_stats(chart, PARAMS)
    assert stats.chord2 == Counter({(1, 3): 1, (1, 5): 1, (3, 5): 1})
    assert stats.chord3 == Counter({(1, 3, 5): 1})


def test_scratch_proximity_both_directions():
    chart = make_chart([
        ev(0, [], scratch=True),
        ev(100, [2]),   # 皿の後 100ms → 近接
        ev(300, [3]),   # 200ms → 対象外
        ev(380, [], scratch=True),  # レーン 3 の 80ms 後 → 近接 (後方向)
    ])
    stats = compute_stats(chart, PARAMS)
    assert stats.scratch == Counter({2: 1, 3: 1})


def test_axis_counts_rehits():
    chart = make_chart([ev(t, [4]) for t in (0, 100, 200, 500)])
    stats = compute_stats(chart, PARAMS)
    assert stats.axis == Counter({4: 2})


def test_note_count_includes_scratch():
    chart = make_chart([ev(0, [1, 2], scratch=True), ev(100, [3])])
    assert chart.note_count == 4


def test_alt_chord_denim():
    # A={1,3,5,7} と B={2,4,6} の交互 6 イベント → A→B→A / B→A→B の遷移が 4 回
    a, b = [1, 3, 5, 7], [2, 4, 6]
    chart = make_chart([ev(t, a if n % 2 == 0 else b) for n, t in enumerate(range(0, 600, 100))])
    stats = compute_stats(chart, PARAMS)
    assert stats.alt_chord == Counter({((1, 3, 5, 7), (2, 4, 6)): 4})


def test_alt_chord_key_normalized():
    # B 始まりでも A 始まりと同一キーに正規化される
    a, b = [1, 3, 5, 7], [2, 4, 6]
    chart = make_chart([ev(t, b if n % 2 == 0 else a) for n, t in enumerate(range(0, 300, 100))])
    stats = compute_stats(chart, PARAMS)
    assert stats.alt_chord == Counter({((1, 3, 5, 7), (2, 4, 6)): 1})


def test_alt_chord_skips_scratch_only_events():
    # 皿単独イベントが挟まっても交互和音の連鎖は切れない
    chart = make_chart([
        ev(0, [1, 3]),
        ev(50, [], scratch=True),
        ev(100, [2, 4]),
        ev(200, [1, 3]),
    ])
    stats = compute_stats(chart, PARAMS)
    assert stats.alt_chord == Counter({((1, 3), (2, 4)): 1})


def test_alt_chord_broken_by_single_note():
    # 皿と違い、単鍵イベントが挟まると交互遷移とはみなさない
    chart = make_chart([ev(0, [1, 3]), ev(50, [5]), ev(100, [2, 4]), ev(200, [1, 3])])
    stats = compute_stats(chart, PARAMS)
    assert not stats.alt_chord


def test_alt_chord_window():
    # 遷移間隔が alt_window_ms を超えるとカウントしない
    chart = make_chart([ev(0, [1, 3]), ev(500, [2, 4]), ev(1000, [1, 3])])
    stats = compute_stats(chart, StatsParams(alt_window_ms=450.0))
    assert not stats.alt_chord
    stats = compute_stats(chart, StatsParams(alt_window_ms=500.0))
    assert stats.alt_chord == Counter({((1, 3), (2, 4)): 1})


def test_alt_chord_requires_disjoint_sets():
    # A と B が互いに素でない場合はカウントしない
    chart = make_chart([ev(0, [1, 2]), ev(100, [2, 3]), ev(200, [1, 2])])
    stats = compute_stats(chart, PARAMS)
    assert not stats.alt_chord


def test_alt_chord_requires_chords():
    # 単鍵の交互 (トリル) は対象外
    chart = make_chart([ev(0, [1]), ev(100, [2]), ev(200, [1])])
    stats = compute_stats(chart, PARAMS)
    assert not stats.alt_chord


def test_alt_chord_requires_same_return():
    # A → B → C (A ≠ C) は交互和音ではない
    chart = make_chart([ev(0, [1, 3]), ev(100, [2, 4]), ev(200, [5, 7])])
    stats = compute_stats(chart, PARAMS)
    assert not stats.alt_chord


def test_alt_chord_roundtrip(tmp_path):
    chart = make_chart([ev(t, [1, 3, 5, 7] if n % 2 == 0 else [2, 4, 6])
                        for n, t in enumerate(range(0, 400, 100))])
    stats = compute_stats(chart, PARAMS)
    assert stats.alt_chord
    path = tmp_path / "cache.json"
    stats.save(path)
    assert ChartStats.load(path).alt_chord == stats.alt_chord


def test_load_cache_without_alt_chord(tmp_path):
    # alt_chord 導入前の統計キャッシュ JSON も読める (欠損時は空 Counter)
    chart = make_chart([ev(0, [1, 2])])
    stats = compute_stats(chart, PARAMS)
    data = stats.to_dict()
    del data["alt_chord"]
    path = tmp_path / "old_cache.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    loaded = ChartStats.load(path)
    assert loaded.alt_chord == Counter()
    assert loaded.chord2 == stats.chord2


def test_json_roundtrip(tmp_path):
    chart = make_chart([
        ev(0, [1, 2, 3], scratch=True),
        ev(100, [4]),
        ev(200, [1]),
    ])
    stats = compute_stats(chart, PARAMS)
    path = tmp_path / "cache.json"
    stats.save(path)
    loaded = ChartStats.load(path)
    assert loaded.chord2 == stats.chord2
    assert loaded.trill2 == stats.trill2
    assert loaded.chord3 == stats.chord3
    assert loaded.scratch == stats.scratch
    assert loaded.axis == stats.axis
    assert loaded.params == stats.params
    assert loaded.note_count == stats.note_count
