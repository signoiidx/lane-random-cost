import json

import pytest

from iidx_random_cost.bms2json import convert, load_any_chart
from iidx_random_cost.cli import main


def bms2json_data(notes):
    return {"source_file": "song(ANOTHER7).bme", "player": "1", "notes": notes}


def test_convert_groups_same_time():
    data = bms2json_data([
        {"time_ms": 100, "lane": "3", "end_time_ms": None},
        {"time_ms": 100, "lane": "1", "end_time_ms": None},
        {"time_ms": 100, "lane": "SC", "end_time_ms": None},
        {"time_ms": 250, "lane": "7", "end_time_ms": None},
    ])
    result = convert(data)
    assert result["events"] == [
        {"t": 100.0, "lanes": [1, 3], "scratch": True},
        {"t": 250.0, "lanes": [7], "scratch": False},
    ]


def test_convert_scratch_only_event():
    data = bms2json_data([{"time_ms": 0, "lane": "SC", "end_time_ms": None}])
    result = convert(data)
    assert result["events"] == [{"t": 0.0, "lanes": [], "scratch": True}]


def test_convert_ids_from_source_file():
    result = convert(bms2json_data([]))
    assert result["chart_id"] == "song(ANOTHER7)"
    assert result["title"] == "song(ANOTHER7)"
    named = convert(bms2json_data([]), chart_id="my-id", title="My Title")
    assert named["chart_id"] == "my-id"
    assert named["title"] == "My Title"


def test_convert_title_from_bms_header():
    data = bms2json_data([]) | {"title": "灼熱Beach Side Bunny (ANOTHER)"}
    result = convert(data)
    assert result["title"] == "灼熱Beach Side Bunny (ANOTHER)"
    # 引数指定が最優先
    assert convert(data, title="Override")["title"] == "Override"
    # #TITLE 未定義 (null) は stem にフォールバック
    assert convert(bms2json_data([]) | {"title": None})["title"] == "song(ANOTHER7)"


def test_convert_warns_on_long_notes():
    data = bms2json_data([
        {"time_ms": 0, "lane": "SC", "end_time_ms": 500},
        {"time_ms": 100, "lane": "2", "end_time_ms": None},
    ])
    with pytest.warns(UserWarning, match="end_time_ms"):
        result = convert(data)
    # 終端は破棄されるが始点はイベントとして残る
    assert result["events"] == [
        {"t": 0.0, "lanes": [], "scratch": True},
        {"t": 100.0, "lanes": [2], "scratch": False},
    ]


def test_convert_rejects_unknown_lane():
    data = bms2json_data([{"time_ms": 0, "lane": "8", "end_time_ms": None}])
    with pytest.raises(ValueError):
        convert(data)


@pytest.fixture
def bms2json_path(tmp_path):
    notes = [
        {"time_ms": t, "lane": str(1 if n % 2 == 0 else 2), "end_time_ms": None}
        for n, t in enumerate(range(0, 3200, 100))
    ]
    notes += [{"time_ms": 4000 + t, "lane": "SC", "end_time_ms": None} for t in range(0, 2000, 250)]
    path = tmp_path / "song.bms2json.json"
    data = bms2json_data(notes) | {"title": "Song Title (ANOTHER)"}
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_load_any_chart_bms2json(bms2json_path):
    chart = load_any_chart(bms2json_path)
    assert chart.chart_id == "song(ANOTHER7)"
    assert chart.title == "Song Title (ANOTHER)"
    assert chart.note_count == 40
    assert all(e.scratch for e in chart.events if not e.lanes)


def test_load_any_chart_events_format(tmp_path):
    path = tmp_path / "chart.json"
    path.write_text(json.dumps({
        "chart_id": "ev",
        "title": "Events",
        "events": [{"t": 0.0, "lanes": [1, 2]}],
    }), encoding="utf-8")
    chart = load_any_chart(path)
    assert chart.chart_id == "ev"
    assert chart.events[0].lanes == frozenset({1, 2})


def test_cli_convert(bms2json_path, tmp_path, capsys):
    out_path = tmp_path / "events.json"
    assert main(["convert", str(bms2json_path), "-o", str(out_path),
                 "--chart-id", "conv-test", "--title", "Conv Test"]) == 0
    data = json.loads(out_path.read_text(encoding="utf-8"))
    assert data["chart_id"] == "conv-test"
    assert data["title"] == "Conv Test"
    assert len(data["events"]) == 40
    assert "40 イベント" in capsys.readouterr().out


def test_cli_analyze_accepts_bms2json(bms2json_path, capsys):
    assert main(["analyze", str(bms2json_path)]) == 0
    out = capsys.readouterr().out
    assert "=== Song Title (ANOTHER) (song(ANOTHER7)) ===" in out
    assert "チケット推奨" in out
