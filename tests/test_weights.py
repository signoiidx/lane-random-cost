import json
from itertools import combinations

import pytest

from iidx_random_cost.events import LANES
from iidx_random_cost.weights import builtin_presets, load_weights


def test_builtin_presets_exist():
    assert {"1048-1p", "1048-2p", "35-1p"} <= set(builtin_presets())


@pytest.mark.parametrize("name", ["1048-1p", "1048-2p", "35-1p"])
def test_tables_are_complete(name):
    table = load_weights(name)
    assert set(table.pair_chord) == set(combinations(LANES, 2))
    assert set(table.pair_trill) == set(combinations(LANES, 2))
    assert set(table.triple) == set(combinations(LANES, 3))
    assert set(table.scratch) == set(LANES)
    assert set(table.axis) == set(LANES)


def test_cross_hand_cheaper_than_same_hand():
    table = load_weights("1048-1p")  # 左手 = {1,2,3,4}
    assert table.pair_chord[(1, 5)] < table.pair_chord[(1, 2)]
    assert table.pair_trill[(1, 5)] < table.pair_trill[(1, 2)]
    # 片手内はスパンが広いほど高コスト
    assert table.pair_chord[(1, 4)] > table.pair_chord[(1, 2)]


def test_triple_extra_only_for_same_hand():
    table = load_weights("1048-1p")
    assert table.triple[(1, 2, 3)] > 0  # 左手 3 個押し
    assert table.triple[(5, 6, 7)] > 0  # 右手 3 個押し
    assert table.triple[(1, 2, 5)] == 0  # 両手に分かれる


def test_2p_mirrors_scratch_side():
    p1 = load_weights("1048-1p")
    p2 = load_weights("1048-2p")
    # 1P は皿側 (レーン 1) の皿複合が重く、2P はレーン 7 が重い
    assert p1.scratch[1] > p1.scratch[7]
    assert p2.scratch[7] > p2.scratch[1]


def test_overrides(tmp_path):
    cfg = json.loads((builtin_presets()["1048-1p"]).read_text(encoding="utf-8"))
    cfg["overrides"]["pair_chord"]["1-2"] = 9.9
    cfg["overrides"]["triple"]["1-3-5"] = 5.0
    path = tmp_path / "custom.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    table = load_weights(path)
    assert table.pair_chord[(1, 2)] == 9.9
    assert table.triple[(1, 3, 5)] == 5.0


def test_alt_split_bonus_loaded():
    table = load_weights("1048-1p")
    assert table.alt_split_bonus == -10.0


def test_alt_split_bonus_backward_compat(tmp_path):
    # キーのない既存/外部プリセットは 0.0 として扱う
    cfg = json.loads((builtin_presets()["1048-1p"]).read_text(encoding="utf-8"))
    del cfg["alt_split_bonus"]
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps(cfg), encoding="utf-8")
    assert load_weights(path).alt_split_bonus == 0.0


def test_alt_split_only_for_separable_sets():
    table = load_weights("1048-1p")
    bonus = table.alt_split_bonus
    assert bonus < 0
    # 連続レーン境界で左右に分離できる場合のみボーナス (順序はどちらでも)
    assert table.alt_split(frozenset({1, 3}), frozenset({5, 7})) == bonus
    assert table.alt_split(frozenset({5, 7}), frozenset({1, 3})) == bonus
    # ガチ割れ相当: {1,2,3} と {4,5,6,7} は境界 3|4 で分離できる
    assert table.alt_split(frozenset({4, 5, 6, 7}), frozenset({1, 2, 3})) == bonus
    # 交錯している場合は 0
    assert table.alt_split(frozenset({1, 6}), frozenset({3, 5})) == 0.0
    assert table.alt_split(frozenset({2, 4}), frozenset({3, 5})) == 0.0


def test_unknown_preset():
    with pytest.raises(FileNotFoundError):
        load_weights("no-such-preset")
