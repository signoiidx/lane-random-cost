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


def test_presets(capsys):
    assert main(["presets"]) == 0
    out = capsys.readouterr().out
    assert "1048-1p" in out
    assert "35-1p" in out
