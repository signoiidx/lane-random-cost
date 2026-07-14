"""検証用のサンプル譜面 (sample_chart.json) を生成する。

正規ではつらく、特定のランダム配置で楽になるように作った合成譜面:
- チャート内レーン 1-2 の 16 分トリル (正規 = 左手同士の隣接トリル)
- 1+2+3 の同時押し連打 (正規 = 左手 3 個押し)
- 皿とチャート内レーン 2 の複合 (正規 = 皿側レーン)
- 右手側 (5-7) の緩い階段 (フィラー)
"""

import json
from pathlib import Path

events = []
t = 0.0

# セクション A: 1-2 トリル 64 ノーツ (BPM150 の 16 分 = 100ms)
for n in range(64):
    events.append({"t": t, "lanes": [1 if n % 2 == 0 else 2]})
    t += 100.0

t += 500.0

# セクション B: 1+2+3 同時押し × 16 (8 分)
for _ in range(16):
    events.append({"t": t, "lanes": [1, 2, 3]})
    t += 200.0

t += 500.0

# セクション C: 皿 + レーン 2 の複合 × 24
for _ in range(24):
    events.append({"t": t, "lanes": [2], "scratch": True})
    t += 250.0

t += 500.0

# セクション D: 5-6-7 の階段フィラー × 30
for n in range(30):
    events.append({"t": t, "lanes": [5 + n % 3]})
    t += 150.0

chart = {"chart_id": "sample-sph", "title": "Sample Chart (SPH)", "events": events}
out = Path(__file__).parent / "sample_chart.json"
out.write_text(json.dumps(chart, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"wrote {out} ({len(events)} events)")
