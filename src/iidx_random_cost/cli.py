"""コマンドラインインターフェース。

サブコマンド:
- analyze: 譜面イベント JSON → 統計集計 → 全探索 → レポート出力 (検証用)
- stats:   譜面イベント JSON → 統計キャッシュ JSON
- search:  統計キャッシュ JSON → 全探索 → レポート出力 (重み変更時の再実行用)
- convert: bms2json 出力 (notes 形式) → 譜面イベント JSON
- ticket:  手持ちのチケット配置文字列に対して最も効果的な譜面をランキング (逆引き)
- presets: 組み込み重みプリセットの一覧

analyze / stats の譜面入力は events 形式・bms2json 形式のどちらでもよい (自動判別)。
ticket の入力は統計キャッシュ・譜面 JSON・それらを含むディレクトリのいずれでもよい。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .bms2json import convert as convert_bms2json
from .bms2json import load_any_chart
from .scoring import (
    ScoreReport,
    ScoringParams,
    TicketReport,
    evaluate_ticket,
    rank_ticket_reports,
    score_chart,
)
from .stats import ChartStats, StatsParams, compute_stats
from .weights import builtin_presets, load_weights

HIST_BINS = 20
HIST_WIDTH = 50

# 実機の鍵盤色: 1,3,5,7 は白鍵、2,4,6 は黒鍵
WHITE_KEY_LANES = frozenset("1357")
_SGR_WHITE_KEY = "\x1b[30;107m"  # 白背景・黒文字
_SGR_BLACK_KEY = "\x1b[97;40m"   # 黒背景・白文字
_SGR_RESET = "\x1b[0m"


def _enable_vt_mode() -> bool:
    """コンソールで ANSI エスケープを使えるようにする (Windows は明示的な有効化が必要)。"""
    if sys.platform != "win32":
        return True
    import ctypes

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
    mode = ctypes.c_uint32()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    enable_vt = 0x0004  # ENABLE_VIRTUAL_TERMINAL_PROCESSING
    return bool(kernel32.SetConsoleMode(handle, mode.value | enable_vt))


def _use_color(mode: str) -> bool:
    if mode == "always":
        return True
    if mode == "never" or os.environ.get("NO_COLOR"):
        return False
    return sys.stdout.isatty() and _enable_vt_mode()


def _fmt_placement(placement: str, color: bool) -> str:
    """配置文字列を鍵盤色 (白鍵=白背景黒文字 / 黒鍵=黒背景白文字) で色分けする。"""
    if not color:
        return placement
    return "".join(
        f"{_SGR_WHITE_KEY if ch in WHITE_KEY_LANES else _SGR_BLACK_KEY}{ch}{_SGR_RESET}"
        for ch in placement
    )


def _histogram(costs: list[float]) -> str:
    lo, hi = min(costs), max(costs)
    if hi <= lo:
        return "  (全配置が同一コスト)"
    width = (hi - lo) / HIST_BINS
    bins = [0] * HIST_BINS
    for c in costs:
        idx = min(int((c - lo) / width), HIST_BINS - 1)
        bins[idx] += 1
    peak = max(bins)
    lines = []
    for i, n in enumerate(bins):
        bar = "#" * round(n / peak * HIST_WIDTH)
        lines.append(f"  {lo + i * width:10.1f} | {bar} {n}")
    return "\n".join(lines)


def _print_report(report: ScoreReport, stats: ChartStats, color: bool) -> None:
    print(f"=== {report.title or report.chart_id} ({report.chart_id}) ===")
    print(f"ノーツ数: {stats.note_count} / 重み: {report.weights_name}")
    if stats.alt_chord:
        top = ", ".join(
            f"{'-'.join(map(str, a))}|{'-'.join(map(str, b))} ×{c}"
            for (a, b), c in stats.alt_chord.most_common(3)
        )
        print(f"交互和音 (デニム型): {sum(stats.alt_chord.values())} 回 (上位: {top})")
    print()
    print("コスト分布 (5040 配置):")
    print(f"  min = {report.min_cost:.1f}   E[cost] = {report.mean_cost:.1f}   "
          f"max = {report.max_cost:.1f}")
    print(f"  正規 ({_fmt_placement('1234567', color)}): {report.normal_cost:.1f}")
    print(f"  MIRROR ({_fmt_placement('7654321', color)}): {report.mirror_cost:.1f}")
    print(f"  Gap (E[cost] - min): {report.gap:.1f}")
    print(f"  当たり率 (cost <= min + ε): {report.hit_rate:.2%} "
          f"({report.hit_count}/5040, ε = {report.epsilon:.1f})")
    print()
    print("ヒストグラム:")
    print(_histogram(report.costs))
    print()
    print(f"当たり配置 TOP{len(report.best)}:")
    for rank, (placement, cost) in enumerate(report.best, start=1):
        print(f"  {rank:2d}. {_fmt_placement(placement, color)}  cost = {cost:.1f}")
    print()
    worst_placement, worst_cost = report.worst
    print(f"最悪配置: {_fmt_placement(worst_placement, color)}  cost = {worst_cost:.1f}")
    print()
    if report.recommended:
        print("チケット推奨: YES")
    else:
        print("チケット推奨: NO")
        for r in report.reasons:
            print(f"  - {r}")


def _collect_ticket_inputs(inputs: list[str]) -> list[Path]:
    """ファイル/ディレクトリの混在リストを JSON ファイルのリストに展開する。"""
    paths: list[Path] = []
    for raw in inputs:
        path = Path(raw)
        if path.is_dir():
            paths.extend(sorted(path.glob("*.json")))
        else:
            paths.append(path)
    return paths


def _load_stats_any(path: Path, params: StatsParams) -> ChartStats:
    """統計キャッシュ JSON / 譜面 JSON (events・bms2json) を自動判別して読む。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    if "chord2" in data:
        return ChartStats.from_dict(data)
    return compute_stats(load_any_chart(path), params)


