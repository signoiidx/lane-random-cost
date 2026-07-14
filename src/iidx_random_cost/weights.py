"""重みテーブル (運指モデル)。

プリセット JSON はヒューリスティックのパラメータを持ち、そこから
物理レーン組ごとの重みテーブルを展開する。個別の組は ``overrides`` で
明示的に上書きできる (キーは "1-2" / "1-3-5" 形式)。

重みはすべて**物理レーン**に対して定義される。チャート内レーンとの対応は
順列探索層が行う。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from .events import LANES

PRESET_DIR = Path(__file__).parent / "presets"


@dataclass
class WeightTable:
    name: str
    left_hand: frozenset[int]
    pair_chord: dict[tuple[int, int], float]
    pair_trill: dict[tuple[int, int], float]
    triple: dict[tuple[int, int, int], float]
    scratch: dict[int, float]
    axis: dict[int, float]
    # 交互和音 (デニム型) の左右分割ボーナス (負の値でコスト減)
    alt_split_bonus: float = 0.0

    def alt_split(self, a: frozenset[int], b: frozenset[int]) -> float:
        """物理レーン集合 a, b が手の分担境界で左右に分離できるときのみボーナスを返す。

        ガチ割れでは奏者が譜面に合わせて手の境界を固定し直すため、
        プリセットの left_hand ではなく連続レーン境界での分離可能性で判定する。
        """
        if max(a) < min(b) or max(b) < min(a):
            return self.alt_split_bonus
        return 0.0


def builtin_presets() -> dict[str, Path]:
    """プリセット名 (ファイル名の stem) → パス。"""
    return {p.stem: p for p in sorted(PRESET_DIR.glob("*.json"))}


def load_weights(name_or_path: str | Path) -> WeightTable:
    presets = builtin_presets()
    path = presets.get(str(name_or_path), Path(name_or_path))
    if not path.is_file():
        raise FileNotFoundError(
            f"重みプリセット '{name_or_path}' が見つかりません。"
            f" 組み込み: {', '.join(presets)}"
        )
    return _build(json.loads(path.read_text(encoding="utf-8")))


def _same_hand(lanes: tuple[int, ...], left: frozenset[int]) -> bool:
    return set(lanes) <= left or not (set(lanes) & left)


def _build(cfg: dict) -> WeightTable:
    left = frozenset(cfg["left_hand"])
    overrides = cfg.get("overrides", {})

    def key(s: str) -> tuple[int, ...]:
        return tuple(sorted(int(x) for x in s.split("-")))

    pair_chord: dict[tuple[int, int], float] = {}
    pair_trill: dict[tuple[int, int], float] = {}
    for a, b in combinations(LANES, 2):
        span = b - a
        if _same_hand((a, b), left):
            pair_chord[(a, b)] = cfg["chord_same_hand_base"] + cfg["chord_same_hand_span"] * (span - 1)
            pair_trill[(a, b)] = cfg["trill_same_hand_base"] + cfg["trill_same_hand_span"] * (span - 1)
        else:
            pair_chord[(a, b)] = cfg["chord_cross_hand"]
            pair_trill[(a, b)] = cfg["trill_cross_hand"]

    # 3 個同時のペア成分は chord2 側で既に数えられているため、
    # triple 重みは「片手 3 個押し等の追加ペナルティ」のみを持つ。
    triple: dict[tuple[int, int, int], float] = {}
    for tri in combinations(LANES, 3):
        triple[tri] = cfg["triple_same_hand_extra"] if _same_hand(tri, left) else 0.0

    for k, v in overrides.get("pair_chord", {}).items():
        pair_chord[key(k)] = float(v)
    for k, v in overrides.get("pair_trill", {}).items():
        pair_trill[key(k)] = float(v)
    for k, v in overrides.get("triple", {}).items():
        triple[key(k)] = float(v)

    return WeightTable(
        name=cfg["name"],
        left_hand=left,
        pair_chord=pair_chord,
        pair_trill=pair_trill,
        triple=triple,
        scratch={i: float(cfg["scratch_by_lane"][i - 1]) for i in LANES},
        axis={i: float(cfg["axis_by_lane"][i - 1]) for i in LANES},
        # キー欠損時は 0.0 (alt_split_bonus 導入前のプリセットとの後方互換)
        alt_split_bonus=float(cfg.get("alt_split_bonus", 0.0)),
    )
