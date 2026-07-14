import json

import pytest

from iidx_random_cost.cli import main


@pytest.fixture
def chart_path(tmp_path):
    # 1-2 トリル + 皿複合 (レーン 1) の小さな譜面
    events = [{"t": t, "lanes": [1 if n % 2 == 0 else 2]} for n, t in enumerate(range(0, 3200, 100))]
    events += [{"t": 4000 + t, "lanes": [1], "scratch": True} for t in range(0, 2000, 250)]
    path = tmp_path / "chart.json"
    path.write_text(json.dumps({"chart_id": "cli-test", "title": "CLI Test", "events": events}))
    return path


def test_analyze(chart_path, capsys):
    assert main(["analyze", str(chart_path)]) == 0
    out = capsys.readouterr().out
    assert "CLI Test" in out
    assert "当たり配置 TOP" in out
    assert "チケット推奨" in out


def test_stats_then_search(chart_path, tmp_path, capsys):
    cache = tmp_path / "stats.json"
    assert main(["stats", str(chart_path), "-o", str(cache)]) == 0
    assert cache.is_file()
    assert main(["search", str(cache), "--weights", "1048-2p", "--top", "3"]) == 0
    out = capsys.readouterr().out
    assert "1048式 (2P)" in out


def test_ticket_ranking(chart_path, tmp_path, capsys):
    # 2 譜面目: 皿複合がレーン 7 に集中 (正規当たり) → チケットの効果は低い
    events = [{"t": float(t), "lanes": [7], "scratch": True} for t in range(0, 3000, 200)]
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"chart_id": "normal-hit", "title": "Normal Hit", "events": events}))

    assert main(["ticket", "1345672", str(chart_path), str(other)]) == 0
    out = capsys.readouterr().out
    assert "チケット逆引き: 1345672" in out
    assert "対象譜面: 2" in out
    # トリル譜面 (cli-test) が皿集中譜面より上位に来る
    assert out.index("cli-test") < out.index("normal-hit")


def test_ticket_accepts_stats_cache_and_directory(chart_path, tmp_path, capsys):
    cache_dir = tmp_path / "caches"
    cache_dir.mkdir()
    assert main(["stats", str(chart_path), "-o", str(cache_dir / "cli-test.json")]) == 0
    assert main(["ticket", "1345672", str(cache_dir)]) == 0
    out = capsys.readouterr().out
    assert "cli-test" in out
    assert "対象譜面: 1" in out


def test_analyze_color_always(chart_path, capsys):
    assert main(["analyze", str(chart_path), "--color", "always"]) == 0
    out = capsys.readouterr().out
    # 白鍵 (1,3,5,7) は白背景黒文字、黒鍵 (2,4,6) は黒背景白文字
    assert "\x1b[30;107m1\x1b[0m" in out
    assert "\x1b[97;40m2\x1b[0m" in out


def test_analyze_no_color_when_not_tty(chart_path, capsys):
    assert main(["analyze", str(chart_path)]) == 0
    out = capsys.readouterr().out
    assert "\x1b[" not in out
    assert "1234567" in out


def test_presets(capsys):
    assert main(["presets"]) == 0
    out = capsys.readouterr().out
    assert "1048-1p" in out
    assert "35-1p" in out