def _print_ticket_ranking(
    placement: str, reports: list[TicketReport], top_n: int
) -> None:
    print(f"=== チケット逆引き: {placement} ===")
    if reports:
        print(f"重み: {reports[0].weights_name} / 対象譜面: {len(reports)}")
    print()
    for rank, r in enumerate(reports[:top_n], start=1):
        marks = []
        if r.is_hit:
            marks.append("当たり圏内")
        if r.gain <= 0:
            marks.append("正規/MIRROR の方が低コスト")
        note = f"  [{', '.join(marks)}]" if marks else ""
        print(f"{rank:2d}. {r.title or r.chart_id} ({r.chart_id}){note}")
        print(f"    有効度 {r.effectiveness:+.1%}  "
              f"チケット cost = {r.ticket_cost:.1f} (5040 中 {r.rank} 位)")
        print(f"    正規 {r.normal_cost:.1f} / MIRROR {r.mirror_cost:.1f} / "
              f"最良 {r.min_cost:.1f} / 期待値 {r.mean_cost:.1f}")


def _add_scoring_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--weights", default="1048-1p",
                   help="重みプリセット名または JSON パス (default: 1048-1p)")
    p.add_argument("--top", type=int, default=10, help="表示する上位配置数")
    p.add_argument("--epsilon-ratio", type=float, default=0.05,
                   help="当たり判定 ε = この値 × Gap")
    p.add_argument("--gap-ratio", type=float, default=0.15,
                   help="推奨条件: Gap/E[cost] の下限")
    p.add_argument("--hit-rate-max", type=float, default=0.05,
                   help="推奨条件: 当たり率の上限")
    p.add_argument("--color", choices=("auto", "always", "never"), default="auto",
                   help="配置文字列の鍵盤色表示 (default: auto = TTY のときのみ)")


def _add_stats_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--trill-window", "--trill-window-ms", type=float, default=130.0,
                   help="トリル判定時間窓 (ms)")
    p.add_argument("--scratch-window", "--scratch-window-ms", type=float, default=120.0,
                   help="皿複合判定時間窓 (ms)")
    p.add_argument("--axis-window", "--axis-window-ms", type=float, default=130.0,
                   help="軸判定時間窓 (ms)")
    p.add_argument("--alt-window", "--alt-window-ms", type=float, default=450.0,
                   help="交互和音 (デニム型) 判定時間窓 (ms)")


def _stats_params(args: argparse.Namespace) -> StatsParams:
    return StatsParams(
        trill_window_ms=args.trill_window,
        scratch_window_ms=args.scratch_window,
        axis_window_ms=args.axis_window,
        alt_window_ms=args.alt_window,
    )


def _scoring_params(args: argparse.Namespace) -> ScoringParams:
    return ScoringParams(
        epsilon_ratio=args.epsilon_ratio,
        gap_ratio_min=args.gap_ratio,
        hit_rate_max=args.hit_rate_max,
        top_n=args.top,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="iidx-random-cost",
        description="IIDX ランダム配置コスト評価・RANDOM LANE TICKET 推奨譜面検索",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="譜面イベント JSON を解析してレポートを出力")
    p_analyze.add_argument("chart", help="正規化イベント列または bms2json 出力 JSON のパス")
    p_analyze.add_argument("--save-stats", metavar="PATH", help="統計キャッシュの保存先")
    _add_stats_args(p_analyze)
    _add_scoring_args(p_analyze)

    p_stats = sub.add_parser("stats", help="統計集計のみ実行しキャッシュ JSON を保存")
    p_stats.add_argument("chart", help="正規化イベント列または bms2json 出力 JSON のパス")
    p_stats.add_argument("-o", "--output", required=True, help="統計キャッシュの保存先")
    _add_stats_args(p_stats)

    p_convert = sub.add_parser("convert", help="bms2json 出力を譜面イベント JSON に変換")
    p_convert.add_argument("input", help="bms2json 出力 JSON のパス")
    p_convert.add_argument("-o", "--output", required=True, help="譜面イベント JSON の保存先")
    p_convert.add_argument("--chart-id", default=None, help="chart_id (default: source_file の stem)")
    p_convert.add_argument("--title", default=None,
                           help="title (default: BMS の #TITLE、なければ source_file の stem)")

    p_search = sub.add_parser("search", help="統計キャッシュから全探索してレポートを出力")
    p_search.add_argument("stats", help="統計キャッシュ JSON のパス")
    _add_scoring_args(p_search)

    p_ticket = sub.add_parser(
        "ticket", help="チケット配置文字列に対して最も効果的な譜面を逆引きランキング"
    )
    p_ticket.add_argument("placement", help="チケットの配置文字列 (例: 7156234)")
    p_ticket.add_argument(
        "inputs", nargs="+",
        help="統計キャッシュ/譜面 JSON のパス、またはそれらを含むディレクトリ (混在可)",
    )
    p_ticket.add_argument("--weights", default="1048-1p",
                          help="重みプリセット名または JSON パス (default: 1048-1p)")
    p_ticket.add_argument("--top", type=int, default=10, help="表示する譜面数")
    p_ticket.add_argument("--epsilon-ratio", type=float, default=0.05,
                          help="当たり判定 ε = この値 × Gap")
    _add_stats_args(p_ticket)

    sub.add_parser("presets", help="組み込み重みプリセットの一覧を表示")

    args = parser.parse_args(argv)

    if args.command == "presets":
        for name, path in builtin_presets().items():
            table = load_weights(name)
            print(f"{name}: {table.name} ({path})")
        return 0

    if args.command == "convert":
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = convert_bms2json(data, chart_id=args.chart_id, title=args.title)
        Path(args.output).write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(f"{len(result['events'])} イベントを保存しました: {args.output}")
        return 0

    if args.command == "ticket":
        paths = _collect_ticket_inputs(args.inputs)
        if not paths:
            print("入力に JSON ファイルが見つかりません", file=sys.stderr)
            return 1
        weights = load_weights(args.weights)
        params = ScoringParams(epsilon_ratio=args.epsilon_ratio)
        stats_params = _stats_params(args)
        reports = [
            evaluate_ticket(_load_stats_any(p, stats_params), weights,
                            args.placement, params)
            for p in paths
        ]
        _print_ticket_ranking(args.placement, rank_ticket_reports(reports), args.top)
        return 0

    if args.command == "stats":
        stats = compute_stats(load_any_chart(args.chart), _stats_params(args))
        stats.save(args.output)
        print(f"統計キャッシュを保存しました: {args.output}")
        return 0

    if args.command == "analyze":
        stats = compute_stats(load_any_chart(args.chart), _stats_params(args))
        if args.save_stats:
            stats.save(args.save_stats)
    else:  # search
        stats = ChartStats.load(args.stats)

    weights = load_weights(args.weights)
    report = score_chart(stats, weights, _scoring_params(args))
    _print_report(report, stats, _use_color(args.color))
    return 0


if __name__ == "__main__":
    sys.exit(main())
